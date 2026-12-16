import numpy as np
import time
import csv
import epics
from collections import deque
from psmon.plots import XYPlot, MultiPlot, Image
from psmon import publish
from mpi4py import MPI
import itertools as it

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from tmo_utils.utils import val2hsd, downbinOM
from tmo_utils.logging_utils import vprint

class func_plot:
    """
    Plotter for a function of n_var variables over a moving window.
    Default values set to calculate the covariance of two parameters.
    """
    def __init__(
        self,
        name,
        n_shots,
        n_var=2,
        maxlen=1000,
        xlabel="",
        ylabel="",
        formats=".",
        func=lambda t1, t2: np.cov(t1, t2)[0, 1] / np.mean(t1),
    ):
        self.name = name
        self.xlabel = xlabel
        self.ylabel = ylabel
        self.formats = formats
        self.x = deque(maxlen=maxlen)
        self.n_var = n_var
        self.ys = [deque(maxlen=n_shots) for _ in range(n_var)]
        self.f_ys = deque(maxlen=maxlen)
        self.func = func

    def append(self, x, y_nvar):
        if x is None or y_nvar is None:
            return
        if len(y_nvar) != self.n_var:
            print("Length of data inconsistent with function setup")
            return
        self.x.append(x)
        [self.ys[idx].append(y_nvar[idx]) for idx in range(self.n_var)]
        f_ys = self.func(*self.ys)
        if f_ys is not None:
            self.f_ys.append(f_ys)

    def update_plot(self, nevt, send=True):
        good_mask = np.isfinite(np.array(self.f_ys).flatten())
        plot = XYPlot(
            nevt,
            self.name,
            np.array(self.x).flatten()[good_mask],
            np.array(self.f_ys).flatten()[good_mask],
            formats=self.formats,
            xlabel=self.xlabel,
            ylabel=self.ylabel,
        )
        if send:
            publish.send(self.name, plot)
        else:
            return plot

class GMD_plotter():
    '''
    Plotter for GMD/xGMD data

    Inits
        key (str): detector output name
        det_cnfg (dict): detector configuration dictionary
    '''
    def __init__(self, key, det_cnfg):

        self.key           = key
        self.accumulation_cnfg = det_cnfg['accumulation_cnfg']
        self.plotting_cnfg = det_cnfg.get('plotting_cnfg', {})

        self.edges = np.arange(*self.accumulation_cnfg['edges'])
        self.bins  = 0.5*(self.edges[:-1] + self.edges[1:])

        self.init_buffer()

    def init_buffer(self):
        self.n_accumulated = 0
        self.accum_dict = {
            f'{self.key}_accum': np.zeros_like(self.bins),
        }

    def accumulate_data(self, data):
        self.n_accumulated += data.get('n_events_in_batch', 1)
        self.accum_dict[f'{self.key}_accum'] += data[f'{self.key}_accum']

    def cast_data(self, data, nevt=0):
        gmd_fig = XYPlot(
            self.n_accumulated, f'{self.key} distribution',
            self.bins,
            self.accum_dict[f'{self.key}_accum'],
            xlabel='pulse energy / mJ', ylabel='counts',
        )
        publish.send(f'{self.key} distribution', gmd_fig)

    def save_data(self):
        figs = []

        fig, ax = plt.subplots(figsize=(5, 3.5))
        ax.plot(self.bins, self.accum_dict[f'{self.key}_accum'])
        ax.set_xlabel('pulse energy / mJ')
        ax.set_ylabel('counts')
        ax.set_title(f'{self.key} distribution (N={self.n_accumulated})')
        fig.tight_layout()
        figs.append((f'{self.key} distribution', fig))

        return figs

    def plot_data(self, data, nevt=0):
        self.accumulate_data(data)
        self.cast_data(data, nevt)


class GMD_DuckGoose_plotter(GMD_plotter):
    '''
    Extends GMD_plotter with duck/goose mean xGMD chart
    '''
    def __init__(self, key, det_cnfg):
        self.birds = ['duck', 'goose']
        super().__init__(key, det_cnfg)

        self.mean_gmd_plot = func_plot(
            f'{self.key} mean duck/goose',
            maxlen=2000,
            n_shots=1,
            n_var=1,
            func=lambda y: np.mean(y),
            xlabel='time since start (s)',
            ylabel='mean pulse energy / mJ',
        )
        self.start_time = time.time()

    def init_buffer(self):
        super().init_buffer()
        for bird in self.birds:
            self.accum_dict[f'{self.key}_{bird}_sum']  = 0.0
            self.accum_dict[f'{self.key}_{bird}_nevt'] = 0

    def accumulate_data(self, data):
        # super() does base GMD accumulation + advances n_accumulated (do NOT re-increment)
        super().accumulate_data(data)
        for bird in self.birds:
            self.accum_dict[f'{self.key}_{bird}_sum']  += data[f'{self.key}_{bird}_sum']
            self.accum_dict[f'{self.key}_{bird}_nevt'] += data[f'{self.key}_{bird}_nevt']

    def _mean_per_bird(self):
        '''Shared data-processing between plotting and saving: mean xGMD per bird from the accumulators.'''
        means = {}
        for bird in self.birds:
            nevt_bird = self.accum_dict[f'{self.key}_{bird}_nevt']
            means[bird] = (self.accum_dict[f'{self.key}_{bird}_sum'] / nevt_bird
                           if nevt_bird > 0 else 0)
        return means

    def cast_data(self, data, nevt=0):
        # base GMD psmon figure(s)
        super().cast_data(data, nevt)

        # mean xGMD per bird (psmon)
        means = self._mean_per_bird()
        mean_fig = MultiPlot(self.n_accumulated, f'{self.key} mean duck/goose', ncols=2)
        for bird in self.birds:
            mean_fig.add(XYPlot(
                self.n_accumulated, f'{self.key} {bird}',
                np.array([0]), np.array([means[bird]]),
                xlabel=bird, ylabel='mean pulse energy / mJ',
                formats='o',
            ))
        publish.send(f'{self.key} mean duck/goose', mean_fig)

    def save_data(self):
        # base GMD figures list, then append this subclass's
        figs = super().save_data()

        means = self._mean_per_bird()
        fig, ax = plt.subplots(figsize=(5, 3.5))
        birds = list(self.birds)
        vals  = [means[b] for b in birds]
        ax.plot(range(len(birds)), vals, 'o')
        ax.set_xticks(range(len(birds)))
        ax.set_xticklabels(birds)
        ax.set_ylabel('mean pulse energy / mJ')
        ax.set_title(f'{self.key} mean duck/goose (N={self.n_accumulated})')
        fig.tight_layout()
        figs.append((f'{self.key} mean duck/goose', fig))

        return figs

    # plot_data inherited from GMD_plotter: accumulate_data + cast_data


