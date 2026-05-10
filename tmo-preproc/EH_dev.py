import numpy as np

import time

import numpy as np
import time
from collections import deque
from psmon.plots import XYPlot, MultiPlot
from psmon import publish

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
        """
        nshots is the number of shots in the moving window
        func is a function of two arrays of variables (to calculate from) which returns a single number (to plot)
        """
        self.name = name
        self.xlabel = xlabel
        self.ylabel = ylabel
        self.formats = formats

        self.x = deque(maxlen=maxlen)
        self.n_var = n_var
        self.ys = [deque(maxlen=n_shots) for dummy in range(n_var)]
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

class ATM_plotter():

    def __init__(self, key, accumulation_cnfg, plotting_cnfg):
        
        self.key = key
        self.accumulation_cnfg = accumulation_cnfg
        self.plotting_cnfg = plotting_cnfg

        self.edges = {
            'epos':    np.arange(*accumulation_cnfg['epos_edges']),
            'eheight': np.arange(*accumulation_cnfg['eheight_edges']),
            'esnr':    np.arange(*accumulation_cnfg['esnr_edges']),
        }
        self.bins = {k: 0.5*(v[:-1] + v[1:]) for k, v in self.edges.items()}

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
        self.accum_dict = {
            'epos':        np.zeros_like(self.bins['epos']),
            'eheight':     np.zeros_like(self.bins['eheight']),
            'esnr_duck':   np.zeros_like(self.bins['esnr']),
            'esnr_goose':  np.zeros_like(self.bins['esnr']),
        }

    def plot_data(self, data, nevt=0):

        # single shot timetool plots
        is_bg       = data.get(f'{self.key}_is_bg')
        has_imtt    = data.get(f'{self.key}_r_contra') is not None
        imtt_nonzero = data.get(f'{self.key}_imtt') is not None and data[f'{self.key}_imtt'].sum() != 0
        xgmd_ok     = data.get('xgmd', 0) >= self.plotting_cnfg.get('xgmd_lim', 0)

        if not (not is_bg and has_imtt and imtt_nonzero and xgmd_ok):
            print(f"timetool plot skipped: not_is_bg={not is_bg}, has_imtt={has_imtt}, imtt_nonzero={imtt_nonzero}, xgmd_ok={xgmd_ok}")
    

        if (not is_bg and has_imtt and imtt_nonzero and xgmd_ok):


            self.tt_edges_plot.append(time.time() - self.start_time, [data[f'{self.key}_epos']])
            self.tt_edges_plot.update_plot(nevt, True)

            multiplot_tt = MultiPlot(nevt, "timetool plots", ncols=2)
            multiplot_tt.add(XYPlot(nevt, "tt raw", self.tt_xax, data[f'{self.key}_imtt']))
            multiplot_tt.add(XYPlot(nevt, "tt bg",  self.tt_xax, data[f'{self.key}_bkg']))

            multiplot_tt2 = MultiPlot(nevt, "timetool ratio plots", ncols=2)
            multiplot_tt2.add(XYPlot(
                nevt, "tt/tt(bg)",
                [np.arange(len(data[f'{self.key}_r_contra'])), 2*[data[f'{self.key}_epos']]],
                [data[f'{self.key}_r_contra'], [np.min(data[f'{self.key}_r_contra']), np.max(data[f'{self.key}_r_contra'])]],
                xlabel="pixel", ylabel="tt/tt(bg) value", formats=["-", "o-"],
            ))
            multiplot_tt2.add(XYPlot(
                nevt, "tt/tt(bg) gaussian filter",
                [np.arange(len(data[f'{self.key}_r_contra_filt'])), 2*[data[f'{self.key}_epos']]],
                [data[f'{self.key}_r_contra_filt'], [np.min(data[f'{self.key}_r_contra']), np.max(data[f'{self.key}_r_contra'])]],
            ))

            publish.send("timetool",  multiplot_tt)
            publish.send("timetool2", multiplot_tt2)


        # accumulate histograms from workers
        self.accum_dict['epos']       += data[f'{self.key}_epos_duck_accum']
        self.accum_dict['eheight']    += data[f'{self.key}_eheight_duck_accum']
        self.accum_dict['esnr_duck']  += data[f'{self.key}_esnr_duck_accum']
        self.accum_dict['esnr_goose'] += data[f'{self.key}_esnr_goose_accum']  # fixed

        # multishot accumulated plots
        atm_edge_plots = MultiPlot(nevt, "atm edge distributions", ncols=3)

        atm_edge_plots.add(XYPlot(
            nevt, "edge position",
            self.bins['epos'], self.accum_dict['epos'],
            xlabel="pixel", ylabel="counts",
        ))
        atm_edge_plots.add(XYPlot(
            nevt, "edge height",
            self.bins['eheight'], self.accum_dict['eheight'],
            xlabel="height / adu", ylabel="counts",
        ))

        # esnr duck/goose overlay + confidence ratio
        esnr_total = self.accum_dict['esnr_duck'] + self.accum_dict['esnr_goose']
        confidence = np.where(esnr_total > 0, self.accum_dict['esnr_duck'] / esnr_total, 0)

        atm_edge_plots.add(XYPlot(
            nevt, "esnr duck/goose",
            [self.bins['esnr'], self.bins['esnr']],
            [self.accum_dict['esnr_duck'], self.accum_dict['esnr_goose']],
            xlabel="snr", ylabel="counts", formats=["-", "-"],
        ))

        publish.send("atm edge distributions", atm_edge_plots)

        confidence_plot = XYPlot(
            nevt, "esnr confidence",
            self.bins['esnr'], confidence,
            xlabel="snr", ylabel="duck/(duck+goose)",
        )
        publish.send("atm esnr confidence", confidence_plot)

