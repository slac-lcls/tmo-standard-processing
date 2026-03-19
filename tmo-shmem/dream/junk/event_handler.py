import numpy as np
from psmon.plots import Image, MultiPlot, XYPlot

from scipy.ndimage.filters import gaussian_filter
import sys

sys.path.append("./timing_finder")
from scatterplot import scatterplot
from histogram import histogram1d, histogram2d  # ,histogram1droll
from collections import deque
from psmon import publish
from mpi4py import MPI
from time import time
from scipy.optimize import curve_fit as curve_fit


from collections import OrderedDict

from scipy.signal import savgol_filter as sg

HSD_BIN = 1.6826923076923078e-10


class EventHandler:
    def __init__(
        self,
        atm_analyzer,
        size=16,
    ):

        publish.init()

        self.initialize_q = True
        self.nevt_accum = np.zeros(size)

        self.perform_tt = False


        self.tt_sum_plot = func_plot(
            "tt-sums",
            maxlen=2000,
            n_shots=200,
            n_var=1,
            func=lambda y: np.mean(y),
            xlabel="time since start (s)",
            ylabel="tt/tt(bg) avg 400:900",
        )
        # initialise plot for MBES inner and outer sums over ROI
        self.tt_edges_plot = func_plot(
            "tt-edges",
            maxlen=2000,
            n_shots=1,
            n_var=1,
            func=lambda y: np.mean(y),
            xlabel="time since start (s)",
            ylabel="edge position (pix.)",
        )

    def callback(self, data_dict):
        
        if self.initialize_q:
            self.initialize_q=False
            self.t0 = time()
            self.tstart = time()

        self.nevt_accum[data_dict['rank']] = 0
        if True:
            time_elapsed = time() - self.t0
            print(f"Rate {np.round(np.sum(self.nevt_accum) / time_elapsed)} Hz ~ events accumulated : {np.sum(self.nevt_accum)}, time elapsed {np.round(time_elapsed)} s")
            self.inc = 0
            # self.t0 = time()

        time_since_start = time() - self.tstart


        # plot the raw HSD traces

        for hsd_channel in ['lmcp','lw','lu','lv']:
            # port_spectra_unwrap(hsd_channel, data_dict[hsd_channel], 1, nevt=0)
            port_spectra_unwrap_duck_goose(
                    hsd_channel,
                    data_dict['{}_wf'.format(hsd_channel)],
                    data_dict['{}_pad'.format(hsd_channel)],
                    1,
                    1,
                    nevt=0,
                    format_thing=["-", "."],
                    take_diff = False
                )


            port_spectra_unwrap(
                '{}_hf'.format(hsd_channel),
                data_dict['{}_hf'.format(hsd_channel)],
                1,
                nevt=0
            )

        if self.perform_tt:
            is_ttbg = self.atm_analyzer.is_background(
                data_dict["xrays_on"], data_dict["evr"], xgmd=xgmd, im=data_dict["imtt"]
            )

            if not is_ttbg:
                self.tt_sig = data_dict["imtt"]
                # The following method of atm_analyzer covers
                # 1. dark baseline subtraction
                # 2. thresholding from below
                # 3. division
                self.ttplot = self.atm_analyzer.calc_Rc(self.tt_sig)
                tt_edge = self.atm_analyzer.detect_edge(self.ttplot)

                self.tt_filt = gaussian_filter(self.ttplot, 3)

                ## ATM_OPAL processing
                self.tt_opal_sig = data_dict["imtt_opal"]
                self.tt_opalplot = (self.tt_opal_sig) / (self.tt_opal_bg)  # 35

                self.tt_edges_plot.append(
                    time_since_start, [tt_edge[0]]
                )
                self.tt_edges_plot.update_plot(np.sum(self.nevt_accum), True)

                # if tt_edge[0]>=0 and tt_edge[0]<2048:
                #     self.tt_edge_hist.fill(tt_edge[0])
                #     self.tt_edge_hist.update_plot(data_dict['nevt'], True)

                # and now plot timetool plots
                tt_xax = np.arange(len(data_dict["imtt"]))
                plot_ttraw = XYPlot(
                    np.sum(self.nevt_accum), "tt raw", tt_xax, data_dict["imtt"]
                )
                atmbg = self.atm_analyzer.bg
                if atmbg is None:
                    atmbg = np.zeros(tt_xax.size)
                plot_ttbg = XYPlot(np.sum(self.nevt_accum), "tt bg", tt_xax, atmbg)

                plot_tt = XYPlot(
                    np.sum(self.nevt_accum),
                    "tt/tt(bg)",
                    np.arange(len(self.ttplot)),
                    self.ttplot,
                )
                plot_tt_filt = XYPlot(
                    np.sum(self.nevt_accum),
                    "tt/tt(bg) gaussian filter",
                    np.arange(len(self.tt_filt)),
                    self.tt_filt,
                )

                multiplot_tt = MultiPlot(np.sum(self.nevt_accum), "timetool plots", ncols=2)
                multiplot_tt.add(plot_tt)
                multiplot_tt.add(plot_tt_filt)

                multiplot_tt2 = MultiPlot(np.sum(self.nevt_accum), "timetool plots", ncols=2)
                multiplot_tt2.add(plot_ttraw)
                multiplot_tt2.add(plot_ttbg)

                plot_tt_opal_sig = Image(
                    np.sum(self.nevt_accum), "tt opal sig", self.tt_opalplot.T, aspect_ratio=1
                )

                if (
                    data_dict["xgmd_energy"] > self.gdlim
                    and data_dict["imtt"].sum() != 0
                ):  # added TD 20241123 - we only want to plot the edge live when we have a visible edge
                    publish.send("timetool", multiplot_tt)
                    publish.send("timetool2", multiplot_tt2)
                    publish.send("tt-opal-sig", plot_tt_opal_sig)

                # plot atm piranha sums over ROI
                self.tt_sum_plot.append(
                    time_since_start, [self.ttplot[self.atm_analyzer.roi].mean()]
                ) 
                self.tt_sum_plot.update_plot(np.sum(self.nevt_accum), True)

            elif is_ttbg:
                # print('No ATM edge analysis')
                if data_dict["imtt"] is not None:
                    self.atm_analyzer.update_background(data_dict["imtt"])
                    if (
                        1 / (self.atm_analyzer.bg_count + 1)
                        < self.atm_analyzer.roll_rate
                    ):
                        self.atm_analyzer.roi = self.atm_analyzer.identify_roi()
                    self.tt_opal_bg = (
                        self.tt_opal_bg * 0.9 + 0.1 * data_dict["imtt_opal"]
                    )

            plot_tt_opal = Image(
                np.sum(self.nevt_accum),
                "tt opal raw",
                data_dict["imtt_opal"].T,
                aspect_ratio=1,
            )
            publish.send("tt-opal-raw", plot_tt_opal)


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