class ATM_plotter():

    def __init__(self, key, det_cnfg):

        self.key = key
        self.accumulation_cnfg = det_cnfg['accumulation_cnfg']
        self.plotting_cnfg = det_cnfg.get('plotting_cnfg', {})

        self.edges = {
            'epos':    np.arange(*self.accumulation_cnfg['epos_edges']),
            'eheight': np.arange(*self.accumulation_cnfg['eheight_edges']),
            'esnr':    np.arange(*self.accumulation_cnfg['esnr_edges']),
        }
        self.bins = {k: 0.5*(v[:-1] + v[1:]) for k, v in self.edges.items()}

        # optional xgmd binning
        if 'xgmd_edges' in self.accumulation_cnfg:
            self.xgmd_edges = np.arange(*self.accumulation_cnfg['xgmd_edges'])
            self.xgmd_bins  = 0.5*(self.xgmd_edges[:-1] + self.xgmd_edges[1:])
            self.xgmd_binning = True
        else:
            self.xgmd_binning = False

        self.tt_xax = np.arange(0, 2048)
        self.start_time = time.time()

        self.tt_edges_plot = func_plot(
            "tt-edges",
            maxlen=2000,
            n_shots=1,
            n_var=1,
            func=lambda y: np.mean(y),
            xlabel="time since start (s)",
            ylabel="edge position (pix.)",
        )

        self.init_buffer()

    def init_buffer(self):
        self.n_accumulated = 0
        self.accum_dict = {
            'epos_duck':    np.zeros_like(self.bins['epos']),
            'epos_goose':   np.zeros_like(self.bins['epos']),
            'eheight_duck':  np.zeros_like(self.bins['eheight']),
            'eheight_goose': np.zeros_like(self.bins['eheight']),
            'esnr_duck':    np.zeros_like(self.bins['esnr']),
            'esnr_goose':   np.zeros_like(self.bins['esnr']),
        }

        if self.xgmd_binning:
            for bird in ['duck', 'goose']:
                self.accum_dict[f'eheight_{bird}_xgmd_sum']  = np.zeros_like(self.xgmd_bins)
                self.accum_dict[f'eheight_{bird}_xgmd_nevt'] = np.zeros_like(self.xgmd_bins)
                self.accum_dict[f'esnr_{bird}_xgmd_sum']     = np.zeros_like(self.xgmd_bins)
                self.accum_dict[f'esnr_{bird}_xgmd_nevt']    = np.zeros_like(self.xgmd_bins)

    def accumulate_data(self, data):
        self.n_accumulated += data.get('n_events_in_batch', 1)

        for bird in ['duck', 'goose']:
            self.accum_dict[f'epos_{bird}']    += data[f'{self.key}_epos_{bird}_accum']
            self.accum_dict[f'eheight_{bird}'] += data[f'{self.key}_eheight_{bird}_accum']
            self.accum_dict[f'esnr_{bird}']    += data[f'{self.key}_esnr_{bird}_accum']

        if self.xgmd_binning:
            for bird in ['duck', 'goose']:
                self.accum_dict[f'eheight_{bird}_xgmd_sum']  += data[f'{self.key}_eheight_{bird}_xgmd_sum']
                self.accum_dict[f'eheight_{bird}_xgmd_nevt'] += data[f'{self.key}_eheight_{bird}_xgmd_nevt']
                self.accum_dict[f'esnr_{bird}_xgmd_sum']     += data[f'{self.key}_esnr_{bird}_xgmd_sum']
                self.accum_dict[f'esnr_{bird}_xgmd_nevt']    += data[f'{self.key}_esnr_{bird}_xgmd_nevt']

    def _esnr_confidence(self):
        '''duck/(duck+goose) confidence over the esnr axis, from the accumulators.'''
        esnr_total = self.accum_dict['esnr_duck'] + self.accum_dict['esnr_goose']
        return np.where(esnr_total > 0, self.accum_dict['esnr_duck'] / esnr_total, 0)

    def _xgmd_means(self):
        '''Mean eheight/esnr per bird binned by xgmd, from the accumulators.
        Returns (eheight_mean, esnr_mean) dicts keyed by bird.
        '''
        eheight_mean, esnr_mean = {}, {}
        for bird in ['duck', 'goose']:
            eh_nevt = self.accum_dict[f'eheight_{bird}_xgmd_nevt']
            sn_nevt = self.accum_dict[f'esnr_{bird}_xgmd_nevt']
            eheight_mean[bird] = np.where(eh_nevt > 0, self.accum_dict[f'eheight_{bird}_xgmd_sum'] / eh_nevt, 0)
            esnr_mean[bird]    = np.where(sn_nevt > 0, self.accum_dict[f'esnr_{bird}_xgmd_sum']    / sn_nevt, 0)
        return eheight_mean, esnr_mean

    def cast_data(self, data, nevt=0):

        # ---- single-shot timetool plots (cast-only; skipped in save_data) ----
        is_bg        = data.get(f'{self.key}_is_bg')
        has_imtt     = data.get(f'{self.key}_r_contra') is not None
        imtt_nonzero = data.get(f'{self.key}_imtt') is not None and data[f'{self.key}_imtt'].sum() != 0
        xgmd_ok      = data.get('xgmd', 0) >= self.plotting_cnfg.get('xgmd_lim', 0)

        checks = {
            'background shot':         not is_bg,
            'not piranha trace':       has_imtt,
            'piranha trace all zeros': imtt_nonzero,
            'too small xgmd':          xgmd_ok,
        }
        failed = [name for name, ok in checks.items() if not ok]

        if failed:
            vprint(2, f"timetool plot skipped: {', '.join(failed)}")
        else:
            self.tt_edges_plot.append(time.time() - self.start_time, [data[f'{self.key}_epos']])
            self.tt_edges_plot.update_plot(nevt, True)

            multiplot_tt = MultiPlot(nevt, "timetool plots", ncols=2)
            multiplot_tt.add(XYPlot(nevt, "tt raw", self.tt_xax, data[f'{self.key}_imtt']))
            multiplot_tt.add(XYPlot(nevt, "tt bg",  self.tt_xax, data[f'{self.key}_bkg']))

            multiplot_tt2 = MultiPlot(nevt, "timetool ratio plots", ncols=2)
            multiplot_tt2.add(XYPlot(
                nevt, "tt/tt(bg)",
                [self.tt_xax, 2*[data[f'{self.key}_epos']]],
                [data[f'{self.key}_r_contra'], [np.min(data[f'{self.key}_r_contra']), np.max(data[f'{self.key}_r_contra'])]],
                xlabel="pixel", ylabel="tt/tt(bg) value", formats=["-", "o-"],
            ))
            multiplot_tt2.add(XYPlot(
                nevt, "tt/tt(bg) gaussian filter",
                [self.tt_xax, 2*[data[f'{self.key}_epos']]],
                [data[f'{self.key}_r_contra_filt'], [np.min(data[f'{self.key}_r_contra']), np.max(data[f'{self.key}_r_contra'])]],
            ))

            publish.send("timetool",  multiplot_tt)
            publish.send("timetool2", multiplot_tt2)

        # ---- accumulated edge distributions (cast + save share the data) ----
        atm_edge_plots = MultiPlot(self.n_accumulated, f'{self.key} atm edge distributions', ncols=2)

        atm_edge_plots.add(XYPlot(
            self.n_accumulated, "edge position",
            xdata=[self.bins['epos'], self.bins['epos']],
            ydata=[self.accum_dict['epos_duck'], self.accum_dict['epos_goose']],
            xlabel="pixel", ylabel="counts", formats=["-", "-"],
        ))
        atm_edge_plots.add(XYPlot(
            self.n_accumulated, "edge height",
            xdata=[self.bins['eheight'], self.bins['eheight']],
            ydata=[self.accum_dict['eheight_duck'], self.accum_dict['eheight_goose']],
            xlabel="height / adu", ylabel="counts", formats=["-", "-"],
        ))
        atm_edge_plots.add(XYPlot(
            self.n_accumulated, "esnr duck/goose",
            xdata=[self.bins['esnr'], self.bins['esnr']],
            ydata=[self.accum_dict['esnr_duck'], self.accum_dict['esnr_goose']],
            xlabel="snr", ylabel="counts", formats=["-", "-"],
        ))
        atm_edge_plots.add(XYPlot(
            self.n_accumulated, "esnr confidence",
            self.bins['esnr'], self._esnr_confidence(),
            xlabel="snr", ylabel="duck/(duck+goose)",
        ))

        if self.xgmd_binning:
            eheight_mean, esnr_mean = self._xgmd_means()
            atm_edge_plots.add(XYPlot(
                self.n_accumulated, "eheight vs xgmd",
                xdata=[self.xgmd_bins, self.xgmd_bins],
                ydata=[eheight_mean['duck'], eheight_mean['goose']],
                xlabel="xgmd / mJ", ylabel="mean edge height / adu", formats=["o", "o"],
            ))
            atm_edge_plots.add(XYPlot(
                self.n_accumulated, "esnr vs xgmd",
                xdata=[self.xgmd_bins, self.xgmd_bins],
                ydata=[esnr_mean['duck'], esnr_mean['goose']],
                xlabel="xgmd / mJ", ylabel="mean esnr", formats=["o", "o"],
            ))

        publish.send(f'{self.key} atm edge distributions', atm_edge_plots)

    def save_data(self):
        figs = []
        N = self.n_accumulated

        # edge position (duck/goose overlaid)
        fig, ax = plt.subplots(figsize=(5, 3.5))
        ax.plot(self.bins['epos'], self.accum_dict['epos_duck'],  label='duck')
        ax.plot(self.bins['epos'], self.accum_dict['epos_goose'], label='goose')
        ax.set_xlabel('pixel'); ax.set_ylabel('counts')
        ax.set_title(f'{self.key} edge position (N={N})'); ax.legend()
        fig.tight_layout(); figs.append((f'{self.key} edge position', fig))

        # edge height
        fig, ax = plt.subplots(figsize=(5, 3.5))
        ax.plot(self.bins['eheight'], self.accum_dict['eheight_duck'],  label='duck')
        ax.plot(self.bins['eheight'], self.accum_dict['eheight_goose'], label='goose')
        ax.set_xlabel('height / adu'); ax.set_ylabel('counts')
        ax.set_title(f'{self.key} edge height (N={N})'); ax.legend()
        fig.tight_layout(); figs.append((f'{self.key} edge height', fig))

        # esnr duck/goose + confidence (two panels)
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9, 3.5))
        ax1.plot(self.bins['esnr'], self.accum_dict['esnr_duck'],  label='duck')
        ax1.plot(self.bins['esnr'], self.accum_dict['esnr_goose'], label='goose')
        ax1.set_xlabel('snr'); ax1.set_ylabel('counts'); ax1.set_title('esnr duck/goose'); ax1.legend()
        ax2.plot(self.bins['esnr'], self._esnr_confidence())
        ax2.set_xlabel('snr'); ax2.set_ylabel('duck/(duck+goose)'); ax2.set_title('esnr confidence')
        fig.suptitle(f'{self.key} esnr (N={N})'); fig.tight_layout()
        figs.append((f'{self.key} esnr', fig))

        # xgmd-binned means (optional)
        if self.xgmd_binning:
            eheight_mean, esnr_mean = self._xgmd_means()
            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9, 3.5))
            ax1.plot(self.xgmd_bins, eheight_mean['duck'],  'o', label='duck')
            ax1.plot(self.xgmd_bins, eheight_mean['goose'], 'o', label='goose')
            ax1.set_xlabel('xgmd / mJ'); ax1.set_ylabel('mean edge height / adu')
            ax1.set_title('eheight vs xgmd'); ax1.legend()
            ax2.plot(self.xgmd_bins, esnr_mean['duck'],  'o', label='duck')
            ax2.plot(self.xgmd_bins, esnr_mean['goose'], 'o', label='goose')
            ax2.set_xlabel('xgmd / mJ'); ax2.set_ylabel('mean esnr')
            ax2.set_title('esnr vs xgmd'); ax2.legend()
            fig.suptitle(f'{self.key} vs xgmd (N={N})'); fig.tight_layout()
            figs.append((f'{self.key} vs xgmd', fig))

        return figs

    def plot_data(self, data, nevt=0):
        '''Live path: accumulate then cast.'''
        self.accumulate_data(data)
        self.cast_data(data, nevt)

class ATM_Delay_plotter(ATM_plotter):
    '''
    Plotting class that extends the ATM analysis with delay correction
    '''

    def __init__(self, key, det_cnfg):
        super().__init__(key, det_cnfg)
        self.edges.update({'delay': np.arange(*self.accumulation_cnfg['delay_edges'])})
        self.bins.update({'delay': 0.5*(self.edges['delay'][:-1] + self.edges['delay'][1:])})
        self.init_buffer()

    def init_buffer(self):
        super().init_buffer()

        #this is a stupid workaround for this problem but idgaf - John
        if 'delay' in self.bins:
            self.accum_dict.update({'delay_duck': np.zeros_like(self.bins['delay']),
                                    'delay_goose': np.zeros_like(self.bins['delay'])})

    def accumulate_data(self, data):
        super().accumulate_data(data)

        for bird in ['duck', 'goose']:
            self.accum_dict[f'delay_{bird}'] += data[f'{self.key}_delays_{bird}_accum']

    def cast_data(self, data, nevt=0):
        super().cast_data(data, nevt)

        delay_plot = XYPlot(
            self.n_accumulated, 'atm corrected delay',
            xdata = [self.bins['delay'], self.bins['delay']],
            ydata = [self.accum_dict['delay_duck'], self.accum_dict['delay_goose']],
            xlabel='delay (s)', ylabel='counts', formats=['-', '-'],
        )

        publish.send('atm corrected delay', delay_plot)

    def save_data(self):
        figs = super().save_data()
        N = self.n_accumulated

        fig, ax = plt.subplots(figsize=(5, 3.5))
        ax.plot(self.bins['delay'], self.accum_dict['delay_duck'], label='duck')
        ax.plot(self.bins['delay'], self.accum_dict['delay_goose'], label='goose')
        ax.set_xlabel('delay (s)'); ax.set_ylabel('counts')
        ax.set_title(f'{self.key} delay distribution (N={N})'); ax.legend()
        fig.tight_layout(); 
        figs.append((f'{self.key} delay distribution', fig))

        return figs

