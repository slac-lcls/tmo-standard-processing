import numpy as np
import time
import csv
import epics
from collections import deque
from psmon.plots import XYPlot, MultiPlot, Image
from psmon import publish
from mpi4py import MPI
import itertools as it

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
        # n_accumulated: events collected into the accumulation since last reset.
        # Lives here so a PV reset (which calls init_buffer) zeroes it alongside
        # the accumulators.
        self.n_accumulated = 0
        self.accum_dict = {
            f'{self.key}_accum': np.zeros_like(self.bins),
        }

    def plot_data(self, data, nevt=0):

        # count events into the accumulation (once per callback, in the base plot_data)
        self.n_accumulated += data.get('n_events_in_batch', 1)

        self.accum_dict[f'{self.key}_accum'] += data[f'{self.key}_accum']

        gmd_fig = XYPlot(
            self.n_accumulated, f'{self.key} distribution',
            self.bins,
            self.accum_dict[f'{self.key}_accum'],
            xlabel='pulse energy / mJ', ylabel='counts',
        )
        publish.send(f'{self.key} distribution', gmd_fig)


class GMD_DuckGoose_plotter(GMD_plotter):
    '''
    Extends GMD_plotter with duck/goose mean xGMD stripchart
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

    def plot_data(self, data, nevt=0):
        # super() increments self.n_accumulated; do NOT re-increment here
        super().plot_data(data, nevt)
        for bird in self.birds:
            self.accum_dict[f'{self.key}_{bird}_sum']  += data[f'{self.key}_{bird}_sum']
            self.accum_dict[f'{self.key}_{bird}_nevt'] += data[f'{self.key}_{bird}_nevt']

        # mean xGMD per bird
        mean_fig = MultiPlot(self.n_accumulated, f'{self.key} mean duck/goose', ncols=2)
        for bird in self.birds:
            nevt_bird = self.accum_dict[f'{self.key}_{bird}_nevt']
            mean_val  = self.accum_dict[f'{self.key}_{bird}_sum'] / nevt_bird if nevt_bird > 0 else 0
            mean_fig.add(XYPlot(
                self.n_accumulated, f'{self.key} {bird}',
                np.array([0]), np.array([mean_val]),
                xlabel=bird, ylabel='mean pulse energy / mJ',
                formats='o',
            ))
        publish.send(f'{self.key} mean duck/goose', mean_fig)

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

    def plot_data(self, data, nevt=0):

        # count events into the accumulation
        self.n_accumulated += data.get('n_events_in_batch', 1)

        is_bg        = data.get(f'{self.key}_is_bg')
        has_imtt     = data.get(f'{self.key}_r_contra') is not None
        imtt_nonzero = data.get(f'{self.key}_imtt') is not None and data[f'{self.key}_imtt'].sum() != 0
        xgmd_ok      = data.get('xgmd', 0) >= self.plotting_cnfg.get('xgmd_lim', 0)

        checks = {
            'background shot':    not is_bg,
            'not piranha trace':     has_imtt,
            'piranha trace all zeros': imtt_nonzero,
            'too small xgmd':      xgmd_ok,
        }

        failed = [name for name, ok in checks.items() if not ok]

        if failed:
            vprint(2,f"timetool plot skipped: {', '.join(failed)}")
        
        else:

            # single-shot timetool plots: keep the passed-in nevt (per-shot index)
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

        # accumulate histograms from workers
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

        # accumulated edge distributions: use n_accumulated
        atm_edge_plots = MultiPlot(self.n_accumulated, f'{self.key} atm edge distributions', ncols=2)

        # epos duck/goose overlaid
        atm_edge_plots.add(XYPlot(
            self.n_accumulated, "edge position",
            xdata=[self.bins['epos'], self.bins['epos']],
            ydata=[self.accum_dict['epos_duck'], self.accum_dict['epos_goose']],
            xlabel="pixel", ylabel="counts", formats=["-", "-"],
        ))

        # eheight duck/goose overlaid
        atm_edge_plots.add(XYPlot(
            self.n_accumulated, "edge height",
            xdata=[self.bins['eheight'], self.bins['eheight']],
            ydata=[self.accum_dict['eheight_duck'], self.accum_dict['eheight_goose']],
            xlabel="height / adu", ylabel="counts", formats=["-", "-"],
        ))

        # esnr duck/goose overlaid
        atm_edge_plots.add(XYPlot(
            self.n_accumulated, "esnr duck/goose",
            xdata=[self.bins['esnr'], self.bins['esnr']],
            ydata=[self.accum_dict['esnr_duck'], self.accum_dict['esnr_goose']],
            xlabel="snr", ylabel="counts", formats=["-", "-"],
        ))

        # confidence duck/(duck+goose) for esnr
        esnr_total = self.accum_dict['esnr_duck'] + self.accum_dict['esnr_goose']
        confidence = np.where(esnr_total > 0, self.accum_dict['esnr_duck'] / esnr_total, 0)
        atm_edge_plots.add(XYPlot(
            self.n_accumulated, "esnr confidence",
            self.bins['esnr'], confidence,
            xlabel="snr", ylabel="duck/(duck+goose)",
        ))

        # xgmd-binned eheight and esnr duck/goose overlaid
        if self.xgmd_binning:
            eheight_mean = {}
            esnr_mean    = {}
            for bird in ['duck', 'goose']:
                eheight_nevt = self.accum_dict[f'eheight_{bird}_xgmd_nevt']
                esnr_nevt    = self.accum_dict[f'esnr_{bird}_xgmd_nevt']
                eheight_mean[bird] = np.where(eheight_nevt > 0, self.accum_dict[f'eheight_{bird}_xgmd_sum'] / eheight_nevt, 0)
                esnr_mean[bird]    = np.where(esnr_nevt    > 0, self.accum_dict[f'esnr_{bird}_xgmd_sum']    / esnr_nevt,    0)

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
                  
                # Defining the strip charts : 

                self.hits_strip[chan] = func_plot(
                    f"{self.key} hits per shot ch{chan}",
                    maxlen=300,
                    n_shots=100,
                    n_var=1,
                    func=lambda y: np.mean(y),
                    xlabel="time since start (s)",
                    ylabel=f"mean hits per shot ch{chan}",
                )

            if self.return_waveform:

                    wf_key = f'{self.key}_{chan}_accum'
                    self.accum_dict[wf_key] = np.zeros_like(self.roi_inds,dtype='float64')

    def plot_data(self, data, nevt=0):

        # count events into the accumulation (once per callback, in the base plot_data)
        self.n_accumulated += data.get('n_events_in_batch', 1)

        # single shot waveform + hit found superpose  (single-shot -> keep nevt)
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


        # accumulate histograms and waveforms from workers
        for chan in self.channels:

            if self.hf_cnfg is not None:
                self.accum_dict[f'{self.key}_max_{chan}_accum']          += data[f'{self.key}_max_{chan}_accum']
                self.accum_dict[f'{self.key}_times_{chan}_accum']        += data[f'{self.key}_times_{chan}_accum']
                self.accum_dict[f'{self.key}_peak_heights_{chan}_accum'] += data[f'{self.key}_peak_heights_{chan}_accum']


            if self.return_waveform:
                self.accum_dict[f'{self.key}_{chan}_accum'] += data[f'{self.key}_{chan}_accum']

        # accumulated waveform plot  (accumulated -> n_accumulated)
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

        # ToF spectra  (accumulated -> n_accumulated)
        if self.hf_cnfg is not None:
            tof_fig = MultiPlot(self.n_accumulated, f'{self.key} ToF spectra', ncols=4)
            for chan in self.channels:
                tof_fig.add(XYPlot(
                    self.n_accumulated, f'{self.key} ch{chan}',
                    self.bins['times'],
                    self.accum_dict[f'{self.key}_times_{chan}_accum'],
                    xlabel='time (s)', ylabel='counts',
                ))
            publish.send(f'{self.key} tof', tof_fig)

            ph_fig = MultiPlot(self.n_accumulated, f'{self.key} peak heights', ncols=4)
            for chan in self.channels:
                ph_fig.add(XYPlot(
                    self.n_accumulated, f'{self.key} ch{chan}',
                    self.bins['peak_heights'],
                    self.accum_dict[f'{self.key}_peak_heights_{chan}_accum'],
                    xlabel='height / adu', ylabel='counts',
                ))
            publish.send(f'{self.key} peak heights', ph_fig)

            # waveform max
            max_fig = MultiPlot(self.n_accumulated, f'{self.key} waveform max', ncols=4)
            for chan in self.channels:
                max_fig.add(XYPlot(
                    self.n_accumulated, f'{self.key} ch{chan}',
                    self.bins['max'],
                    self.accum_dict[f'{self.key}_max_{chan}_accum'],
                    xlabel='max / adu', ylabel='counts',
                ))
            publish.send(f'{self.key} max', max_fig)

            # hits-per-shot strip charts  (accumulated -> n_accumulated)
            t_since_start = time.time() - self.start_time
            strip_fig = MultiPlot(self.n_accumulated, f'{self.key} hits per shot stripchart', ncols=4)
            for chan in self.channels:
                times = data.get(f'var_{self.key}_times_{chan}')
                if times is not None:
                    self.hits_strip[chan].append(t_since_start, [len(times)])
                strip_fig.add(self.hits_strip[chan].update_plot(self.n_accumulated, send=False))
            publish.send(f'{self.key} hits per shot stripchart', strip_fig)

class HSD_xgmd_plotter(HSD_plotter):
    '''
    Extends HSD_plotter with xGMD-binned hits per shot plot
    '''
    def __init__(self, key, det_cnfg):

        self.xgmd_edges = np.arange(*det_cnfg['accumulation_cnfg']['xgmd_edges'])
        self.xgmd_bins  = 0.5*(self.xgmd_edges[:-1] + self.xgmd_edges[1:])

        super().__init__(key, det_cnfg)

    def init_buffer(self):
        super().init_buffer()

        for chan in self.channels:
            self.accum_dict[f'{self.key}_hits_xgmd_{chan}_sum']  = np.zeros_like(self.xgmd_bins)
            self.accum_dict[f'{self.key}_hits_xgmd_{chan}_nevt'] = np.zeros_like(self.xgmd_bins)

    def plot_data(self, data, nevt=0):
        # super() increments self.n_accumulated; do NOT re-increment here
        super().plot_data(data, nevt)

        # accumulate xgmd-binned hits from workers
        for chan in self.channels:
            self.accum_dict[f'{self.key}_hits_xgmd_{chan}_sum']  += data[f'{self.key}_hits_xgmd_{chan}_sum']
            self.accum_dict[f'{self.key}_hits_xgmd_{chan}_nevt'] += data[f'{self.key}_hits_xgmd_{chan}_nevt']

        # mean hits per shot vs xgmd per channel  (accumulated -> n_accumulated)
        hits_xgmd_fig = MultiPlot(self.n_accumulated, f'{self.key} hits per shot vs xgmd', ncols=4)
        for chan in self.channels:
            nevt_arr = self.accum_dict[f'{self.key}_hits_xgmd_{chan}_nevt']
            mean_hits = np.where(
                nevt_arr > 0,
                self.accum_dict[f'{self.key}_hits_xgmd_{chan}_sum'] / nevt_arr,
                0
            )
            hits_xgmd_fig.add(XYPlot(
                self.n_accumulated, f'{self.key} ch{chan}',
                self.xgmd_bins, mean_hits,
                xlabel='xgmd / mJ', ylabel='mean hits per shot',
                formats='o',
            ))
        publish.send(f'{self.key} hits per shot vs xgmd', hits_xgmd_fig)

class HSD_DuckGoose_plotter(HSD_xgmd_plotter):
    '''
    Extends HSD_plotter with duck/goose overlaid ToF and waveform plots
    '''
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

    def plot_data(self, data, nevt=0):
        # call parent to do all the flat accumulation and plots
        # (this also increments self.n_accumulated; do NOT re-increment here)
        super().plot_data(data, nevt)

        xgmd_key = 'xgmd'

        # accumulate duck/goose histograms and waveforms from workers
        for bird in self.birds:

            for chan in self.channels:
                self.accum_dict[f'{self.key}_times_{chan}_{bird}_accum'] += data[f'{self.key}_times_{chan}_{bird}_accum']
                if self.return_waveform:
                    self.accum_dict[f'{self.key}_{chan}_{bird}_accum'] += data[f'{self.key}_{chan}_{bird}_accum']

            # accumulate xgmd normalization
            if xgmd_key is not None:
                self.xgmd_accum[bird] += data.get(f'{xgmd_key}_{bird}_sum', 0.0)

        # normalized duck/goose ToF overlaid per channel  (accumulated -> n_accumulated)
        tof_dg_fig = MultiPlot(self.n_accumulated, f'{self.key} ToF duck/goose', ncols=4)
        for chan in self.channels:
            tof_dg_fig.add(XYPlot(
                self.n_accumulated, f'{self.key} ch{chan}',
                xdata=[self.bins['times']]*3,
                ydata=[
                    self.accum_dict[f'{self.key}_times_{chan}_duck_accum']/self.xgmd_accum['duck'],
                    self.accum_dict[f'{self.key}_times_{chan}_goose_accum']/self.xgmd_accum['goose'],
                    self.accum_dict[f'{self.key}_times_{chan}_duck_accum']/self.xgmd_accum['duck']-self.accum_dict[f'{self.key}_times_{chan}_goose_accum']/self.xgmd_accum['goose']
                ],
                xlabel='time (s)', ylabel='counts',
                formats=['-', '-','-'],
            ))
        publish.send(f'{self.key} tof duck/goose', tof_dg_fig)

        # duck/goose accumulated waveform overlaid per channel  (accumulated -> n_accumulated)
        if self.return_waveform:
            wf_dg_fig = MultiPlot(self.n_accumulated, f'{self.key} waveform duck/goose', ncols=4)
            for chan in self.channels:
                wf_dg_fig.add(XYPlot(
                    self.n_accumulated, f'{self.key} ch{chan}',
                    xdata=[self.roi_inds]*3,
                    ydata=[
                        self.accum_dict[f'{self.key}_{chan}_duck_accum']/self.xgmd_accum['duck'],
                        self.accum_dict[f'{self.key}_{chan}_goose_accum']/self.xgmd_accum['goose'],
                        self.accum_dict[f'{self.key}_{chan}_duck_accum']/self.xgmd_accum['duck'] - self.accum_dict[f'{self.key}_{chan}_goose_accum']/self.xgmd_accum['goose']
                    ],
                    xlabel='HSD index', ylabel='adu',
                    formats=['-', '-','-'],
                ))
            publish.send(f'{self.key} waveform duck/goose', wf_dg_fig)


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

        self.pir_avg        = self.plotting_cnfg.get('avg_N', 0)
        self.pir_gamma = 1 - np.exp(-np.log(2) * self.pir_avg) if self.pir_avg > 0 else 0.0
        self.events_per_callback = self.plotting_cnfg.get('events_per_callback', 1)

        self.init_buffer()

    def init_buffer(self):
        self.n_accumulated  = 0
        self.pir_spec_sum   = np.zeros(self.roi_len)
        self.pir_spec_nevt  = 0
        self.pir_spec_decay = np.zeros(self.roi_len)

    def plot_data(self, data, nevt=0):

        accum       = data.get(f'{self.key}_accum')
        single_shot = data.get(self.key)

        if accum is None:
            return

        # count events into the accumulation (only once we know this callback has data)
        self.n_accumulated += data.get('n_events_in_batch', 1)

        # running mean accumulation
        self.pir_spec_sum  += accum
        self.pir_spec_nevt += 1
        mean_spec = self.pir_spec_sum / self.pir_spec_nevt

        # decay average — normalize accum to per-shot scale first
        accum_per_shot      = accum / self.events_per_callback
        self.pir_spec_decay = self.pir_gamma * self.pir_spec_decay + (1 - self.pir_gamma) * accum_per_shot

        xax = np.arange(*self.roi)

        pir_fig = MultiPlot(self.n_accumulated, f'{self.key} spectrum', ncols=2)

        # subplot 1: single shot + running mean overlaid
        xdata = [xax]
        ydata = [mean_spec]
        formats = ['-']
        if single_shot is not None:
            xdata.append(xax)
            ydata.append(single_shot)
            formats.append('-')
        pir_fig.add(XYPlot(
            self.n_accumulated, f'{self.key} mean + single shot',
            xdata=xdata, ydata=ydata,
            xlabel='pixel', ylabel='adu / shot',
            formats=formats,
        ))

        # subplot 2: decay average
        pir_fig.add(XYPlot(
            self.n_accumulated, f'{self.key} decay average (pir_avg={self.pir_avg})',
            xax, self.pir_spec_decay,
            xlabel='pixel', ylabel='adu / shot',
        ))

        publish.send(f'{self.key} spectrum', pir_fig)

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
        self.downbinOM = downbinOM(2048, det_cnfg.get('downbin',1))
        self.accumulation_cnfg = det_cnfg['accumulation_cnfg']
        self.plotting_cnfg = det_cnfg.get('plotting_cnfg', {})

        self.edges = {'sum_edges': np.arange(*self.accumulation_cnfg['sum_edges'])}
        self.bins = {k: 0.5*(self.edges[k][:-1] + self.edges[k][1:]) for k in self.edges.keys()}

        self.init_buffer()

    def init_buffer(self):
        self.start_time = time.time()

        self.accum_dict = {}

        self.sum_strip = func_plot(
            f'{self.key} sum',
            maxlen = 300,
            n_shots = 100,
            n_var=1,
            func = lambda y: np.mean(y),
            xlabel='time since start(s)',
            ylabel='sum of imager'
        )

        self.accum_dict[f'{self.key}_sum_accum'] = np.zeros_like(self.bins['sum_edges'])

        # if self.return_image:
        #     img_size = (self.downbinOM @ np.zeros(2048)).shape[0]
        #     self.accum_dict[f'{self.key}_accum'] = np.zeros((img_size, img_size))

    def plot_data(self, data, nevt=0):
        self.accum_dict[f'{self.key}_sum_accum'] += data[f'{self.key}_sum_accum']
        # self.accum_dict[f'{self.key}_accum'] += data[f'{self.key}_accum']

        sum_fig = XYPlot(
            nevt, f'{self.key} sum distribution',
            self.bins['sum_edges'],
            self.accum_dict[f'{self.key}_sum_accum'],
            xlabel='sum of imager', ylabel='counts'
        )
        publish.send(f'{self.key} sum distribution', sum_fig)

        t_since_start = time.time() - self.start_time
        strip_fig = MultiPlot(nevt, f'{self.key} sum stripchart', ncols=1)
        val = data.get(f'{self.key}_sum')
        if val is not None:
            self.sum_strip.append(t_since_start, [val])
        strip_fig.add(self.sum_strip.update_plot(nevt, send=False))
        publish.send(f'{self.key} sum stripchart', strip_fig)

        if self.return_image:
            # accum_img_fig = Image(
            #     nevt, f'{self.key} accum image',
            #     self.accum_dict[f'{self.key}_accum']
            # )
            # publish.send(f'{self.key} accum image', accum_img_fig)

            ss_img_fig = Image(
                nevt, f'{self.key} single shot',
                data.get(self.key)
            )

            publish.send(f'{self.key} single shot', ss_img_fig)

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
            self.lbl = self.key.format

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

    def _plot_scalar(self, data, nevt):
        return None

    def _plot_1D(self, data, nevt):
        val = data.get(self.key).squeeze()/self.Ntot

        if self.cov:
            val -= np.prod(self._get_uncorr(data))/self.Ntot**2

        self.mat[self.idx] = val
        self.Ntots[self.idx] = self.Ntot

        fig = self.plot(nevt, [XYPlot(self.Ntots[iidx], self.lbl(iidx), self.ax, self.mat[iidx]) for iidx in it.product(*self.idxs_inp)])
        publish.send(self.ttl, fig)

    def _plot_2D(self, data, nevt):
        val = data.get(self.key)/self.Ntot

        if self.cov:
            uncorr = self._get_uncorr(data)
            val -= uncorr[0][:, None]/self.Ntot * uncorr[1][None, :]/self.Ntot

        self.mat[self.idx] = val
        self.Ntots[self.idx] = self.Ntot

        fig = self.plot(nevt, [Image(self.Ntots[iidx], self.lbl(iidx), self.mat[iidx]) for iidx in it.product(*self.idxs_inp)])
        publish.send(self.ttl, fig)

    def plot_data(self, data, nevt=0):
        if data.get(self.key) is None:
            return None
        self.Ntot = data.get('Ntot')
        self.idx = tuple(data.get('op_idx'))
        {0: self._plot_scalar, 1: self._plot_1D, 2: self._plot_2D}[self.ndim](data, nevt)



str2plotter = {

    'ATMAnalyzer_SMD': ATM_plotter,
    
    'HSD_Analyzer':    HSD_plotter,
    'HSD_xgmd_Analyzer':      HSD_xgmd_plotter,
    'HSD_DuckGoose_Analyzer': HSD_DuckGoose_plotter,
    
    'GMD_Analyzer' : GMD_plotter,
    'GMD_DuckGoose_Analyzer' : GMD_DuckGoose_plotter,
    
    'Piranha_Analyzer': Piranha_plotter,
    'Imager_Analyzer': Imager_plotter,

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
                 CSV_file=None,
                 verbose = False
                 ):

        vprint(1, f'EventHandler: initializing with {len(dets)} detectors')

        if reset_pv_name is not None:
            self._reset_pv = epics.PV(reset_pv_name)
            vprint(2, f'EventHandler: registered PV reset {reset_pv_name}')
        else:
            self._reset_pv = None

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
        self.PRINT_INTERVAL_S = 1

    def build_op(self, opstreamer, axes, bin_lens, binedges, bintypes):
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

    def callback(self, data_dict, nevt=0):

        self._check_reset()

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