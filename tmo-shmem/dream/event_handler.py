import numpy as np
from psmon.plots import Image, MultiPlot, XYPlot

from scipy.ndimage.filters import gaussian_filter
import sys

sys.path.append("./timing_finder")
from common.scatterplot import scatterplot
from common.histogram import histogram1d, histogram2d  # ,histogram1droll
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
        gdlim=0,
        avg_nums=50,
        hsd_bin_len=59_400*2,
        hf_hist_bin_len=100,
        gmd_bins=np.arange(0, 0.1, 0.005),
        gmd_bins_max=10,
        hsd_slct=[0,1],
        hsd_bin_len_dict={0:11880,1:11880},
        port_compare_slct=[0, 90],
        hsd_sum_slct=[0, 180],
        hist_pk_ht_bin=np.arange(0, (1 << 15) + 1, 1 << 6),
        amp_dist_plot_update=1_000,
        hsd_bin_times_dict={
            key:  np.arange(0, 11880)*HSD_BIN*10**6

            for key in [0,1]
        },
        tof_int_roi=(0, 10),
        hist_times=np.arange(0, 11880)*HSD_BIN*10**6,
        hist_count_bin=np.arange(0, 25),
        perform_tt=False,
        size=16,
    ):

        publish.init()

        self.hist_times = 0.5 * (hist_times[:-1] + hist_times[1:])
        self.hsd_bin_times_dict = hsd_bin_times_dict
        self.hsd_bin_len_dict = hsd_bin_len_dict
        self.hist_pk_ht_bin = hist_pk_ht_bin
        self.hist_count_bin = hist_count_bin
        self.tof_int_roi = tof_int_roi
        self.perform_tt = perform_tt
        self.hsd_slct = hsd_slct
        self.port_compare_slct = (port_compare_slct,)
        self.hsd_sum_slct = (hsd_sum_slct,)
        self.avg_nums = avg_nums
        self.gamma = 1 - np.exp(-np.log(2) / avg_nums)
        self.atm_analyzer = atm_analyzer
        self.gdlim = gdlim
        self.hf_hist_bin_len = hf_hist_bin_len
        self.avg_counter = 0
        self.gmd_bins = gmd_bins
        self.gmd_bins_max = gmd_bins_max  # max gmd bin for plotting
        self.inner_gmd_hist = np.zeros(len(gmd_bins))
        self.inner_gmd_hist_shots = np.zeros(len(gmd_bins)).astype(float)
        self.size = size
        self.nevt_accum = np.zeros(self.size)


        self.gmd_hist = histogram1d(
            "gdhist", np.linspace(0, 1.2, 100), xlabel="gmd energy (mJ)"
        )
        self.xgmd_hist = histogram1d(
            "gdhist", np.linspace(0, 0.05, 100), xlabel="xgmd energy (mJ)"
        )

        self.gmd_xgmd_plot = scatterplot(
            "gmd-xgmd-scatter", maxlen=1000, xlabel="gmd energy", ylabel="xgmd energy"
        )

        self.gmd_counts_plot = scatterplot(
            "gmd-counts-scatter", maxlen=1000, xlabel="gmd energy", ylabel="inner hits"
        )

        # initialize plot for covariance between FZP sum and GMD photodiodes
        self.fzp_gmd_cov = func_plot(
            "fzp-gmd-cov",
            maxlen=10000,
            n_shots=1000,
            xlabel="time since start (s)",
            ylabel="Cov(FZP sum, GMD)",
        )

        # initialize plot for rolling average of the ratio between the inner and outer anodes over time
        self.inner_outer_ratio = func_plot(
            "in-out-ratio",
            maxlen=10000,
            n_shots=50,
            n_var=1,
            # func=lambda t1, t2: np.sum(t1) / np.sum(t2),
            func = lambda y: np.mean(y),
            xlabel="time since start (s)",
            ylabel="<Sum(inner)/Sum(outer)>",
        )

        # initialise stripcharts for each port desired:
        self.wf_int_strip = {}
        self.hf_int_strip = {}
        for key in hsd_slct:
            self.wf_int_strip[key] = func_plot(
                f"waveform sums: {key}",
                maxlen=2000,
                n_shots=50,
                n_var=1,
                func=lambda y: np.mean(y),
                xlabel="time since start (s)",
                ylabel=f"integrated waveforms: {key} ~  {tof_int_roi}",
            )

            self.hf_int_strip[key] = func_plot(
                f"hit-found yield: {key}",
                maxlen=1000,
                n_shots=250,
                n_var=1,
                func=lambda y: np.mean(y),
                xlabel="time since start (s)",
                ylabel=f"hits: {key} ~  {tof_int_roi}",
            )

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
        self.mbes_sums_outer = func_plot(
            "mbes-sums-outer",
            maxlen=2000,
            n_shots=50,
            n_var=1,
            func=lambda y: -np.mean(y),
            xlabel="time since start (s)",
            ylabel="MBES sums outer",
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

        self.xgmd_accum, self.xgmd_accum_duck, self.xgmd_accum_goose = 0, 0, 0
        self.hsd_bin_times_dict = hsd_bin_times_dict
        self.hf_roll_avg_goose = OrderedDict(
            {
                key: {0: np.zeros(hf_hist_bin_len), "times": self.hist_times}
                for key in self.hsd_slct
            }
        )

        self.gmd_duck_goose  = {'duck': 0, 'goose': 0}
        self.gmd_duck_goose_decay = {'duck': 0, 'goose': 0}
        self.xgmd_duck_goose = {'duck': 0, 'goose': 0}
        self.xgmd_duck_goose_decay = {'duck': 0, 'goose': 0}

        self.scan_pt_accum = np.array([])
        self.scan_yield_accum = {'duck':[],'goose':[]}
        self.scan_gmd_accum = {'duck':[],'goose':[]}

        self.wf_duck_goose = {
            key: 
                {
                    hsd_num: {
                        'times': np.arange(0, self.hsd_bin_len_dict[hsd_num]) * HSD_BIN,
                        0: np.zeros(self.hsd_bin_len_dict[hsd_num])
                    }
                    for hsd_num in self.hsd_slct
                }
            
            for key in ['duck', 'goose']
        }

        self.wf_duck_goose_decay = {
            key: 
                {
                    hsd_num: {
                        'times': np.arange(0, self.hsd_bin_len_dict[hsd_num]) * HSD_BIN,
                        0: np.zeros(self.hsd_bin_len_dict[hsd_num])
                    }
                    for hsd_num in self.hsd_slct
                }
            
            for key in ['duck', 'goose']
        }

        self.hf_duck_goose = {
            key: 
                {
                    hsd_num: {
                        'times': self.hist_times,
                        0: np.zeros(len(self.hist_times))
                    }
                    for hsd_num in self.hsd_slct
                }
            
            for key in ['duck', 'goose']
        }


        self.hf_duck_goose_decay = {
            key: 
                {
                    hsd_num: {
                        'times': self.hist_times,
                        0: np.zeros(len(self.hist_times))
                    }
                    for hsd_num in self.hsd_slct
                }
            
            for key in ['duck', 'goose']
        }

        # initialize plot for pulse amplitude distribution (histogram):
        self.pk_height_hist = OrderedDict(
            {key: np.zeros(self.hist_pk_ht_bin.shape[0] - 1) for key in self.hsd_slct}
        )
        self.counts_hist = OrderedDict(
            {key: np.zeros(self.hist_count_bin.shape[0] - 1) for key in self.hsd_slct}
        )

        # initialize some other parameters
        self.tstart = time()
        # self.t0 = time()
        self.n = 0
        self.inc = 0
        self.tfready = False

        self.rank_hist = np.zeros_like(np.arange(0, self.size - 1))

        self.tt_opal_sig = np.ones((1024, 1024))
        self.tt_opal_bg = np.ones((1024, 1024))

        comm = MPI.COMM_WORLD
        rank = comm.Get_rank()
        size = comm.Get_size()
        print("Event handler created on node %i (size: %i)" % (rank, size))
        self.initialize_q = True
    def callback(self, data_dict):
        
        if self.initialize_q:
            self.initialize_q=False
            self.t0=time()

        self.nevt_accum[data_dict['rank']] = data_dict['nevt_accum']
        self.n += 1
        self.inc += 1
        if self.inc == 1:
            time_elapsed = time() - self.t0
            print(f"Rate {np.round(np.sum(self.nevt_accum) / time_elapsed)} Hz ~ events accumulated : {np.sum(self.nevt_accum)}, time elapsed {np.round(time_elapsed)} s")
            self.inc = 0
            # self.t0 = time()

        time_since_start = time() - self.tstart

        self.rank_hist = self.rank_hist + data_dict["rank_hist"]
        rank_hist_fig = XYPlot(
            np.sum(self.nevt_accum),
            "rank histogram",
            np.arange(0, self.size - 1),
            self.rank_hist,
        )
        publish.send("rank histogram", rank_hist_fig)

        for evt_key in ['duck','goose']:
            for key in self.hsd_slct:
                # self.wf_duck_goose[evt_key][key][0] += data_dict['wf_duck_goose'][evt_key][key][0]
                self.hf_duck_goose[evt_key][key][0] += data_dict['hf_duck_goose'][evt_key][key][0]
                # self.wf_duck_goose_decay[evt_key][key][0] += self.gamma * (data_dict['wf_duck_goose'][evt_key][key][0] - self.wf_duck_goose_decay[evt_key][key][0])
                self.hf_duck_goose_decay[evt_key][key][0] += self.gamma * (data_dict['hf_duck_goose'][evt_key][key][0] - self.hf_duck_goose_decay[evt_key][key][0])
            self.xgmd_duck_goose[evt_key] +=data_dict['xgmd_duck_goose'][evt_key]
            self.xgmd_duck_goose_decay[evt_key] +=self.gamma*(data_dict['xgmd_duck_goose'][evt_key] - self.xgmd_duck_goose_decay[evt_key])
            self.gmd_duck_goose[evt_key] +=data_dict['gmd_duck_goose'][evt_key]
            self.gmd_duck_goose_decay[evt_key] +=self.gamma*(data_dict['gmd_duck_goose'][evt_key] - self.gmd_duck_goose_decay[evt_key])
        
        # port_spectra_unwrap_duck_goose(
        #     "duck-goose wf accum",
        #     self.wf_duck_goose['duck'],
        #     self.wf_duck_goose['goose'],
        #     self.xgmd_duck_goose['duck'],
        #     self.xgmd_duck_goose['goose'],
        #     np.sum(self.nevt_accum),
        #     format_thing=["-", "-","-"],
        #     take_diff=True
        # )

        # port_spectra_unwrap_duck_goose(
        #     "duck-goose wf accum decay",
        #     self.wf_duck_goose_decay['duck'],
        #     self.wf_duck_goose_decay['goose'],
        #     self.xgmd_duck_goose_decay['duck'],
        #     self.xgmd_duck_goose_decay['goose'],
        #     np.sum(self.nevt_accum),
        #     format_thing=["-", "-","-"],
        #     take_diff=False
        # )

        port_spectra_unwrap_duck_goose(
            "duck-goose hf accum",
            self.hf_duck_goose['duck'],
            self.hf_duck_goose['goose'],
            self.xgmd_duck_goose['duck'],
            self.xgmd_duck_goose['goose'],
            np.sum(self.nevt_accum),
            format_thing=["-", "-","-"],
            take_diff=False
        )



        port_spectra_unwrap_duck_goose(
            "duck-goose hf accum decay",
            self.hf_duck_goose_decay['duck'],
            self.hf_duck_goose_decay['goose'],
            self.xgmd_duck_goose_decay['duck'],
            self.xgmd_duck_goose_decay['goose'],
            np.sum(self.nevt_accum),
            format_thing=["-", "-","-"],
            take_diff=False
        )
        port_spectra_unwrap_duck_goose(
            "waveform hit-found superpose",
            data_dict["hsd_waveforms"],
            data_dict["peak_wf_pad"],
            1,
            1,
            data_dict['nevt'],
            format_thing=["-", ".-"],
        )

        port_spectra_unwrap(
            "itof waveforms (single shot)",
            data_dict["itof_hsd"],
            1,
            data_dict['nevt'],
        )

        # Histogramming for peak amplitude distribution
        figero = MultiPlot(self.nevt_accum, "amplitude dist hist", ncols=4)
        for key, value in data_dict["peak_heights_hist"].items():
            self.pk_height_hist[key] += value
            plot_i = XYPlot(
                np.sum(self.nevt_accum),
                key,
                self.hist_pk_ht_bin[0:-1],
                self.pk_height_hist[key],
            )
            figero.add(plot_i)
            publish.send("amplitude dist hist", figero)

        # Histogramming for number of hits within the given window....
        figero = MultiPlot(self.nevt_accum, "counts hist", ncols=4)
        for key, value in data_dict["hsd_fex_pks_counts_hist"].items():
            self.counts_hist[key] += value
            plot_i = XYPlot(
                np.sum(self.nevt_accum),
                key,
                self.hist_count_bin[0:-1],
                self.counts_hist[key],
            )
            figero.add(plot_i)
            publish.send("counts dist hist", figero)




        for key, value in self.wf_int_strip.items():
            value.append(time_since_start, [data_dict["hsd_waveforms_int"][key]])
            value.update_plot(np.sum(self.nevt_accum), True)

        for key, value in self.hf_int_strip.items():
            value.append(time_since_start, [data_dict["hsd_fex_pks_counts_roi"][key]])
            value.update_plot(np.sum(self.nevt_accum), True)

        self.inner_outer_ratio.append(
                    time_since_start, [data_dict["hsd_fex_pks_counts_roi"][0]/1])
        self.inner_outer_ratio.update_plot(np.sum(self.nevt_accum), True)


        # scan_pt_new = np.isin(data_dict['scan_pt'],self.scan_pt_accum)
        for pt in data_dict['scan_pt']:
            if pt not in self.scan_pt_accum:
                self.scan_pt_accum = np.append(self.scan_pt_accum,pt)
                for evt_key in ['duck','goose']:
                    self.scan_gmd_accum[evt_key] = np.append(self.scan_gmd_accum[evt_key],0)
                    self.scan_yield_accum[evt_key] = np.append(self.scan_yield_accum[evt_key],0)
            idx_accum = np.where(self.scan_pt_accum==pt)[0]
            idx = np.where(data_dict['scan_pt']==pt)[0]
            for evt_key in ['duck','goose']:
                self.scan_gmd_accum[evt_key][idx_accum] += data_dict['scan_gmd'][evt_key][idx]
                self.scan_yield_accum[evt_key][idx_accum] += data_dict['scan_yield'][evt_key][idx]


        sort_id = np.argsort(self.scan_pt_accum)
        plot_delay_dependent_yield = XYPlot(np.sum(self.nevt_accum),
                                            'scan yield',
                                            self.scan_pt_accum[sort_id ],
                                            [self.scan_yield_accum['duck'][sort_id] /self.scan_gmd_accum['duck'][sort_id],
                                             self.scan_yield_accum['goose'][sort_id] /self.scan_gmd_accum['goose'][sort_id]])
        publish.send("scan yield", plot_delay_dependent_yield)


        if data_dict["xrays_on"]:

            # plot fzp spectrum (piranha)
            self.fzp_gmd_cov.append(
                time_since_start, [data_dict["gmd_energy"], data_dict["im_fzp"].sum()]
            )
            self.gmd_xgmd_plot.append(data_dict["gmd_energy"], data_dict["xgmd_energy"])
            self.gmd_counts_plot.append(
                data_dict["gmd_energy"],
                data_dict["hsd_fex_pks_counts_roi"][self.hsd_slct[0]],
            )
            plot_fzp_im = XYPlot(
                np.sum(self.nevt_accum),
                "FZP (piranha)",
                np.arange(len(data_dict["im_fzp"])),
                data_dict["im_fzp"],
            )
            publish.send("fzp-piranha", plot_fzp_im)

            self.fzp_gmd_cov.update_plot(self.nevt_accum, True)

            self.gmd_xgmd_plot.update_plot(self.nevt_accum)

            self.gmd_counts_plot.update_plot(self.nevt_accum)

            # The following if-else condition logic handles the time-tool analysis and plots
        xgmd = None if data_dict["xgmd_energy"] < 0 else data_dict["xgmd_energy"]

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