class HSD_plotter():

    def __init__(self, key, det_cnfg):

        self.key            = key
        self.accumulation_cnfg = det_cnfg['accumulation_cnfg']
        self.plotting_cnfg  = det_cnfg.get('plotting_cnfg', {})
        self.channels       = det_cnfg.get('channels')
        self.return_waveform = det_cnfg.get('return_waveform', False)
        self.hf_cnfg = det_cnfg.get('hf_cnfg',None)

        roi = det_cnfg.get('roi',(0,59400))
        roi = (val2hsd(roi[0], 'floor'), val2hsd(roi[1], 'ceil'))
        self.roi_inds = np.arange(*roi)

        self.edges = {
            'max':          np.arange(*self.accumulation_cnfg['hsd_max_edges']),
            'times':        np.arange(*self.accumulation_cnfg['times_edges']),
            'peak_heights': np.arange(*self.accumulation_cnfg['peak_heights_edges']),
        }
        self.bins = {k: 0.5*(v[:-1] + v[1:]) for k, v in self.edges.items()}

        self.init_buffer()

    def init_buffer(self):
        self.accum_dict = {}
        self.n_accumulated = 0
        self.start_time = time.time()
        self.hits_strip = {}

        for chan in self.channels:
            if self.hf_cnfg is not None:
                self.accum_dict[f'{self.key}_max_{chan}_accum']          = np.zeros_like(self.bins['max'])
                self.accum_dict[f'{self.key}_times_{chan}_accum']        = np.zeros_like(self.bins['times'])
                self.accum_dict[f'{self.key}_peak_heights_{chan}_accum'] = np.zeros_like(self.bins['peak_heights'])

                self.hits_strip[chan] = func_plot(
                    f"{self.key} hits per shot ch{chan}",
                    maxlen=300, n_shots=100, n_var=1,
                    func=lambda y: np.mean(y),
                    xlabel="time since start (s)",
                    ylabel=f"mean hits per shot ch{chan}",
                )

            if self.return_waveform:
                wf_key = f'{self.key}_{chan}_accum'
                self.accum_dict[wf_key] = np.zeros_like(self.roi_inds, dtype='float64')

    def accumulate_data(self, data):
        '''Sum worker histograms/waveforms into the accumulators. Once per callback.'''
        self.n_accumulated += data.get('n_events_in_batch', 1)

        for chan in self.channels:
            if self.hf_cnfg is not None:
                self.accum_dict[f'{self.key}_max_{chan}_accum']          += data[f'{self.key}_max_{chan}_accum']
                self.accum_dict[f'{self.key}_times_{chan}_accum']        += data[f'{self.key}_times_{chan}_accum']
                self.accum_dict[f'{self.key}_peak_heights_{chan}_accum'] += data[f'{self.key}_peak_heights_{chan}_accum']
            if self.return_waveform:
                self.accum_dict[f'{self.key}_{chan}_accum'] += data[f'{self.key}_{chan}_accum']

    def cast_data(self, data, nevt=0):
        '''Publish live psmon figures: single-shot superpose + stripchart (live-only)
        and the accumulated ToF / peak-heights / max / waveform figures.'''

        # ---- single-shot waveform + hit found superpose (cast-only) ----
        if self.return_waveform:
            superpose_fig = MultiPlot(nevt, f'{self.key} waveform + hit found', ncols=4)
            for chan in self.channels:
                wf_key      = f'{self.key}_{chan}'
                times_key   = f'var_{self.key}_times_{chan}'
                heights_key = f'var_{self.key}_peak_heights_{chan}'
                if data.get(wf_key) is not None:
                    xdata = [10*10**-6/59_400*np.arange(len(data[wf_key]))]
                    ydata = [data[wf_key]]
                    formats = ['-']
                    xdata.append(data.get(times_key, np.array([])))
                    ydata.append(data.get(heights_key, np.array([])))
                    formats.append('.')
                    superpose_fig.add(XYPlot(
                        nevt, f'{self.key} ch{chan}',
                        xdata=xdata, ydata=ydata, formats=formats,
                    ))
            publish.send(f'{self.key} waveform hit found', superpose_fig)

        # ---- accumulated waveform (cast + save) ----
        if self.return_waveform:
            wf_fig = MultiPlot(self.n_accumulated, f'{self.key} accumulated waveform', ncols=4)
            for chan in self.channels:
                wf_fig.add(XYPlot(
                    self.n_accumulated, f'{self.key} ch{chan}',
                    np.arange(len(self.accum_dict[f'{self.key}_{chan}_accum'])),
                    self.accum_dict[f'{self.key}_{chan}_accum'],
                    xlabel='HSD index', ylabel='adu',
                ))
            publish.send(f'{self.key} accumulated waveform', wf_fig)

        # ---- accumulated ToF / peak heights / max (cast + save) ----
        if self.hf_cnfg is not None:
            tof_fig = MultiPlot(self.n_accumulated, f'{self.key} ToF spectra', ncols=4)
            for chan in self.channels:
                tof_fig.add(XYPlot(
                    self.n_accumulated, f'{self.key} ch{chan}',
                    self.bins['times'], self.accum_dict[f'{self.key}_times_{chan}_accum'],
                    xlabel='time (s)', ylabel='counts',
                ))
            publish.send(f'{self.key} tof', tof_fig)

            ph_fig = MultiPlot(self.n_accumulated, f'{self.key} peak heights', ncols=4)
            for chan in self.channels:
                ph_fig.add(XYPlot(
                    self.n_accumulated, f'{self.key} ch{chan}',
                    self.bins['peak_heights'], self.accum_dict[f'{self.key}_peak_heights_{chan}_accum'],
                    xlabel='height / adu', ylabel='counts',
                ))
            publish.send(f'{self.key} peak heights', ph_fig)

            max_fig = MultiPlot(self.n_accumulated, f'{self.key} waveform max', ncols=4)
            for chan in self.channels:
                max_fig.add(XYPlot(
                    self.n_accumulated, f'{self.key} ch{chan}',
                    self.bins['max'], self.accum_dict[f'{self.key}_max_{chan}_accum'],
                    xlabel='max / adu', ylabel='counts',
                ))
            publish.send(f'{self.key} max', max_fig)

            # ---- hits-per-shot stripchart (cast-only; live moving window) ----
            t_since_start = time.time() - self.start_time
            strip_fig = MultiPlot(self.n_accumulated, f'{self.key} hits per shot stripchart', ncols=4)
            for chan in self.channels:
                times = data.get(f'var_{self.key}_times_{chan}')
                if times is not None:
                    self.hits_strip[chan].append(t_since_start, [len(times)])
                strip_fig.add(self.hits_strip[chan].update_plot(self.n_accumulated, send=False))
            publish.send(f'{self.key} hits per shot stripchart', strip_fig)

    def save_data(self):
        figs = []
        N = self.n_accumulated

        ncols = 4
        nchan = len(self.channels)
        nrows = int(np.ceil(nchan / ncols))

        def _grid(title_suffix, ykey, xbins, xlabel, ylabel):
            '''One figure, one subplot per channel, wrapped at 4 columns.'''
            fig, axes = plt.subplots(nrows, ncols,
                                     figsize=(3.2*ncols, 2.8*nrows),
                                     squeeze=False)
            flat = axes.flatten()
            for ax, chan in zip(flat, self.channels):
                ax.plot(xbins, self.accum_dict[ykey(chan)])
                ax.set_xlabel(xlabel); ax.set_ylabel(ylabel)
                ax.set_title(f'ch{chan}')
            # hide any unused subplots in the last row
            for ax in flat[nchan:]:
                ax.set_visible(False)
            fig.suptitle(f'{self.key} {title_suffix} (N={N})')
            fig.tight_layout()
            return fig

        if self.hf_cnfg is not None:
            figs.append((f'{self.key} ToF',
                _grid('ToF spectra', lambda c: f'{self.key}_times_{c}_accum',
                      self.bins['times'], 'time (s)', 'counts')))
            figs.append((f'{self.key} peak heights',
                _grid('peak heights', lambda c: f'{self.key}_peak_heights_{c}_accum',
                      self.bins['peak_heights'], 'height / adu', 'counts')))
            figs.append((f'{self.key} max',
                _grid('waveform max', lambda c: f'{self.key}_max_{c}_accum',
                      self.bins['max'], 'max / adu', 'counts')))

        if self.return_waveform:
            fig, axes = plt.subplots(nrows, ncols,
                                     figsize=(3.2*ncols, 2.8*nrows),
                                     squeeze=False)
            flat = axes.flatten()
            for ax, chan in zip(flat, self.channels):
                arr = self.accum_dict[f'{self.key}_{chan}_accum']
                ax.plot(np.arange(len(arr)), arr)
                ax.set_xlabel('HSD index'); ax.set_ylabel('adu'); ax.set_title(f'ch{chan}')
            for ax in flat[nchan:]:
                ax.set_visible(False)
            fig.suptitle(f'{self.key} accumulated waveform (N={N})')
            fig.tight_layout()
            figs.append((f'{self.key} accumulated waveform', fig))

        return figs

    def plot_data(self, data, nevt=0):
        self.accumulate_data(data)
        self.cast_data(data, nevt)