def port_spectra_unwrap(ttl, spectra_dict, nrm_prm, nevt=0):
    """
    want to loop through every port and plot the spectra for several different data formats (waveform and hit-found, single-shot and average, raw and FEX)
    this is a funciton to unwrap those dictionaries so the 'for-loop' doesnt need to be made for each plot.
    """

    fig = MultiPlot(nevt, ttl, ncols=4)
    for spectra_items in spectra_dict.items():
        name = spectra_items[0]
        times = spectra_items[1]["times"]
        spectra = spectra_items[1][0]
        plot_i = XYPlot(nevt, name, times, spectra / nrm_prm)
        fig.add(plot_i)
    publish.send(ttl, fig)


def port_spectra_unwrap_duck_goose(
    ttl,
    spectra_dict_duck,
    spectra_dict_goose,
    nrm_prm_duck,
    nrm_prm_goose,
    nevt=0,
    format_thing=["-", "-"],
    take_diff = False
):
    """
    want to loop through every port and plot the spectra for several different data formats (waveform and hit-found, single-shot and average, raw and FEX)
    this is a funciton to unwrap those dictionaries so the 'for-loop' doesnt need to be made for each plot.
    """

    fig = MultiPlot(nevt, ttl, ncols=4)
    for (key_duck, val_duck), (key_goose, val_goose) in zip(
        spectra_dict_duck.items(), spectra_dict_goose.items()
    ):
        name = key_duck
        times_duck = val_duck["times"]
        times_goose = val_goose["times"]
        spectra_duck = val_duck[0]
        spectra_goose = val_goose[0]
        if take_diff:
            times = [times_duck, times_goose,times_duck]
            specs = [spectra_duck / nrm_prm_duck, spectra_goose / nrm_prm_goose,
             (spectra_duck / nrm_prm_duck -  spectra_goose / nrm_prm_goose)]

        else:
            times =  [times_duck, times_goose]
            specs = [spectra_duck / nrm_prm_duck, spectra_goose / nrm_prm_goose]
        
        plot_i = XYPlot(
            nevt,
            name,
            times,
            specs,
            formats=format_thing,
        )
        fig.add(plot_i)
    publish.send(ttl, fig)