class HSD_plotter():

    def __init__(self, key, accumulation_cnfg, plotting_cnfg):

        self.key = key
        self.accumulation_cnfg = accumulation_cnfg
        self.plotting_cnfg = plotting_cnfg

        self.scale = 10*10**-6/59_400 #hit-finding times are returned as micro-seconds

        self.edges = {
            'max':          np.arange(*accumulation_cnfg['hsd_max_edges']),
            'times':        np.arange(*accumulation_cnfg['times_edges']),
            'peak_heights': np.arange(*accumulation_cnfg['peak_heights_edges']),
        }
        self.bins = {k: 0.5*(v[:-1] + v[1:]) for k, v in self.edges.items()}

        self.channels = plotting_cnfg.get('channels', [])
        self.init_buffer()

    def init_buffer(self):
        self.accum_dict = {}
        for chan in self.channels:
            self.accum_dict[f'{self.key}_max_{chan}_accum']          = np.zeros_like(self.bins['max'])
            self.accum_dict[f'{self.key}_times_{chan}_accum']        = np.zeros_like(self.bins['times'])
            self.accum_dict[f'{self.key}_peak_heights_{chan}_accum'] = np.zeros_like(self.bins['peak_heights'])

    def plot_data(self, data, nevt=0):
        # single shot waveform + hit found superpose
        superpose_fig = MultiPlot(nevt, f'{self.key} waveform + hit found', ncols=len(self.channels))
        for chan in self.channels:
            wf_key      = f'{self.key}_{chan}'
            times_key   = f'var_{self.key}_times_{chan}'
            heights_key = f'var_{self.key}_peak_heights_{chan}'

            if data.get(wf_key) is not None:
                superpose_fig.add(XYPlot(
                    nevt, f'{self.key} ch{chan}',
                    xdata=[self.scale*np.arange(len(data[wf_key])), data.get(times_key, np.array([]))],
                    ydata=[data[wf_key],                 data.get(heights_key, np.array([]))],
                    formats=['-', '.'],
                ))
        publish.send(f'{self.key} waveform hit found', superpose_fig)

        # accumulate histograms from workers
        for chan in self.channels:
            self.accum_dict[f'{self.key}_max_{chan}_accum']          += data[f'{self.key}_max_{chan}_accum']
            self.accum_dict[f'{self.key}_times_{chan}_accum']        += data[f'{self.key}_times_{chan}_accum']
            self.accum_dict[f'{self.key}_peak_heights_{chan}_accum'] += data[f'{self.key}_peak_heights_{chan}_accum']

        # ToF spectra per channel
        tof_fig = MultiPlot(nevt, f'{self.key} ToF spectra', ncols=len(self.channels))
        for chan in self.channels:
            tof_fig.add(XYPlot(
                nevt, f'{self.key} ch{chan}',
                self.bins['times'],
                self.accum_dict[f'{self.key}_times_{chan}_accum'],
                xlabel='time (s)', ylabel='counts',
            ))
        publish.send(f'{self.key} tof', tof_fig)

        # peak height spectra per channel
        ph_fig = MultiPlot(nevt, f'{self.key} peak heights', ncols=len(self.channels))
        for chan in self.channels:
            ph_fig.add(XYPlot(
                nevt, f'{self.key} ch{chan}',
                self.bins['peak_heights'],
                self.accum_dict[f'{self.key}_peak_heights_{chan}_accum'],
                xlabel='height / adu', ylabel='counts',
            ))
        publish.send(f'{self.key} peak heights', ph_fig)

        # waveform max spectra per channel
        max_fig = MultiPlot(nevt, f'{self.key} waveform max', ncols=len(self.channels))
        for chan in self.channels:
            max_fig.add(XYPlot(
                nevt, f'{self.key} ch{chan}',
                self.bins['max'],
                self.accum_dict[f'{self.key}_max_{chan}_accum'],
                xlabel='max / adu', ylabel='counts',
            ))
        publish.send(f'{self.key} max', max_fig)


str2plotter = {
    'ATMAnalyzer_SMD': ATM_plotter,
    'HSD_Analyzer':    HSD_plotter,

}

class EventHandler:
    def __init__(self, dets):
        
        self.plotters = []

        for key, value in dets.items():
            if 'accumulation_cnfg' not in value:
                continue
            
            analyzer_name = value['analyzer']
            if analyzer_name not in str2plotter:
                continue

            plotter_cls = str2plotter[analyzer_name]
            self.plotters.append(
                plotter_cls(
                    key=key,
                    accumulation_cnfg=value['accumulation_cnfg'],
                    plotting_cnfg=value.get('plotting_cnfg', {})
                )
            )
        publish.init()

    def callback(self, data_dict, nevt=0):
        for plotter in self.plotters:
            plotter.plot_data(data_dict, nevt)