class HSD_DREAM_plotter():
    '''
    Publishes: single-shot traces + found hits (one MultiPlot per wire), accumulated ToF
    spectra and peak-height histograms (one MultiPlot each, all wires/channels).
    '''
    def __init__(self, key, det_cnfg):
        self.key = key
        self.accumulation_cnfg = det_cnfg['accumulation_cnfg']
        self.return_waveform = det_cnfg.get('return_waveform', False)
        self.wires = det_cnfg.get('wires', ['mcp', 'u', 'v', 'w'])
        self.channels = det_cnfg.get('channels', {'mcp': [0], 'u': [0, 1], 'v': [0, 1], 'w': [0, 1]})

        # time axis of the (roi-cut) trace, built once
        n_samples = 59_400
        roi = det_cnfg.get('roi')
        lo = val2hsd(roi[0], 'floor') if roi is not None else 0
        hi = min(val2hsd(roi[1], 'ceil'), n_samples) if roi is not None else n_samples
        self.trace_times = 10e-6 / n_samples * np.arange(lo, hi)

        self.edges = {
            'times':        np.arange(*self.accumulation_cnfg['times_edges']),
            'peak_heights': np.arange(*self.accumulation_cnfg['peak_heights_edges']),
            'tsum':         np.arange(*self.accumulation_cnfg['tsum_edges']),
            'diff':         np.arange(*self.accumulation_cnfg['diff_edges']),
            'n':            np.arange(*self.accumulation_cnfg['n_edges']),
            'y':            np.arange(*self.accumulation_cnfg['y_edges']),
            'z':            np.arange(*self.accumulation_cnfg['z_edges']),
            'tof':          np.arange(*self.accumulation_cnfg['tof_edges']),
            'r':            np.arange(*self.accumulation_cnfg['r_edges']),
            'm':            np.arange(*self.accumulation_cnfg['m_edges']),
        }

        self.reconstruction = det_cnfg.get('reconstruction', 'hitfinder')
        self.hr_cnfg = det_cnfg['hr_cnfg']                      # rMCP and tsum_hw_* marks
        self.bins = {k: 0.5 * (v[:-1] + v[1:]) for k, v in self.edges.items()}
        self.init_buffer()

    def init_buffer(self):
        
        self.accum_dict = {}

        for wire in self.wires:
            for chan in self.channels[wire]:
                for q in ('times', 'peak_heights','n'):
                    self.accum_dict[f'{self.key}_{wire}_{q}_{chan}_accum'] = np.zeros_like(self.bins[q])

        for layer in ('u', 'v', 'w'):
            self.accum_dict[f'{self.key}_tsum_diff_{layer}_accum'] = np.zeros(
                (len(self.bins['diff']), len(self.bins['tsum'])))


        self.accum_dict[f'{self.key}_n_accum'] = np.zeros_like(self.bins['n'])
        self.accum_dict[f'{self.key}_m_accum'] = np.zeros_like(self.bins['m'])

        self.accum_dict[f'{self.key}_r_accum'] = np.zeros_like(self.bins['r'])

        n_y, n_z, n_tof = len(self.bins['y']), len(self.bins['z']), len(self.bins['tof'])

        self.accum_dict[f'{self.key}_detector_accum'] = np.zeros((n_z, n_y))        # H[z, y]
        self.accum_dict[f'{self.key}_fish_y_accum'] = np.zeros((n_y, n_tof))       # H[y, tof]
        self.accum_dict[f'{self.key}_fish_z_accum'] = np.zeros((n_z, n_tof))       # H[z, tof]

    def accumulate_data(self, data):
        for wire in self.wires:
            for chan in self.channels[wire]:
                for q in ('times', 'peak_heights','n'):
                    k = f'{self.key}_{wire}_{q}_{chan}_accum'

                    self.accum_dict[k] += data[k]
        for layer in ('u', 'v', 'w'):
            k = f'{self.key}_tsum_diff_{layer}_accum'
            self.accum_dict[k] += data[k]

        self.accum_dict[f'{self.key}_n_accum'] += data[f'{self.key}_n_accum']

        self.accum_dict[f'{self.key}_m_accum'] += data[f'{self.key}_m_accum']

        # detector histograms
        self.accum_dict[f'{self.key}_r_accum'] += data[f'{self.key}_r_accum']
        
        for q in ('detector', 'fish_y', 'fish_z'):
            k = f'{self.key}_{q}_accum'
            self.accum_dict[k] += data[k]

    def plot_data(self, data, nevt=0):
        # single-shot traces with hits superposed: one figure, one panel per wire/channel
        if self.return_waveform:
            fig = MultiPlot(nevt, f'{self.key} trace + hits', ncols=4)
            for wire in self.wires:
                for chan in self.channels[wire]:
                    wf = data.get(f'{self.key}_{wire}_{chan}')
                    if wf is None:
                        continue
                    fig.add(XYPlot(
                        nevt, f'{self.key} {wire} ch{chan}',
                        
                        xdata=[
                               self.trace_times,
                               data.get(f'var_{self.key}_{wire}_times_{chan}', np.array([]))
                               ],
                        
                        ydata=[
                                wf, 
                               data.get(f'var_{self.key}_{wire}_peak_heights_{chan}', np.array([]))
                               ],
                        
                        formats=['-', '.'],
                        xlabel='time (s)', ylabel='adu',
                    ))
            publish.send(f'{self.key} trace hits', fig)

        self.accumulate_data(data)

        # ToF spectra
        tof_fig = MultiPlot(nevt, f'{self.key} ToF spectra', ncols=4)
        for wire in self.wires:
            for chan in self.channels[wire]:
                tof_fig.add(XYPlot(
                    nevt, f'{self.key} {wire} ch{chan}',
                    self.bins['times'],
                    self.accum_dict[f'{self.key}_{wire}_times_{chan}_accum'],
                    xlabel='time (s)', ylabel='counts',
                ))
        publish.send(f'{self.key} tof', tof_fig)

        # peak heights
        ph_fig = MultiPlot(nevt, f'{self.key} peak heights', ncols=4)
        for wire in self.wires:
            for chan in self.channels[wire]:
                ph_fig.add(XYPlot(
                    nevt, f'{self.key} {wire} ch{chan}',
                    self.bins['peak_heights'],
                    self.accum_dict[f'{self.key}_{wire}_peak_heights_{chan}_accum'],
                    xlabel='height / adu', ylabel='counts',
                ))
        publish.send(f'{self.key} peak heights', ph_fig)

        # CFD hits per shot, before reconstruction
        nh_fig = MultiPlot(nevt, f'{self.key} CFD hits per shot', ncols=4)
        for wire in self.wires:
            for chan in self.channels[wire]:
                nh_fig.add(XYPlot(
                    nevt, f'{self.key} {wire} ch{chan}',
                    self.bins['n'],
                    self.accum_dict[f'{self.key}_{wire}_n_{chan}_accum'],
                    xlabel='CFD hits per shot', ylabel='shots',
                ))
        publish.send(f'{self.key} cfd hits per shot', nh_fig)

  # hexanode diagnostics: 2D time-sum vs time-difference and its two projections
        hists = {layer: self.accum_dict[f'{self.key}_tsum_diff_{layer}_accum'] for layer in ('u', 'v', 'w')}

        fig = MultiPlot(nevt, f'{self.key} tsum vs diff', ncols=3)
        for layer, H in hists.items():
            img = H.T                                           # rows: tsum, columns: diff
            fig.add(Image(nevt, f'{self.key} {layer} tsum (y) vs diff (x)', img,
                          aspect_ratio=img.shape[1] / img.shape[0]))
        publish.send(f'{self.key} tsum vs diff', fig)

        fig = MultiPlot(nevt, f'{self.key} tsum', ncols=3)
        for layer, H in hists.items():
            fig.add(XYPlot(nevt, f'{self.key} {layer} tsum', self.bins['tsum'], H.sum(axis=0),
                           xlabel='time sum - tsum_avg (ns)', ylabel='counts'))
        publish.send(f'{self.key} tsum', fig)

        fig = MultiPlot(nevt, f'{self.key} diff', ncols=3)
        for layer, H in hists.items():
            fig.add(XYPlot(nevt, f'{self.key} {layer} diff', self.bins['diff'], H.sum(axis=1),
                           xlabel='time difference (ns)', ylabel='counts'))


        # reconstructed hits per shot, after the time-sum filtering
        fig = MultiPlot(nevt, f'{self.key} reconstructed hits per shot', ncols=1)
        fig.add(XYPlot(nevt, f'{self.key} n', self.bins['n'], self.accum_dict[f'{self.key}_n_accum'],
                       xlabel='reconstructed hits per shot', ylabel='shots'))
        publish.send(f'{self.key} reconstructed n', fig)

        # detector image (z vs y, mm) and the two position projections
        detector = self.accum_dict[f'{self.key}_detector_accum']        # rows: z, columns: y
        fig = MultiPlot(nevt, f'{self.key} detector image', ncols=1)
        fig.add(Image(nevt, f'{self.key} z (y axis) vs y (x axis)', detector, aspect_ratio=1))
        publish.send(f'{self.key} detector', fig)

        # fish plots: position (y axis) vs time of flight (x axis)
        fish_y = self.accum_dict[f'{self.key}_fish_y_accum']            # rows: y, columns: tof
        fish_z = self.accum_dict[f'{self.key}_fish_z_accum']            # rows: z, columns: tof
        fig = MultiPlot(nevt, f'{self.key} fish plots', ncols=2)
        fig.add(Image(nevt, f'{self.key} y (y axis) vs tof (x axis)', fish_y, aspect_ratio=2))
        fig.add(Image(nevt, f'{self.key} z (y axis) vs tof (x axis)', fish_z, aspect_ratio=2))
        publish.send(f'{self.key} fish', fig)

        # 1D projections of the 2D histograms: y, z, tof (hits outside the y/z range are not counted)
        fig = MultiPlot(nevt, f'{self.key} projections', ncols=3)
        fig.add(XYPlot(nevt, f'{self.key} y', self.bins['y'], detector.sum(axis=0),
                       xlabel='y (mm)', ylabel='counts'))
        fig.add(XYPlot(nevt, f'{self.key} z', self.bins['z'], detector.sum(axis=1),
                       xlabel='z (mm)', ylabel='counts'))
        fig.add(XYPlot(nevt, f'{self.key} tof', self.bins['tof'], fish_y.sum(axis=0),
                       xlabel='time of flight (s)', ylabel='counts'))
        publish.send(f'{self.key} projections', fig)

        # radius on the detector, with the MCP edge marked
        r_hist = self.accum_dict[f'{self.key}_r_accum']
        r_mcp = self.hr_cnfg['rMCP']
        fig = MultiPlot(nevt, f'{self.key} radial', ncols=1)
        fig.add(XYPlot(nevt, f'{self.key} r',
                       xdata=[self.bins['r'], [r_mcp, r_mcp]],
                       ydata=[r_hist, [0, r_hist.max()]],
                       formats=['-', '--'],
                       xlabel='r (mm)', ylabel='counts'))
        publish.send(f'{self.key} radial', fig)

        # method code of the sorter's reconstruction (the hitfinder has none)
        if self.reconstruction == 'sorter':
            fig = MultiPlot(nevt, f'{self.key} method code', ncols=1)
            fig.add(XYPlot(nevt, f'{self.key} m', self.bins['m'], self.accum_dict[f'{self.key}_m_accum'],
                           xlabel='sorter method code', ylabel='hits'))
            publish.send(f'{self.key} method', fig)

class HSD_scan_plotter(HSD_plotter):
    '''
    Extends HSD_plotter with a 2D (scan-position x ToF) image per channel.
    Reads the scan axis from the scantab so the image y-axis
    is the physical scanned values.
    '''
    def __init__(self, key, det_cnfg):
        self.scan_buffer = det_cnfg['accumulation_cnfg'].get('scan_buffer', 100)
        self.scan_axis = np.arange(0, self.scan_buffer)
        super().__init__(key, det_cnfg)

    def init_buffer(self):
        super().init_buffer()
        self.accum_dict[f'{self.key}_scan_spec_nevt'] = np.zeros(self.scan_buffer)
        # server-side 2D accumulators, one per channel
        for chan in self.channels:
            self.accum_dict[f'{self.key}_{chan}_scan_spec'] = np.zeros(
                (self.scan_buffer, len(self.bins['times']))
            )

    def accumulate_data(self, data):
        # base HSD accumulation + n_accumulated increment
        super().accumulate_data(data)
        # sum the workers' 2D maps and per-bin counts into the server accumulator
        self.accum_dict[f'{self.key}_scan_spec_nevt'] += data[f'{self.key}_scan_spec_nevt']
        for chan in self.channels:
            self.accum_dict[f'{self.key}_{chan}_scan_spec'] += data[f'{self.key}_{chan}_scan_spec']

    def cast_data(self, data, nevt=0):
        # base HSD psmon figures (ToF/max/peak-heights/waveform/superpose/stripchart)
        super().cast_data(data, nevt)

        # counts per scan bin
        scan_counts_fig = XYPlot(
            self.n_accumulated, f'{self.key} counts per scan bin',
            self.scan_axis, self.accum_dict[f'{self.key}_scan_spec_nevt'],
            xlabel='scan bin', ylabel='counts in bin',
        )
        publish.send(f'{self.key} counts per scan bin', scan_counts_fig)

        # one Image per channel: ToF vs scan
        scan_fig = MultiPlot(self.n_accumulated, f'{self.key} ToF vs scan',
                             ncols=len(self.channels))
        for chan in self.channels:
            scan_fig.add(Image(
                self.n_accumulated, f'{self.key} ch{chan}',
                self.accum_dict[f'{self.key}_{chan}_scan_spec'],
                xlabel='ToF bin', ylabel='scan bin',
                aspect_lock=False,
            ))
        publish.send(f'{self.key} scan spectrum', scan_fig)

    def save_data(self):
        # base HSD accumulated figures (ToF/max/peak-heights/waveform), 4-col wrapped
        figs = super().save_data()
        N = self.n_accumulated

        ncols = 4
        nchan = len(self.channels)
        nrows = int(np.ceil(nchan / ncols))

        # counts per scan bin (single panel)
        fig, ax = plt.subplots(figsize=(5, 3.5))
        ax.plot(self.scan_axis, self.accum_dict[f'{self.key}_scan_spec_nevt'])
        ax.set_xlabel('scan bin'); ax.set_ylabel('counts in bin')
        ax.set_title(f'{self.key} counts per scan bin (N={N})')
        fig.tight_layout()
        figs.append((f'{self.key} counts per scan bin', fig))

        # ToF-vs-scan image per channel (wrapped grid of imshow panels)
        fig, axes = plt.subplots(nrows, ncols,
                                 figsize=(3.5*ncols, 3.0*nrows), squeeze=False)
        flat = axes.flatten()
        for ax, chan in zip(flat, self.channels):
            im = ax.imshow(
                self.accum_dict[f'{self.key}_{chan}_scan_spec'],
                aspect='auto', origin='lower',
            )
            ax.set_xlabel('ToF bin'); ax.set_ylabel('scan bin')
            ax.set_title(f'ch{chan}')
            fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        for ax in flat[nchan:]:
            ax.set_visible(False)
        fig.suptitle(f'{self.key} ToF vs scan (N={N})')
        fig.tight_layout()
        figs.append((f'{self.key} ToF vs scan', fig))

        return figs

    # plot_data inherited from HSD_plotter: accumulate_data + cast_data
class HSD_pv_fly_scan_plotter(HSD_plotter):

    def __init__(self, key, det_cnfg):
        self.pv_name  = det_cnfg['accumulation_cnfg'].get('pv_name', None)
        self.pv_round = det_cnfg['accumulation_cnfg'].get('pv_round', 3)
        super().__init__(key, det_cnfg)

    def init_buffer(self):
        super().init_buffer()
        # server-side unbounded tally: {pv_value: {chan: [count_sum, nevt_sum]}}
        from collections import defaultdict
        self.pv_tally = defaultdict(dict)

    def _merge(self, data):
        '''Fold this callback's per-worker arrays into the server tally, keyed by
        PV value so different workers' rows for the same value combine.'''
        vals  = data[f'{self.key}_pv_values']
        nevts = data[f'{self.key}_pv_nevt']
        for i in range(len(vals)):
            if np.isnan(vals[i]) or nevts[i] == 0:
                continue
            v = round(float(vals[i]), self.pv_round)
            for chan in self.channels:
                counts = data[f'{self.key}_{chan}_pv_counts']
                slot = self.pv_tally[v].setdefault(chan, [0.0, 0.0])
                slot[0] += counts[i]
                slot[1] += nevts[i]

    def _mean_hits(self, chan):
        '''Sorted (pv_values, mean_hits_per_shot) for one channel from the tally.'''
        xs, ys = [], []
        for v in sorted(self.pv_tally):
            slot = self.pv_tally[v].get(chan)
            if slot and slot[1] > 0:
                xs.append(v)
                ys.append(slot[0] / slot[1])
        return np.array(xs), np.array(ys)

    def plot_data(self, data, nevt=0):
        # base HSD figures (ToF/max/peak-heights) + n_accumulated increment
        super().plot_data(data, nevt)

        # merge this flush by value
        self._merge(data)

        # mean hits per shot vs PV, one subplot per channel (wrapped at 4)
        fig = MultiPlot(self.n_accumulated,
                        f'{self.key} electron yield vs {self.pv_name}',
                        ncols=min(len(self.channels), 4))
        for chan in self.channels:
            xs, ys = self._mean_hits(chan)
            fig.add(XYPlot(
                self.n_accumulated, f'{self.key} ch{chan}',
                xs, ys,
                xlabel=self.pv_name, ylabel='mean hits / shot',
                formats='o',
            ))
        publish.send(f'{self.key} yield vs pv', fig)

        # counts-per-pv-bin diagnostic (how many shots at each PV value)
        xs = sorted(self.pv_tally)
        # nevt is the same across channels (per-row shot count), take first chan
        c0 = self.channels[0]
        counts_per_bin = [self.pv_tally[v][c0][1] for v in xs if c0 in self.pv_tally[v]]
        xs_c = [v for v in xs if c0 in self.pv_tally[v]]
        cnt_fig = XYPlot(self.n_accumulated, f'{self.key} shots per pv value',
                         np.array(xs_c), np.array(counts_per_bin),
                         xlabel=self.pv_name, ylabel='shots', formats='o')
        publish.send(f'{self.key} shots per pv', cnt_fig)

    def save_data(self):
        '''Matplotlib: mean-hits-vs-PV per channel (4-col wrapped) for the elog.'''
        figs = super().save_data()
        N = self.n_accumulated

        ncols = min(len(self.channels), 4)
        nchan = len(self.channels)
        nrows = int(np.ceil(nchan / ncols))

        fig, axes = plt.subplots(nrows, ncols,
                                 figsize=(3.2*ncols, 2.8*nrows), squeeze=False)
        flat = axes.flatten()
        for ax, chan in zip(flat, self.channels):
            xs, ys = self._mean_hits(chan)
            ax.plot(xs, ys, 'o')
            ax.set_xlabel(self.pv_name); ax.set_ylabel('mean hits / shot')
            ax.set_title(f'ch{chan}')
        for ax in flat[nchan:]:
            ax.set_visible(False)
        fig.suptitle(f'{self.key} electron yield vs {self.pv_name} (N={N})')
        fig.tight_layout()
        figs.append((f'{self.key} yield vs {self.pv_name}', fig))

        return figs

class HSD_xgmd_plotter(HSD_plotter):
    def __init__(self, key, det_cnfg):
        self.xgmd_edges = np.arange(*det_cnfg['accumulation_cnfg']['xgmd_edges'])
        self.xgmd_bins  = 0.5*(self.xgmd_edges[:-1] + self.xgmd_edges[1:])
        super().__init__(key, det_cnfg)

    def init_buffer(self):
        super().init_buffer()
        for chan in self.channels:
            self.accum_dict[f'{self.key}_hits_xgmd_{chan}_sum']  = np.zeros_like(self.xgmd_bins)
            self.accum_dict[f'{self.key}_hits_xgmd_{chan}_nevt'] = np.zeros_like(self.xgmd_bins)

    def accumulate_data(self, data):
        # base HSD accumulation + n_accumulated increment
        super().accumulate_data(data)
        # xgmd-binned hits from workers
        for chan in self.channels:
            self.accum_dict[f'{self.key}_hits_xgmd_{chan}_sum']  += data[f'{self.key}_hits_xgmd_{chan}_sum']
            self.accum_dict[f'{self.key}_hits_xgmd_{chan}_nevt'] += data[f'{self.key}_hits_xgmd_{chan}_nevt']

    def _mean_hits_vs_xgmd(self, chan):
        '''Mean hits per shot in each xgmd bin for one channel, from the accumulators.'''
        nevt_arr = self.accum_dict[f'{self.key}_hits_xgmd_{chan}_nevt']
        return np.where(
            nevt_arr > 0,
            self.accum_dict[f'{self.key}_hits_xgmd_{chan}_sum'] / nevt_arr,
            0,
        )

    def cast_data(self, data, nevt=0):
        # base HSD psmon figures
        super().cast_data(data, nevt)

        # mean hits per shot vs xgmd per channel
        hits_xgmd_fig = MultiPlot(self.n_accumulated, f'{self.key} hits per shot vs xgmd', ncols=4)
        for chan in self.channels:
            hits_xgmd_fig.add(XYPlot(
                self.n_accumulated, f'{self.key} ch{chan}',
                self.xgmd_bins, self._mean_hits_vs_xgmd(chan),
                xlabel='xgmd / mJ', ylabel='mean hits per shot',
                formats='o',
            ))
        publish.send(f'{self.key} hits per shot vs xgmd', hits_xgmd_fig)

    def save_data(self):
        # base HSD accumulated figures (ToF/max/peak-heights/waveform)
        figs = super().save_data()
        N = self.n_accumulated

        ncols = 4
        nchan = len(self.channels)
        nrows = int(np.ceil(nchan / ncols))

        fig, axes = plt.subplots(nrows, ncols,
                                 figsize=(3.2*ncols, 2.8*nrows), squeeze=False)
        flat = axes.flatten()
        for ax, chan in zip(flat, self.channels):
            ax.plot(self.xgmd_bins, self._mean_hits_vs_xgmd(chan), 'o')
            ax.set_xlabel('xgmd / mJ'); ax.set_ylabel('mean hits per shot')
            ax.set_title(f'ch{chan}')
        for ax in flat[nchan:]:
            ax.set_visible(False)
        fig.suptitle(f'{self.key} hits per shot vs xgmd (N={N})')
        fig.tight_layout()
        figs.append((f'{self.key} hits per shot vs xgmd', fig))

        return figs

    # plot_data inherited from HSD_plotter: accumulate_data + cast_data

class HSD_DuckGoose_plotter(HSD_xgmd_plotter):
    def __init__(self, key, det_cnfg):
        self.birds = ['duck', 'goose']
        super().__init__(key, det_cnfg)

    def init_buffer(self):
        super().init_buffer()
        for bird in self.birds:
            for chan in self.channels:
                self.accum_dict[f'{self.key}_times_{chan}_{bird}_accum'] = np.zeros_like(self.bins['times'])
                if self.return_waveform:
                    self.accum_dict[f'{self.key}_{chan}_{bird}_accum'] = np.zeros(len(self.roi_inds))
        self.xgmd_accum = {bird: 0.0 for bird in self.birds}

    def accumulate_data(self, data):
        # base HSD + xgmd accumulation
        super().accumulate_data(data)

        for bird in self.birds:
            self.xgmd_accum[bird] += data.get(f'{self.key}_{bird}_xgmd_sum')
            for chan in self.channels:
                self.accum_dict[f'{self.key}_times_{chan}_{bird}_accum'] += data[f'{self.key}_times_{chan}_{bird}_accum']
                if self.return_waveform:
                    self.accum_dict[f'{self.key}_{chan}_{bird}_accum'] += data[f'{self.key}_{chan}_{bird}_accum']

    def _norm_dg(self, accum_key_fn):
        def _norm(bird, chan):
            denom = self.xgmd_accum[bird]
            arr = self.accum_dict[accum_key_fn(chan, bird)]
            return arr / denom if denom else np.zeros_like(arr)
        def per_chan(chan):
            d = _norm('duck', chan)
            g = _norm('goose', chan)
            return d, g, d - g
        return per_chan

    def cast_data(self, data, nevt=0):
        # base HSD + xgmd psmon figures
        super().cast_data(data, nevt)

        # normalized duck/goose ToF overlaid per channel
        tof_norm = self._norm_dg(lambda chan, bird: f'{self.key}_times_{chan}_{bird}_accum')
        tof_dg_fig = MultiPlot(self.n_accumulated, f'{self.key} ToF duck/goose', ncols=4)
        for chan in self.channels:
            d, g, diff = tof_norm(chan)
            tof_dg_fig.add(XYPlot(
                self.n_accumulated, f'{self.key} ch{chan}',
                xdata=[self.bins['times']]*3,
                ydata=[d, g, diff],
                xlabel='time (s)', ylabel='counts',
                formats=['-', '-', '-'],
            ))
        publish.send(f'{self.key} tof duck/goose', tof_dg_fig)

        # normalized duck/goose accumulated waveform per channel
        if self.return_waveform:
            wf_norm = self._norm_dg(lambda chan, bird: f'{self.key}_{chan}_{bird}_accum')
            wf_dg_fig = MultiPlot(self.n_accumulated, f'{self.key} waveform duck/goose', ncols=4)
            for chan in self.channels:
                d, g, diff = wf_norm(chan)
                wf_dg_fig.add(XYPlot(
                    self.n_accumulated, f'{self.key} ch{chan}',
                    xdata=[self.roi_inds]*3,
                    ydata=[d, g, diff],
                    xlabel='HSD index', ylabel='adu',
                    formats=['-', '-', '-'],
                ))
            publish.send(f'{self.key} waveform duck/goose', wf_dg_fig)

    def save_data(self):
        # base HSD + xgmd accumulated figures
        figs = super().save_data()
        N = self.n_accumulated

        ncols = 4
        nchan = len(self.channels)
        nrows = int(np.ceil(nchan / ncols))

        def _dg_grid(title_suffix, xaxis, accum_key_fn, xlabel, ylabel):
            norm = self._norm_dg(accum_key_fn)
            fig, axes = plt.subplots(nrows, ncols,
                                     figsize=(3.2*ncols, 2.8*nrows), squeeze=False)
            flat = axes.flatten()
            for ax, chan in zip(flat, self.channels):
                d, g, diff = norm(chan)
                ax.plot(xaxis, d,    label='duck')
                ax.plot(xaxis, g,    label='goose')
                ax.plot(xaxis, diff, label='duck-goose')
                ax.set_xlabel(xlabel); ax.set_ylabel(ylabel); ax.set_title(f'ch{chan}')
            flat[0].legend(fontsize='small')
            for ax in flat[nchan:]:
                ax.set_visible(False)
            fig.suptitle(f'{self.key} {title_suffix} (N={N})')
            fig.tight_layout()
            return fig

        figs.append((f'{self.key} ToF duck/goose',
            _dg_grid('ToF duck/goose', self.bins['times'],
                     lambda chan, bird: f'{self.key}_times_{chan}_{bird}_accum',
                     'time (s)', 'counts')))

        if self.return_waveform:
            figs.append((f'{self.key} waveform duck/goose',
                _dg_grid('waveform duck/goose', self.roi_inds,
                         lambda chan, bird: f'{self.key}_{chan}_{bird}_accum',
                         'HSD index', 'adu')))

        return figs

    # plot_data inherited from HSD_plotter: accumulate_data + cast_data


class HSD_scan_DuckGoose_plotter(HSD_DuckGoose_plotter):
    '''
    Plotter for HSD_scan_DuckGoose_Analyzer.
    Per channel, shows ToF-vs-scan for:
      - duck, normalized per duck shot
      - duck - goose, each normalized per its own shot count
    Per-bird normalization matters because duck and goose shot counts per scan
    row aren't guaranteed to match. No xGMD normalization here.
    '''
    birds = ['duck', 'goose']

    def __init__(self, key, det_cnfg):
        self.scan_buffer = det_cnfg['accumulation_cnfg'].get('scan_buffer', 100)
        self.scan_axis = np.arange(0, self.scan_buffer)
        super().__init__(key, det_cnfg)

    def init_buffer(self):
        super().init_buffer()
        for bird in self.birds:
            self.accum_dict[f'{self.key}_scan_spec_nevt_{bird}'] = np.zeros(self.scan_buffer)
            self.accum_dict[f'{self.key}_scan_spec_xgmd_{bird}'] = np.zeros(self.scan_buffer)
            for chan in self.channels:
                self.accum_dict[f'{self.key}_{chan}_scan_spec_{bird}'] = np.zeros(
                    (self.scan_buffer, len(self.bins['times']))
                )

    def accumulate_data(self, data):
        super().accumulate_data(data)
        for bird in self.birds:
            self.accum_dict[f'{self.key}_scan_spec_nevt_{bird}'] += data[f'{self.key}_scan_spec_nevt_{bird}']
            self.accum_dict[f'{self.key}_scan_spec_xgmd_{bird}'] += data[f'{self.key}_scan_spec_xgmd_{bird}']
            for chan in self.channels:
                self.accum_dict[f'{self.key}_{chan}_scan_spec_{bird}'] += data[f'{self.key}_{chan}_scan_spec_{bird}']

    # ---- shared by cast_data and save_data ----
    def _per_shot(self, chan, bird):
        '''ToF-vs-scan image divided by that bird's shot count per scan row (0 where no shots).'''
        spec = self.accum_dict[f'{self.key}_{chan}_scan_spec_{bird}']
        n = self.accum_dict[f'{self.key}_scan_spec_xgmd_{bird}'][:, None]
        return np.divide(spec, n, out=np.zeros_like(spec), where=n > 0)

    def _diff(self, chan):
        return self._per_shot(chan, 'duck') - self._per_shot(chan, 'goose')

    def cast_data(self, data, nevt=0):
        super().cast_data(data, nevt)

        # shots per scan bin, duck and goose
        counts_fig = MultiPlot(self.n_accumulated, f'{self.key} shots per scan bin', ncols=2)
        for bird in self.birds:
            counts_fig.add(XYPlot(
                self.n_accumulated, f'{self.key} {bird}',
                self.scan_axis, self.accum_dict[f'{self.key}_scan_spec_nevt_{bird}'],
                xlabel='scan bin', ylabel='shots',
            ))
        publish.send(f'{self.key} shots per scan bin', counts_fig)

        # duck spectrum, per channel
        duck_fig = MultiPlot(self.n_accumulated, f'{self.key} duck ToF vs scan',
                             ncols=len(self.channels))
        for chan in self.channels:
            duck_fig.add(Image(
                self.n_accumulated, f'{self.key} ch{chan} duck',
                self._per_shot(chan, 'duck'),
                xlabel='ToF bin', ylabel='scan bin', aspect_lock=False,
            ))
        publish.send(f'{self.key} duck scan spectrum', duck_fig)

        # duck - goose, per channel
        diff_fig = MultiPlot(self.n_accumulated, f'{self.key} duck-goose ToF vs scan',
                             ncols=len(self.channels))
        for chan in self.channels:
            diff_fig.add(Image(
                self.n_accumulated, f'{self.key} ch{chan} duck-goose',
                self._diff(chan),
                xlabel='ToF bin', ylabel='scan bin', aspect_lock=False,
            ))
        publish.send(f'{self.key} duck-goose scan spectrum', diff_fig)

    def save_data(self):
        figs = super().save_data()
        N = self.n_accumulated

        ncols = 4
        nchan = len(self.channels)
        nrows = int(np.ceil(nchan / ncols))

        # shots per scan bin, duck and goose on one axis
        fig, ax = plt.subplots(figsize=(5, 3.5))
        for bird in self.birds:
            ax.plot(self.scan_axis, self.accum_dict[f'{self.key}_scan_spec_nevt_{bird}'], label=bird)
        ax.set_xlabel('scan bin'); ax.set_ylabel('shots'); ax.legend()
        ax.set_title(f'{self.key} shots per scan bin (N={N})')
        fig.tight_layout()
        figs.append((f'{self.key} shots per scan bin', fig))

        def grid(get_img, title, diverging=False):
            fig, axes = plt.subplots(nrows, ncols,
                                     figsize=(3.5*ncols, 3.0*nrows), squeeze=False)
            flat = axes.flatten()
            for ax, chan in zip(flat, self.channels):
                img = get_img(chan)
                kw = {}
                if diverging:
                    m = np.max(np.abs(img)) or 1.0      # symmetric so zero is white
                    kw = dict(cmap='RdBu_r', vmin=-m, vmax=m)
                im = ax.imshow(img, aspect='auto', origin='lower', **kw)
                ax.set_xlabel('ToF bin'); ax.set_ylabel('scan bin')
                ax.set_title(f'ch{chan}')
                fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
            for ax in flat[nchan:]:
                ax.set_visible(False)
            fig.suptitle(f'{self.key} {title} (N={N})')
            fig.tight_layout()
            return fig

        figs.append((f'{self.key} duck ToF vs scan',
                     grid(lambda c: self._per_shot(c, 'duck'), 'duck ToF vs scan')))
        figs.append((f'{self.key} duck-goose ToF vs scan',
                     grid(self._diff, 'duck-goose ToF vs scan', diverging=True)))
        return figs



class Piranha_plotter():
    '''
    Plotter for FZP/Piranha data with running mean and decay average

    Inits
        key (str): detector output name
        det_cnfg (dict): detector configuration dictionary
            plotting_cnfg (dict):
                pir_avg (int): half-life in callbacks for decay average (default 0 = no decay)
                events_per_callback (int): number of events per callback for per-shot normalization (default 1)
    '''
    def __init__(self, key, det_cnfg):
        self.key               = key
        self.accumulation_cnfg = det_cnfg['accumulation_cnfg']
        self.plotting_cnfg     = det_cnfg.get('plotting_cnfg', {})

        self.roi = det_cnfg.get('roi', (0, 2048))
        self.roi_len = np.ptp(self.roi)

        self.pir_avg   = self.plotting_cnfg.get('avg_N', 0)
        self.pir_gamma = 1 - np.exp(-np.log(2) * self.pir_avg) if self.pir_avg > 0 else 0.0
        self.events_per_callback = self.plotting_cnfg.get('events_per_callback', 1)

        self.init_buffer()

    def init_buffer(self):
        self.n_accumulated  = 0
        self.pir_spec_sum   = np.zeros(self.roi_len)
        self.pir_spec_nevt  = 0
        self.pir_spec_decay = np.zeros(self.roi_len)

    def accumulate_data(self, data):
        '''Update the running-mean sum and the decay average from this callback's
        accum. No-op if this callback carried no Piranha data.'''
        accum = data.get(f'{self.key}_accum')
        if accum is None:
            return

        self.n_accumulated += data.get('n_events_in_batch', 1)

        # running-mean accumulation
        self.pir_spec_sum  += accum
        self.pir_spec_nevt += 1

        # decay average (live-only view, but its state advances here per callback)
        accum_per_shot = accum / self.events_per_callback
        self.pir_spec_decay = self.pir_gamma * self.pir_spec_decay + (1 - self.pir_gamma) * accum_per_shot

    def _mean_spec(self):
        '''Running-mean spectrum from the accumulators (guards divide-by-zero).'''
        if self.pir_spec_nevt == 0:
            return np.zeros(self.roi_len)
        return self.pir_spec_sum / self.pir_spec_nevt

    def cast_data(self, data, nevt=0):
        '''Publish the live psmon spectrum: running mean + single shot, and decay avg.
        Skips if this callback had no Piranha data.'''
        if data.get(f'{self.key}_accum') is None:
            return

        single_shot = data.get(self.key)
        xax = np.arange(*self.roi)

        pir_fig = MultiPlot(self.n_accumulated, f'{self.key} spectrum', ncols=2)

        # subplot 1: running mean + single shot overlaid
        xdata = [xax]; ydata = [self._mean_spec()]; formats = ['-']
        if single_shot is not None:
            xdata.append(xax); ydata.append(single_shot); formats.append('-')
        pir_fig.add(XYPlot(
            self.n_accumulated, f'{self.key} mean + single shot',
            xdata=xdata, ydata=ydata,
            xlabel='pixel', ylabel='adu / shot', formats=formats,
        ))

        # subplot 2: decay average
        pir_fig.add(XYPlot(
            self.n_accumulated, f'{self.key} decay average (pir_avg={self.pir_avg})',
            xax, self.pir_spec_decay,
            xlabel='pixel', ylabel='adu / shot',
        ))

        publish.send(f'{self.key} spectrum', pir_fig)

    def save_data(self):
        '''Matplotlib figure of the ACCUMULATED running-mean spectrum only.
        No decay average (live rolling view), no single-shot overlay.'''
        figs = []
        N = self.n_accumulated
        xax = np.arange(*self.roi)

        fig, ax = plt.subplots(figsize=(5.5, 3.5))
        ax.plot(xax, self._mean_spec())
        ax.set_xlabel('pixel'); ax.set_ylabel('adu / shot')
        ax.set_title(f'{self.key} mean spectrum (N={N})')
        fig.tight_layout()
        figs.append((f'{self.key} spectrum', fig))

        return figs

    def plot_data(self, data, nevt=0):
        self.accumulate_data(data)
        self.cast_data(data, nevt)

class Imager_plotter():
    '''
    Plotter for Imager data

    Inits
        key (str): detector output name
        det_cnfg (dict): detector configuration dictionary
    '''
    def __init__(self, key, det_cnfg):
        self.key = key
        self.return_image = det_cnfg['return_image']
        self.accumulation_cnfg = det_cnfg['accumulation_cnfg']
        self.plotting_cnfg = det_cnfg.get('plotting_cnfg', {})
        self.integrate = det_cnfg.get('integrate', None)
        if self.integrate is not None:
            self.ndim = np.sum([1 if i is not None else 0 for i in self.integrate])

        self.edges = {'sum_edges': np.arange(*self.accumulation_cnfg['sum_edges'])}
        self.bins = {k: 0.5*(self.edges[k][:-1] + self.edges[k][1:]) for k in self.edges.keys()}

        self.init_buffer()

    def init_buffer(self):
        self.start_time = time.time()
        self.n_accumulated = 0
        self.accum_dict = {}

        self.sum_strip = func_plot(
            f'{self.key} sum',
            maxlen=300, n_shots=100, n_var=1,
            func=lambda y: np.mean(y),
            xlabel='time since start(s)', ylabel='sum of imager',
        )

        self.accum_dict[f'{self.key}_sum_accum'] = np.zeros_like(self.bins['sum_edges'])

        # if self.return_image:
        #     img_size = (self.downbinOM @ np.zeros(2048)).shape[0]
        #     self.accum_dict[f'{self.key}_accum'] = np.zeros((img_size, img_size))

    def accumulate_data(self, data):
        '''Sum the worker sum-distribution histogram into the accumulator.'''
        self.n_accumulated += data.get('n_events_in_batch', 1)
        self.accum_dict[f'{self.key}_sum_accum'] += data[f'{self.key}_sum_accum']
        # self.accum_dict[f'{self.key}_accum'] += data[f'{self.key}_accum']

    def cast_data(self, data, nevt=0):
        '''Publish live psmon: accumulated sum distribution, live sum stripchart,
        and single-shot image.'''
        # accumulated sum distribution (cast + save)
        sum_fig = XYPlot(
            self.n_accumulated, f'{self.key} sum distribution',
            self.bins['sum_edges'],
            self.accum_dict[f'{self.key}_sum_accum'],
            xlabel='sum of imager', ylabel='counts',
        )
        publish.send(f'{self.key} sum distribution', sum_fig)

        # sum stripchart (cast-only; live moving window)
        t_since_start = time.time() - self.start_time
        strip_fig = MultiPlot(nevt, f'{self.key} sum stripchart', ncols=1)
        val = data.get(f'{self.key}_sum')
        if val is not None:
            self.sum_strip.append(t_since_start, [val])
        strip_fig.add(self.sum_strip.update_plot(nevt, send=False))
        publish.send(f'{self.key} sum stripchart', strip_fig)

        # single-shot image (cast-only)
        if self.return_image:
            ss_img_fig = Image(nevt, f'{self.key} single shot', data.get(self.key))
            publish.send(f'{self.key} single shot', ss_img_fig)

        if self.integrate and (self.ndim == 1):
            ydat = data.get(f'{self.key}_integrate')
            lineout_fig = XYPlot(nevt, f'{self.key} integrated over {self.integrate}',
                                 xdata=np.arange(ydat.shape[0]), ydata=ydat)
            publish.send(f'{self.key} integrated', lineout_fig)

    def save_data(self):
        '''Matplotlib figure of the ACCUMULATED sum distribution only.
        Excludes the single-shot image.'''
        figs = []
        N = self.n_accumulated

        fig, ax = plt.subplots(figsize=(5, 3.5))
        ax.plot(self.bins['sum_edges'], self.accum_dict[f'{self.key}_sum_accum'])
        ax.set_xlabel('sum of imager'); ax.set_ylabel('counts')
        ax.set_title(f'{self.key} sum distribution (N={N})')
        fig.tight_layout()
        figs.append((f'{self.key} sum distribution', fig))

        return figs

    def plot_data(self, data, nevt=0):
        self.accumulate_data(data)
        self.cast_data(data, nevt)

class wav8_DuckGoose_plotter():
    def __init__(self, key, det_cnfg):
        self.key = key
        self.accumulation_cnfg = det_cnfg['accumulation_cnfg']
        self.cfd_cnfg = det_cnfg.get('cfd_cnfg', {'delay':5, 'att':0.3})
        self.cfd_cents = self.accumulation_cnfg.get('cfd_bins', np.arange(0, 255.25, 0.25))
        self.channels = det_cnfg.get('channels')

        self.init_buffer()

    def init_buffer(self):
        self.accum_dict = {}
        self.n_accumulated = 0
        self.start_time = time.time()

        if self.cfd_cnfg is not None:
            self.accum_dict.update({f'{self.key}_cfd_accum_{chan}_duck': np.zeros_like(self.cfd_cents) for chan in self.channels})
            self.accum_dict.update({f'{self.key}_cfd_accum_{chan}_goose': np.zeros_like(self.cfd_cents) for chan in self.channels})


    def accumulate_data(self, data):
        self.n_accumulated += data.get('n_events_in_batch', 1)

        for chan in self.channels:
            if self.cfd_cnfg is not None:
                self.accum_dict[f'{self.key}_cfd_accum_{chan}_duck'] += data.get(f'{self.key}_cfd_accum_{chan}_duck', np.zeros_like(self.cfd_cents))
                self.accum_dict[f'{self.key}_cfd_accum_{chan}_goose'] += data.get(f'{self.key}_cfd_accum_{chan}_goose', np.zeros_like(self.cfd_cents))

    def cast_data(self, data, nevt=0):
        if self.cfd_cnfg is not None:
            superpose_fig = MultiPlot(nevt, f'{self.key} cfd histogram', ncols=2)
            for chan in self.channels:
                superpose_fig.add(XYPlot(
                    nevt, f'ch{chan}',
                    xdata=self.cfd_cents, ydata=[self.accum_dict[f'{self.key}_cfd_accum_{chan}_duck']/self.n_accumulated, self.accum_dict[f'{self.key}_cfd_accum_{chan}_goose']/self.n_accumulated]
                ))
        publish.send(f'{self.key} cfd histogram', superpose_fig)

    def save_data(self):


        figs = []

        N = self.n_accumulated

        ncols = 2
        nchan = len(self.channels)
        nrows = int(np.ceil(nchan / ncols))

        fig, axes = plt.subplots(nrows, ncols, figsize=(3.2*ncols, 2.8*nrows), squeeze=False)
        flat = axes.flatten()
        for ax, chan in zip(flat, self.channels):
            ax.plot(self.cfd_cents, self.accum_dict[f'{self.key}_cfd_accum_{chan}_duck'], label='Duck')
            ax.plot(self.cfd_cents, self.accum_dict[f'{self.key}_cfd_accum_{chan}_goose'], label='Goose')
            plt.xlabel('cfd zc')
            plt.ylabel('Counts')
            plt.title(f'ch{chan}')
        for ax in flat[nchan:]:
            ax.set_visible(False)
        fig.suptitle(f'{self.key} (N={N})')
        fig.tight_layout()
        figs.append((f'{self.key} wav8 duck-goose dist',fig))

        return figs

    def plot_data(self, data, nevt=0):
        self.accumulate_data(data)
        self.cast_data(data, nevt)


class OP_plotter():
    def __init__(self, key, dims, ax, cov, bin_lens, binedges, bintypes):
        self.ndim = len(dims)
        self.dims = dims
        self.key = key
        self.Ntot = 0
        self.ax = ax
        self.cov = cov
        self.bin_lens = bin_lens
        self.idxs_inp = [np.arange(i) for i in self.bin_lens]
        self.ncols = int(np.sqrt(np.prod(self.bin_lens)))

        self.ttl = 'c'+self.key[0]+self.key[2] if self.cov else self.key

        if self.bin_lens != (1, ):
            self.plot = self.Process_Multiplot
            self.lbl = lambda x, ed=binedges, typs = bintypes: ', '.join([str(typ) + ': (' + str(ed[i][ind]) + ', ' + str(ed[i][ind+1]) + ')' for i, (typ, ind) in enumerate(zip(typs, x))])
        else:
            self.plot = self.Process_Single
            self.lbl = self.ttl.format

        self.init_buffer()

    def init_buffer(self):
        self.start_time = time.time()

        if self.ndim == 0:
            self.strip = func_plot(f'{self.ttl}',
                                   maxlen = 300,
                                   n_shots = 100,
                                   n_var = 1,
                                   func = lambda y: np.mean(y),
                                   xlabel='time since start',
                                   ylabel=self.key)

        self.mat = np.zeros(tuple(self.bin_lens) + self.dims)
        self.Ntots = np.zeros(tuple(self.bin_lens))

    def Process_Multiplot(self, nevt, inp):
        fig = MultiPlot(nevt, self.ttl, ncols = self.ncols)
        for i in inp:
            fig.add(i)
        return fig

    def Process_Single(self, nevt, inp):
        return inp[0]

    def _get_uncorr(self, data):
        return data.get(self.key.split('t')[0]), data.get(self.key.split('t')[1])

    def _plot_scalar(self, data, nevt, save=False):
        return None

    def _plot_1D(self, data, nevt, save=False):
        if not(save):
            val = data.get(self.key).squeeze()/self.Ntot

            if self.cov:
                val -= np.prod(self._get_uncorr(data))/self.Ntot**2

            self.mat[self.idx] = val
            self.Ntots[self.idx] = self.Ntot

            fig = self.plot(nevt, [XYPlot(self.Ntots[iidx], self.lbl(iidx), self.ax, self.mat[iidx]) for iidx in it.product(*self.idxs_inp)])
            publish.send(self.ttl, fig)
        else:
            nrows = int(np.ceil(np.prod(self.bin_lens) / self.ncols))
            fig, axes = plt.subplots(nrows, self.ncols, figsize=(3.2*self.ncols, 2.8*nrows), squeeze=False)
            
            flat = axes.flatten()

            for ax, iidx in zip(flat, [i for i in it.product(*self.idxs_inp)]):
                ax.plot(self.ax, self.mat[iidx])
                ax.set_title(self.lbl(iidx) + f' (N={self.Ntots[iidx]})')
            
            for ax in flat[np.prod(self.bin_lens):]:
                ax.set_visible(False)
            
            fig.suptitle(self.ttl)
            fig.tight_layout()
            return fig


    def _plot_2D(self, data, nevt, save=False):
        if not(save):
            val = data.get(self.key)/self.Ntot

            if self.cov:
                uncorr = self._get_uncorr(data)
                val -= uncorr[0][:, None]/self.Ntot * uncorr[1][None, :]/self.Ntot

            self.mat[self.idx] = val
            self.Ntots[self.idx] = self.Ntot

            fig = self.plot(nevt, [Image(self.Ntots[iidx], self.lbl(iidx), self.mat[iidx]) for iidx in it.product(*self.idxs_inp)])
            publish.send(self.ttl, fig)

        else:
            nrows = int(np.ceil(np.prod(self.bin_lens) / self.ncols))
            fig, axes = plt.subplots(nrows, self.ncols, figsize=(3.2*self.ncols, 2.8*nrows), squeeze=False)
            
            flat = axes.flatten()

            for ax, iidx in zip(flat, [i for i in it.product(*self.idxs_inp)]):
                if self.cov :
                    clims = {'cmap': 'seismic', 'vmin': -np.max(np.abs(self.mat[iidx])), 'vmax': np.max(np.abs(self.mat[iidx]))}
                else:
                    clims = {'cmap': 'jet'}

                pcm = ax.pcolormesh(self.mat[iidx], **clims)
                fig.colorbar(pcm, ax=ax)
                ax.set_title(self.lbl(iidx) + f' (N={self.Ntots[iidx]})')
            
            for ax in flat[np.prod(self.bin_lens):]:
                ax.set_visible(False)

            fig.suptitle(self.ttl)
            fig.tight_layout()
            return fig

    def plot_data(self, data, nevt=0):
        if data.get(self.key) is None:
                return None
        self.Ntot = data.get('Ntot')
        self.idx = tuple(data.get('op_idx'))
        {0: self._plot_scalar, 1: self._plot_1D, 2: self._plot_2D}[self.ndim](data, nevt)

    def save_data(self):
        fig = {0: self._plot_scalar, 1: self._plot_1D, 2: self._plot_2D}[self.ndim]({}, 0, save=True)
        return [(self.ttl, fig)]




str2plotter = {

    'ATMAnalyzer_SMD': ATM_plotter,
    'ATM_Delay_Analyzer': ATM_Delay_plotter,
    
    'HSD_Analyzer':    HSD_plotter,
    'HSD_DREAM_Analyzer': HSD_DREAM_plotter,

    'HSD_fly_scan_Analyzer' : HSD_pv_fly_scan_plotter,
    'HSD_scan_Analyzer': HSD_scan_plotter,
    'HSD_xgmd_Analyzer':      HSD_xgmd_plotter,
    'HSD_DuckGoose_Analyzer': HSD_DuckGoose_plotter,
    'HSD_scan_DuckGoose_Analyzer': HSD_scan_DuckGoose_plotter,

    
    'BLD_Analyzer' : GMD_plotter,
    'GMD_DuckGoose_Analyzer' : GMD_DuckGoose_plotter,
    
    'Piranha_Analyzer': Piranha_plotter,
    'Imager_Analyzer': Imager_plotter,
    'wav8_DuckGoose_Analyzer': wav8_DuckGoose_plotter,

}

class CSVWriter:
    '''
    Mixin providing CSV logging of timing data on the server side.

    Subclasses must:
      - call self._csv_init(csv_file) in __init__
      - call self._csv_write(data_dict) when they want to log a row
      - ensure self.smd_collector_wait_time and self.collector_loop_time exist

    When the row count exceeds csv_max, all MPI ranks are aborted.
    '''
    def _csv_init(self, csv_file, csv_max=10_000):
        self._csv_file = csv_file
        self._csv      = None
        self._writer   = None
        self._csv_max  = csv_max
        self.events_written = 0

    def _csv_open(self):
        header = [
            'rank', 'worker_wait_time', 'worker_loop_time',
            'transit_time', 'ts', 'collector_wait_time', 'callback_loop_time'
        ]
        self._csv    = open(self._csv_file, 'w', encoding='UTF8', newline='')
        self._writer = csv.writer(self._csv)
        self._writer.writerow(header)

    def _csv_write(self, data_dict):
        if self._csv_file is None:
            return

        if self._csv is None:
            self._csv_open()

        self.events_written += 1

        if self.events_written < self._csv_max:
            self._writer.writerow([
                data_dict['rank'],
                data_dict['evt_building_timing'],
                data_dict['loop_timing'],
                (time.time() - data_dict.get('walltime'))*1_000,
                data_dict['walltime'],
                self.smd_collector_wait_time * 1_000,
                self.collector_loop_time * 1_000,
            ])
        else:
            print(f'Reached {self.events_written} events, stopping writes')
            self._csv.flush()
            self._csv.close()
            MPI.COMM_WORLD.Abort(0)

class TimingTracker:
    '''
    Mixin providing timing instrumentation for measured intervals.

    Tracks sum, sum of squares, and count for each named metric so mean and
    std can be computed cheaply at any time.

    Subclasses should:
      - call self._timing_init(keys) in __init__ to register the metric names
      - call self._timing_update(key, val_s) to record a sample (in seconds)
      - call self._timing_stats(key) to retrieve (mean_ms, std_ms, n)
      - call self.print_timing_summary() to dump a formatted summary
    '''
    def _timing_init(self, keys):
        self._timing = {
            k: {'sum': 0.0, 'sum_sq': 0.0, 'n': 0}
            for k in keys
        }

    def _timing_init_update(self, keys):
        self._timing.update({k: {'sum': 0.0, 'sum_sq': 0.0, 'n': 0} for k in keys})

    def _timing_add_key(self, key):
        if key not in self._timing:
            self._timing[key] = {'sum': 0.0, 'sum_sq': 0.0, 'n': 0}

    def _timing_update(self, key, val_s):
        val_ms = val_s * 1_000
        self._timing[key]['sum']    += val_ms
        self._timing[key]['sum_sq'] += val_ms ** 2
        self._timing[key]['n']      += 1

    def _timing_stats(self, key):
        t = self._timing[key]
        if t['n'] == 0:
            return 0.0, 0.0, 0
        mean = t['sum'] / t['n']
        std  = np.sqrt(max(t['sum_sq'] / t['n'] - mean**2, 0))
        return mean, std, t['n']

    def print_timing_summary(self, title='Timing Summary', primary_keys=None, secondary_keys=None):
        '''
        Pretty-print a summary of all tracked metrics.

        primary_keys (list[str], optional): metrics shown in the main section
        secondary_keys (list[str], optional): metrics shown in a 'detail' section
            below the primary block (e.g. per-plotter or per-analyzer breakdowns)
        '''
        lines = []
        lines.append('')
        lines.append('=' * 80)
        lines.append(f'  {title}')
        lines.append('=' * 80)
        lines.append(f'  {"metric":<35} {"mean (ms)":>10} {"std (ms)":>10} {"n":>8}')
        lines.append('  ' + '-' * 78)

        if primary_keys is None:
            primary_keys = list(self._timing.keys())

        for key in primary_keys:
            mean, std, n = self._timing_stats(key)
            lines.append(f'  {key:<35} {mean:>10.3f} {std:>10.3f} {n:>8}')

        if secondary_keys:
            lines.append('  ' + '-' * 78)
            lines.append('  per-plotter')
            lines.append('  ' + '-' * 78)
            for key in secondary_keys:
                mean, std, n = self._timing_stats(key)
                lines.append(f'  {key:<35} {mean:>10.3f} {std:>10.3f} {n:>8}')

        lines.append('=' * 80)
        print('\n'.join(lines), flush=True)


class EventHandler(CSVWriter, TimingTracker):
    def __init__(self, dets,
                 reset_pv_name = None,
                 elog_pv_name = None,          # <-- NEW
                 CSV_file=None,
                 verbose = False
                 ):

        vprint(1, f'EventHandler: initializing with {len(dets)} detectors')

        if reset_pv_name is not None:
            self._reset_pv = epics.PV(reset_pv_name)
            if self._reset_pv.wait_for_connection(timeout=2.0):
                vprint(2, f'EventHandler: registered PV reset {reset_pv_name}')
            else:
                vprint(1, f'EventHandler: reset PV {reset_pv_name} NOT connected; disabling RESET')
                self._reset_pv = None
        else:
            self._reset_pv = None

        if elog_pv_name is not None:
            self._elog_pv = epics.PV(elog_pv_name)
            if self._elog_pv.wait_for_connection(timeout=2.0):
                vprint(2, f'EventHandler: register PV save {elog_pv_name}')
            else:
                vprint(1, f'EventHandler: saving PV {reset_pv_name} NOT connected; disabling SAVING')
                self._elog_pv = None
        else:
            self._elog_pv = None

        self._csv_init(CSV_file)
        vprint(2, f'EventHandler: CSV logging to {CSV_file if CSV_file else "disabled"}')
        self.verbose = verbose

        self.plotters = []
        for key, value in dets.items():
            if 'accumulation_cnfg' not in value:
                vprint(3, f'  {key}: no accumulation_cnfg, skipping plotter')
                continue
            analyzer_name = value.get('analyzer')
            if analyzer_name not in str2plotter:
                vprint(2, f'  {key}: analyzer {analyzer_name} has no plotter')
                continue
            plotter_cls = str2plotter[analyzer_name]
            vprint(2, f'  {key}: instantiating {plotter_cls.__name__}')
            self.plotters.append(plotter_cls(key=key, det_cnfg=value))

        vprint(1, f'EventHandler: {len(self.plotters)} plotters ready')

        publish.init()

        # register timing metrics
        timing_keys = ['transit', 'callback_wait', 'callback_total']
        timing_keys += [p.key for p in self.plotters]
        self._timing_init(timing_keys)

        self._callback_wait_tic    = time.time()
        self._n_events_accumulated = 0
        self._last_snapshot_time = 0
        self.PRINT_INTERVAL_S = 10

        self.opstreamer = None

    def build_op(self, opstreamer, axes, bin_lens, binedges, bintypes):
        self.opstreamer = opstreamer
        #build an op plotter class for every outer product
        for qname in opstreamer.Qnames:
            dims_raw = tuple(opstreamer.Qsizes[qname])
            dims = tuple(i for i in dims_raw if i != 1)

            ax = None
            cov = False
            
            if 't' in qname:
                #see if we can calculate covariance
                split = qname.split('t')
                if (split[0] in opstreamer.Qnames) and (split[1] in opstreamer.Qnames):
                    cov = True

                #build axis for 1D covariance/op
                if len(dims) == 1:
                    idx = 1-dims_raw.index(1)
                    ax = axes.get(split[idx], np.arange(dims[0]))

            #build axis for regular 1d maps
            elif len(dims) == 1:
                ax = axes.get(qname, np.arange(dims[0]))
                
            self.plotters.append(OP_plotter(qname, dims, ax, cov, bin_lens, binedges, bintypes))

        self._timing_init_update(opstreamer.Qnames)

    def _check_reset(self):
        if self._reset_pv is None:
            return 
        val = self._reset_pv.get()
        if val is not None and val > 0:
            vprint(1, f'EventHandler: PV reset triggered (val={val}), clearing {len(self.plotters)} accumulators')
            for plotter in self.plotters:
                if hasattr(plotter, 'init_buffer'):
                    plotter.init_buffer()
            self._reset_pv.put(0)
            vprint(2, 'EventHandler: accumulators cleared')
            if self.opstreamer is not None:
                self.opstreamer.allocQ()

    def _check_elog_save(self):
        '''caget the elog PV. Non-empty string => save requested.
        Format: "<exp>: <description>" (description optional, 40-char PV limit).
        One-shot: clear the PV, then render the summary.'''
        if self._elog_pv is None:
            return
        val = self._elog_pv.get()
        if val is None:
            return
        raw = val.strip() if isinstance(val, str) else str(val).strip()
        if not raw:
            return

        self._elog_pv.put('')                    # one-shot: clear the request

        # split "<exp>: <description>" on the first ':'; description optional
        if ':' in raw:
            exp, description = raw.split(':', 1)
            exp = exp.strip()
            description = description.strip()
        else:
            exp = raw
            description = ''

        if not exp:
            vprint(1, 'EventHandler: elog save request had no experiment; ignoring')
            return

        vprint(1, f'EventHandler: elog save requested for exp={exp} desc={description!r}')
        try:
            self._build_and_write_report(exp, description)
        except Exception as e:
            vprint(1, f'EventHandler: elog save failed: {e}')

    def _build_and_write_report(self, exp, description=''):
        '''Collect every plotter's save_data() figures into a panel Tabs and write an
        HTML summary via prepareHtmlReport. Timestamp pseudo-run so it works whether
        or not a DAQ run is recording.'''

        import sys
        sdt_root = '/sdf/group/lcls/ds/tools/tmo/smalldata_tools'
        if sdt_root not in sys.path:
            sys.path.insert(0, sdt_root)
            
        import panel as pn
        from summaries.summary_utils import prepareHtmlReport
        pn.extension()

        tabs = pn.Tabs()

        # --- description tab (first) ---
        ts = time.strftime('%Y-%m-%d %H:%M:%S')
        desc_md = (
            f'# Shared-memory summary\n\n'
            f'**Experiment:** {exp}\n\n'
            f'**Saved:** {ts}\n\n'
            f'**Description:** {description if description else "_(none)_"}\n'
        )
        tabs.append(('Description', pn.pane.Markdown(desc_md, sizing_mode='stretch_width')))

        n_figs = 0
        for plotter in self.plotters:
            if not hasattr(plotter, 'save_data'):
                continue
            name = f'{type(plotter).__name__}[{getattr(plotter, "key", "?")}]'
            try:
                figs = plotter.save_data()
            except Exception:
                import traceback
                vprint(1, f'EventHandler: save_data failed in {name}:\n{traceback.format_exc()}')
                continue    # skip this plotter, keep the rest of the report
            for label, fig in figs:
                tabs.append((label, pn.pane.Matplotlib(fig, dpi=100, tight=True)))
                plt.close(fig)
                n_figs += 1
                
        if n_figs == 0:
            vprint(1, 'EventHandler: no figures to save; skipping report')
            return

        pseudo_run = int(time.strftime('%Y%m%d%H%M'))
        page_title = f'ShmemSummary/ShmemSummary_{pseudo_run}'
        prepareHtmlReport(tabs, exp, pseudo_run, page_title)
        vprint(1, f'EventHandler: wrote elog summary for exp={exp} '
                  f'({n_figs} figures) -> stats/summary/{page_title}')

    def callback(self, data_dict, nevt=0):

        self._check_reset()
        self._check_elog_save() 

        self._n_events_accumulated += data_dict.get('n_events_in_batch', 1)

        if self._last_snapshot_time==0:
            self._last_snapshot_time = time.time()

        # worker smd.event -> server callback transit
        if data_dict.get('walltime') is not None:
            transit_time = time.time() - data_dict['walltime']
            vprint(3, f'  CB {data_dict["callback_N"]}: transit {transit_time*1000:.3f} ms, batch_size={data_dict.get("n_events_in_batch", 1)}')
            self._timing_update('transit', transit_time)

        # time since last callback returned
        self.smd_collector_wait_time = time.time() - self._callback_wait_tic
        self._timing_update('callback_wait', self.smd_collector_wait_time)

        # Rate snapshot
        if time.time() - self._last_snapshot_time > self.PRINT_INTERVAL_S:
            elapsed = time.time() - self._last_snapshot_time
            rate    = self._n_events_accumulated / elapsed if elapsed > 0 else 0
            vprint(1, 
                f'\n  effective accumulation rate : {rate:.1f} Hz '
                f'({self._n_events_accumulated} events in {elapsed:.1f} s)',
            )
            self.print_timing_summary(
                title='EventHandler Timing Summary',
                primary_keys=['transit', 'callback_wait', 'callback_total'],
                secondary_keys=[p.key for p in self.plotters],
            )
            self._n_events_accumulated = 0
            self._last_snapshot_time = time.time()


        cb_tic = time.time()
        vprint(2, f'EventHandler.callback CB {data_dict["callback_N"]}: processing {len(self.plotters)} plotters')
        
        for plotter in self.plotters:
            p_tic = time.time()
            plotter.plot_data(data_dict, nevt)
            p_time = time.time() - p_tic
            vprint(3, f'  {plotter.key}: plot_data in {p_time*1000:.3f} ms')
            self._timing_update(plotter.key, p_time)
            
        self.collector_loop_time = time.time() - cb_tic
        self._timing_update('callback_total', self.collector_loop_time)

        vprint(3, f'EventHandler.callback CB {data_dict["callback_N"]}: total callback time {self.collector_loop_time*1000:.3f} ms')

        self._csv_write(data_dict)

        self._callback_wait_tic = time.time() 
