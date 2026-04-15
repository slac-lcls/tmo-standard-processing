import numpy as np
from psmon.plots import Image, MultiPlot, XYPlot

import os
import sys
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from scatterplot import scatterplot
from collections import deque
from psmon import publish
from time import time

import epics


from collections import OrderedDict

from scipy.signal import savgol_filter as sg

HSD_BIN = 1.6826923076923078e-10


class EventHandler:
    def __init__(
        self,
        perform_ATM_q,
        perform_hf_q,
        atm_esnr_edges,
        atm_eheight_edges,
        atm_epos_edges,
        gmd_edges ,
        xgmd_edges,
        hsd_slct,
        hits_per_shot_edges,
        hsd_fex_max_edges,
        hsd_hf_heights_edges,
        etof_edges,
        size,
        scan_bins,
        fzp_avg = 0,
        pv_correction_q = False
    ):




        self.pv_correction_q = pv_correction_q

        self.fzp_avg = fzp_avg
        self.fzp_gamma = 1 - np.exp(-np.log(2) * self.fzp_avg)

        self.perform_ATM_q = perform_ATM_q
        self.perform_hf_q = perform_hf_q
        self.hsd_slct = hsd_slct
        self.avg_counter = 0
        self.size = size
        self.nevt_accum = np.zeros(self.size)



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
        self.hf_int_strip = {}
        for key in hsd_slct:

            self.hf_int_strip[key] = func_plot(
                f"hit-found yield: {key}",
                maxlen=250,
                n_shots=100,
                n_var=1,
                func=lambda y: np.mean(y),
                xlabel="time since start (s)",
                ylabel=f"hits per shot: {key} ",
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

        self.gmd_duck_goose_decay = {'duck': 0, 'goose': 0}
        self.xgmd_duck_goose_decay = {'duck': 0, 'goose': 0}

        self.scan_pt_accum = np.array([])
        self.scan_yield_accum = {'duck':[],'goose':[]}
        self.scan_gmd_accum = {'duck':[],'goose':[]}


        self.fzp_spec = np.zeros(2048,dtype=float)

        # initialize some other parameters
        self.tstart = time()
        # self.t0 = time()
        self.n = 0
        self.inc = 0
        self.tfready = False

        self.rank_edges = np.arange(0,size+1)
        self.rank_bins = 0.5*(self.rank_edges[:-1]+self.rank_edges[1:])
        self.rank_spec = np.zeros_like(self.rank_bins)

        self.tt_opal_sig = np.ones((1024, 1024))
        self.tt_opal_bg = np.ones((1024, 1024))

        self.gmd_edges = np.arange(*gmd_edges)
        self.gmd_bins = 0.5*(self.gmd_edges[:-1]+self.gmd_edges[1:])
        self.gmd_spec = np.zeros_like(self.gmd_bins)

        self.xgmd_edges = np.arange(*xgmd_edges)
        self.xgmd_bins = 0.5*(self.xgmd_edges[:-1]+self.xgmd_edges[1:])
        self.xgmd_spec = np.zeros_like(self.xgmd_bins)

        self.xgmd_gmd_edges = np.arange(*gmd_edges)
        self.xgmd_gmd_bins = 0.5*(self.xgmd_gmd_edges[:-1]+self.xgmd_gmd_edges[1:])
        self.xgmd_gmd_spec_0 = np.zeros_like(self.xgmd_gmd_bins)
        self.xgmd_gmd_spec_1 = np.zeros_like(self.xgmd_gmd_bins)


        self.atm_esnr_edges = np.arange(*atm_esnr_edges)
        self.atm_esnr_bins = 0.5*(self.atm_esnr_edges[:-1]+self.atm_esnr_edges[1:])
        self.atm_esnr_spec = np.zeros_like(self.atm_esnr_bins)

        self.atm_eheight_edges = np.arange(*atm_eheight_edges)
        self.atm_eheight_bins = 0.5*(self.atm_eheight_edges[:-1]+self.atm_eheight_edges[1:])
        self.atm_eheight_spec = np.zeros_like(self.atm_eheight_bins)

        self.atm_epos_edges= np.arange(*atm_epos_edges)
        self.atm_epos_bins= 0.5*(self.atm_epos_edges[:-1]+self.atm_epos_edges[1:])
        self.atm_epos_spec = np.zeros_like(self.atm_epos_bins)

        self.atm_eheight_xgmd_edges = np.arange(*xgmd_edges)
        self.atm_eheight_xgmd_bins = 0.5*(self.atm_eheight_xgmd_edges[:-1]+self.atm_eheight_xgmd_edges[1:])
        self.atm_eheight_xgmd_spec_0 = np.zeros_like(self.atm_eheight_xgmd_bins)
        self.atm_eheight_xgmd_spec_1 = np.zeros_like(self.atm_eheight_xgmd_bins)

        self.atm_snr_xgmd_edges = np.arange(*xgmd_edges)
        self.atm_snr_xgmd_bins = 0.5*(self.atm_snr_xgmd_edges[:-1]+self.atm_snr_xgmd_edges[1:])
        self.atm_snr_xgmd_spec_0 = np.zeros_like(self.atm_snr_xgmd_bins)
        self.atm_snr_xgmd_spec_1 = np.zeros_like(self.atm_snr_xgmd_bins)


        self.hits_per_shot_edges = np.arange(*hits_per_shot_edges)
        self.hits_per_shot_bins = 0.5*(self.hits_per_shot_edges[:-1]+self.hits_per_shot_edges[1:])

        self.hits_per_shot_xgmd_edges = np.arange(*xgmd_edges)
        self.hits_per_shot_xgmd_bins = 0.5*(self.hits_per_shot_xgmd_edges[:-1]+self.hits_per_shot_xgmd_edges[1:])

        self.hsd_fex_max_edges = np.arange(*hsd_fex_max_edges)
        self.hsd_fex_max_bins = 0.5*(self.hsd_fex_max_edges[:-1]+self.hsd_fex_max_edges[1:])

        self.hsd_hf_heights_edges = np.arange(*hsd_hf_heights_edges)
        self.hsd_hf_heights_bins = 0.5*(self.hsd_hf_heights_edges[:-1]+self.hsd_hf_heights_edges[1:])


        self.scan_bins = scan_bins

        self.scan_counts = np.zeros_like(self.scan_bins,dtype=int)
        self.scan_spectra = np.zeros((len(self.scan_bins),59_400,len(self.hsd_slct)),dtype=int)


        hits_per_shot,hits_per_shot_xgmd,hsd_fex_max,hsd_hf_heights  = {},{},{},{}

        for chan in self.hsd_slct:
            hits_per_shot[chan] = {'hits_per_shot': self.hits_per_shot_bins, 0: np.zeros_like(self.hits_per_shot_bins)}
            hits_per_shot_xgmd[chan] = {'xgmd_bins': self.hits_per_shot_xgmd_bins, 0: np.zeros_like(self.hits_per_shot_xgmd_bins), 1 : np.zeros_like(self.hits_per_shot_xgmd_bins)}
            hsd_fex_max[chan] = {'FEX_max': self.hsd_fex_max_bins, 0 : np.zeros_like(self.hsd_fex_max_bins)}
            hsd_hf_heights[chan] = {'hf_heights': self.hsd_hf_heights_bins, 0 : np.zeros_like(self.hsd_hf_heights_bins)}

        self.hits_per_shot = OrderedDict(hits_per_shot.items())
        self.hits_per_shot_xgmd = OrderedDict(hits_per_shot_xgmd.items())
        self.hsd_fex_max = OrderedDict(hsd_fex_max.items())
        self.hsd_hf_heights = OrderedDict(hsd_hf_heights.items())


        self.etof_edges = np.arange(*etof_edges)
        self.etof_bins = 0.5*(self.etof_edges[:-1]+self.etof_edges[1:])

        # for the duck-goose accumulation
        self.etof_duck_goose_spec = {evt_key: {chan_key: {'times':self.etof_bins , 0: np.zeros_like(self.etof_bins)} for chan_key in self.hsd_slct} for evt_key in ['duck','goose']}
        self.atmsnr_duck_goose_spec = {evt_key : np.zeros(len(self.atm_esnr_bins)) for evt_key in ['duck','goose']}
        self.xgmd_duck_goose = {evt_key: 0 for evt_key in ['duck','goose']}
        self.evt_num_duck_goose = {evt_key: 0 for evt_key in ['duck','goose']}

        self.scan_pt = np.array([])


        # EPICS PVs

        pv_status = epics.PV('TMO:VARS:TTZF_sStatus')
        self.pv_status = pv_status==1
        # self.pv_status = True

        self.pv_post1 = epics.PV('TMO:VARS:TTZF_sPost1')
        self.pv_post2 = epics.PV('TMO:VARS:TTZF_sPost2')


        self.initialize_q = True


    def callback(self, data_dict,
                 tt_gdlim):

        if self.initialize_q:
            self.initialize_q=False
            publish.init()
            self.t0=time()

        if self.pv_correction_q:
            if epics.PV('TMO:VARS:TTZF_sStatus').get()>0:

                self.xgmd_accum, self.xgmd_accum_duck, self.xgmd_accum_goose = 0, 0, 0

                self.gmd_duck_goose_decay = {'duck': 0, 'goose': 0}
                self.xgmd_duck_goose_decay = {'duck': 0, 'goose': 0}

                self.scan_pt_accum = np.array([])
                self.scan_yield_accum = {'duck':[],'goose':[]}
                self.scan_gmd_accum = {'duck':[],'goose':[]}


                self.fzp_spec = np.zeros(2048,dtype=float)
                # self.fzp_op = np.zeros((2,2))
                self.fzp_rois = np.zeros(2)

                # initialize some other parameters
                self.inc = 0

                self.rank_spec = np.zeros_like(self.rank_bins)

                self.tt_opal_sig = np.ones((1024, 1024))
                self.tt_opal_bg = np.ones((1024, 1024))

                self.gmd_spec = np.zeros_like(self.gmd_bins)
                self.xgmd_spec = np.zeros_like(self.xgmd_bins)

                self.xgmd_gmd_spec_0 = np.zeros_like(self.xgmd_gmd_bins)
                self.xgmd_gmd_spec_1 = np.zeros_like(self.xgmd_gmd_bins)

                self.atm_esnr_spec = np.zeros_like(self.atm_esnr_bins)
                
                self.atm_eheight_spec = np.zeros_like(self.atm_eheight_bins)

                self.atm_epos_spec = np.zeros_like(self.atm_epos_bins)
                
                self.atm_eheight_xgmd_spec_0 = np.zeros_like(self.atm_eheight_xgmd_bins)
                self.atm_eheight_xgmd_spec_1 = np.zeros_like(self.atm_eheight_xgmd_bins)

                self.atm_snr_xgmd_spec_0 = np.zeros_like(self.atm_snr_xgmd_bins)
                self.atm_snr_xgmd_spec_1 = np.zeros_like(self.atm_snr_xgmd_bins)

                
                self.scan_counts = np.zeros_like(self.scan_bins,dtype=int)
                self.scan_spectra = np.zeros((len(self.scan_bins),59_400,len(self.hsd_slct)),dtype=int)


                # for the duck-goose accumulation
                self.etof_duck_goose_spec = {evt_key: {chan_key: {'times':self.etof_bins , 0: np.zeros_like(self.etof_bins)} for chan_key in self.hsd_slct} for evt_key in ['duck','goose']}
                self.atmsnr_duck_goose_spec = {evt_key : np.zeros(len(self.atm_esnr_bins)) for evt_key in ['duck','goose']}
                self.xgmd_duck_goose = {evt_key: 0 for evt_key in ['duck','goose']}
                self.evt_num_duck_goose = {evt_key: 0 for evt_key in ['duck','goose']}


                epics.PV('TMO:VARS:TTZF_sStatus').put(0)
                print('resetting')
                #sys.exit()
		
            

        self.nevt_accum[data_dict['rank']] = data_dict['nevt_accum']
        self.n += 1
        self.inc += 1
        if self.inc == 1:
            time_elapsed = time() - self.t0
            print(f"Rate {np.round(np.sum(self.nevt_accum) / time_elapsed)} Hz ~ events accumulated : {np.sum(self.nevt_accum)}, time elapsed {np.round(time_elapsed)} s")
            self.inc = 0
            # self.t0 = time()

        time_since_start = time() - self.tstart

        FZP_single_shot = XYPlot(
                data_dict['nevt'],
                'FZP single shot',
                np.arange(0,len(data_dict['fzp'])),
                data_dict['fzp'],
            )
        publish.send('FZP single shot',FZP_single_shot)


        self.fzp_spec = self.fzp_gamma*self.fzp_spec + data_dict["fzp_spec"]
# += self.gamma * (data_dict['hf_duck_goose'][evt_key][key][0] - self.hf_duck_goose_decay[evt_key][key][0])
        plot_fzp_avg = XYPlot(np.sum(self.nevt_accum),
                                  f"FZP average (decay: {self.fzp_avg})",
                                  np.arange(2048),
                                  self.fzp_spec)
        publish.send("FZP decay",plot_fzp_avg)


        # accumulate the data and plot the spectrum
        for spec,bins, spec_name, ttl, x_axis in zip([self.rank_spec,self.gmd_spec,self.xgmd_spec],
                                                [self.rank_bins,self.gmd_bins,self.xgmd_bins],
                                                ["rank_spec","gmd_spec","xgmd_spec"],
                                                ["rank spectrum", "gmd spectrum", "xgmd spectrum"],
                                                ["Rank / shot", "Pulse Energy / uJ", "Pulse Energy / uJ"]):

            spec+=data_dict[spec_name][0]
            hist_fig = XYPlot(
                np.sum(self.nevt_accum),
                ttl,
                bins,
                spec,
                xlabel=x_axis
            )
            publish.send(ttl, hist_fig)


        self.scan_counts += data_dict['scan_counts']
        scan_counts_fig = XYPlot(
            np.sum(self.nevt_accum),
            'scan counts',
            self.scan_bins,
            self.scan_counts,
            xlabel='points',
            ylabel='counts'
        )
        publish.send('scan counts',scan_counts_fig)

        self.scan_spectra += data_dict['scan_spectra']

        scan_spectra_fig = MultiPlot(np.sum(self.nevt_accum),'scan spectra',ncols=4)
        for i,chan in enumerate(self.hsd_slct):
            spec_2d_i = self.scan_spectra[:,:,i].T/self.scan_counts
            chan_plot = Image(
                np.sum(self.nevt_accum),
                f'scan spectra {chan}',
                spec_2d_i,
                aspect_ratio=spec_2d_i.shape[1]/spec_2d_i.shape[0],
            )
            scan_spectra_fig.add(chan_plot)
        publish.send('scan spectra',scan_spectra_fig)


        spec_int_2d_i = self.scan_spectra.sum(1).T/self.scan_counts
        scan_spectra_int_fig = Image(
                np.sum(self.nevt_accum),
                f'scan spectra int',
                spec_int_2d_i,
                aspect_ratio=spec_int_2d_i.shape[1]/spec_int_2d_i.shape[0],
            )
        publish.send('scan spectra int',scan_spectra_int_fig)

        # accumulate the spectrum correlated with the gmd

        self.xgmd_gmd_spec_0 += data_dict["gmd_xgmd_spec"][0]
        self.xgmd_gmd_spec_1 += data_dict["gmd_xgmd_spec"][1]
        bins = self.xgmd_gmd_bins
        corr_fig = XYPlot(
            np.sum(self.nevt_accum),
            "gmd xgmd corr",
            bins,
            self.xgmd_gmd_spec_0/self.xgmd_gmd_spec_1,
            xlabel="GMD",
            ylabel="XGMD",
            formats="o",
        )
        publish.send("gmd_xgmd_corr", corr_fig)


        if self.perform_ATM_q:


            for spec,bins, spec_name, ttl, x_axis in zip([self.atm_esnr_spec,self.atm_eheight_spec,self.atm_epos_spec],
                                                [self.atm_esnr_bins,self.atm_eheight_bins,self.atm_epos_bins],
                                                ["atm_esnr_spec","atm_eheight_spec","atm_epos_spec"],
                                                ["ATM snr spectrum", "ATM edge height spectrum", "ATM edge position spectrum"],
                                                ["snr / shot", "height / adu", "position / pix."]):

                spec+=data_dict[spec_name][0]
                hist_fig = XYPlot(
                    np.sum(self.nevt_accum),
                    ttl,
                    bins,
                    spec,
                    xlabel=x_axis
                )
                publish.send(ttl, hist_fig)

            self.atmsnr_duck_goose_spec['duck'] += data_dict['atmsnr_duck_goose_spec']['duck'][0]
            self.atmsnr_duck_goose_spec['goose'] += data_dict['atmsnr_duck_goose_spec']['goose'][0]
            atm_snr_duck_goose_figure = MultiPlot(np.sum(self.nevt_accum),'atm snr duck goose spectra',ncols=2)
            atm_snr_duck_goose_plot =  XYPlot(
                        np.sum(self.nevt_accum),
                        "atm snr duck goose",
                        [self.atm_esnr_bins,self.atm_esnr_bins],
                        [self.atmsnr_duck_goose_spec['duck']/self.evt_num_duck_goose['duck'],
                         self.atmsnr_duck_goose_spec['goose']/self.evt_num_duck_goose['goose']],
                        xlabel="esnr",
                        ylabel="counts",
                    )
            atm_snr_duck_goose_figure.add(atm_snr_duck_goose_plot)


            h_sig = self.atmsnr_duck_goose_spec['duck']/self.evt_num_duck_goose['duck']
            h_bkg = self.atmsnr_duck_goose_spec['goose']/self.evt_num_duck_goose['goose']
            P = h_sig/(h_sig + h_bkg)
            atm_snr_duck_goose_confidence =  XYPlot(
                        np.sum(self.nevt_accum),
                        "sig / (sig+bkg) atm snr duck goose",
                        self.atm_esnr_bins,
                        P,
                        xlabel="esnr",
                        ylabel="sig / (sig + bkg)",
                    )
            atm_snr_duck_goose_figure.add(atm_snr_duck_goose_confidence)
            publish.send("atm snr duck goose",atm_snr_duck_goose_figure)


            if self.pv_status: # check if readback is on
                if data_dict["atm_esnr"] >= self.atm_esnr_bins[np.argmin(np.abs(P-0.8))] :
                    self.pv_post1.put(data_dict["atm_epos"])

            # accumulate the spectrum correlated with the gmd
            self.atm_eheight_xgmd_spec_0 += data_dict["atm_eheight_xgmd_spec"][0]
            self.atm_eheight_xgmd_spec_1 += data_dict["atm_eheight_xgmd_spec"][1]
            bins = self.atm_eheight_xgmd_bins
            corr_fig = XYPlot(
                np.sum(self.nevt_accum),
                "atm eheight xgmd corr",
                bins,
                self.atm_eheight_xgmd_spec_0/self.atm_eheight_xgmd_spec_1,
                xlabel="GMD / uJ",
                ylabel="atm eheight",
                formats="o",
            )
            publish.send("atm_eheight_xgmd_corr", corr_fig)

            self.atm_snr_xgmd_spec_0 += data_dict["atm_snr_xgmd_spec"][0]
            self.atm_snr_xgmd_spec_1 += data_dict["atm_snr_xgmd_spec"][1]
            bins = self.atm_snr_xgmd_bins
            corr_fig = XYPlot(
                np.sum(self.nevt_accum),
                "atm snr xgmd corr",
                bins,
                self.atm_snr_xgmd_spec_0/self.atm_snr_xgmd_spec_1,
                xlabel="XGMD / uJ",
                ylabel="atm snr",
                formats="o",
            )
            publish.send("atm_snr_xgmd_corr", corr_fig)



            # single shot atm analysis results

            if not data_dict["atm_is_bg"] and data_dict["imtt"].sum() != 0 and data_dict['xgmd_energy'] >= tt_gdlim:
                self.tt_edges_plot.append(
                    time_since_start, [data_dict['atm_epos']]
                )
                self.tt_edges_plot.update_plot(np.sum(self.nevt_accum), True)

                # ... and now plot timetool plots
                tt_xax = np.arange(len(data_dict["imtt"]))
                plot_ttraw = XYPlot(
                    np.sum(self.nevt_accum), "tt raw", tt_xax, data_dict["imtt"]
                )
                if data_dict['atm_bkg'] is None:
                    atmbg = np.zeros(tt_xax.size)
                else:
                    atmbg = data_dict['atm_bkg']
                plot_ttbg = XYPlot(np.sum(self.nevt_accum), "tt bg", tt_xax, atmbg)

                plot_tt = XYPlot(
                    np.sum(self.nevt_accum),
                    "tt/tt(bg)",
                    [np.arange(len(data_dict['atm_r_contra'])),2*[data_dict['atm_epos']]],
                    [data_dict['atm_r_contra'],[np.min(data_dict['atm_r_contra']),np.max(data_dict['atm_r_contra'])]],
                    xlabel="pixel",
                    ylabel="tt/tt(bg) value",
                    formats=["-", "o-"],
                )
                plot_tt_filt = XYPlot(
                    np.sum(self.nevt_accum),
                    "tt/tt(bg) gaussian filter",
                    [np.arange(len(data_dict['atm_r_contra'])),2*[data_dict['atm_epos']]],
                    [data_dict['atm_r_contra_filt'],[np.min(data_dict['atm_r_contra']),np.max(data_dict['atm_r_contra'])]],
                )

                multiplot_tt = MultiPlot(np.sum(self.nevt_accum), "timetool plots", ncols=2)
                multiplot_tt.add(plot_tt)
                multiplot_tt.add(plot_tt_filt)

                multiplot_tt2 = MultiPlot(np.sum(self.nevt_accum), "timetool plots", ncols=2)
                multiplot_tt2.add(plot_ttraw)
                multiplot_tt2.add(plot_ttbg)

                publish.send("timetool", multiplot_tt)
                publish.send("timetool2", multiplot_tt2)

                self.tt_sum_plot.append(
                    time_since_start, [data_dict['atm_r_contra_mean']]
                )
                self.tt_sum_plot.update_plot(np.sum(self.nevt_accum), True)

        if self.perform_hf_q:

            superpose_plt = MultiPlot(data_dict['nevt'],"Waveform + Hit Found",ncols=4)
            for i in self.hsd_slct:
                plt_i = XYPlot(
                    ts = 0,
                    title = str(i),
                    xdata = [np.arange(0,len(data_dict['hsd_padded_'+str(i)])),
                            data_dict['var_hsd_hf_times_'+str(i)]],
                    ydata = [data_dict['hsd_padded_'+str(i)],
                            data_dict['var_hsd_hf_heights_'+str(i)]],
                            formats = ['-','.'],
                )
                superpose_plt.add(plt_i)
            publish.send("waveform hit-found superpose",superpose_plt)

            for (chan,vals),(chan_smd,vals_smd) in zip(self.hits_per_shot.items(),data_dict['hits_per_shot_spec'].items()):
                vals[0]+=vals_smd[0]

            for (chan,vals),(chan_smd,vals_smd) in zip(self.hsd_fex_max.items(),data_dict['hsd_fex_max_spec'].items()):
                vals[0]+=vals_smd[0]

            for (chan,vals),(chan_smd,vals_smd) in zip(self.hsd_hf_heights.items(),data_dict['var_hsd_hf_heights_spec'].items()):
                vals[0]+=vals_smd[0]

            hits_per_shot_xgmd_ = dict()
            for (chan,vals),(chan_smd,vals_smd) in zip(self.hits_per_shot_xgmd.items(),data_dict['hsd_hf_hits_per_shot_xgmd'].items()):
                vals[0]+=vals_smd[0]
                vals[1]+=vals_smd[1]
                hits_per_shot_xgmd_[chan] = {'xgmd_bins': vals['xgmd_bins'], 0 : vals[0]/vals[1]}

            port_spectra_unwrap(
                "hits per shot",
                self.hits_per_shot,
                1,
                "hits_per_shot",
                np.sum(self.nevt_accum),
                y_label = 'counts'
            )

            port_spectra_unwrap(
                "hf heights",
                self.hsd_hf_heights,
                1,
                "hf_heights",
                np.sum(self.nevt_accum),
                y_label = 'counts'
            )

            port_spectra_unwrap(
                "FEX maximum",
                self.hsd_fex_max,
                1,
                "FEX_max",
                np.sum(self.nevt_accum),
                y_label = 'counts'
            )

            port_spectra_unwrap(
                "hits per shot vs xgmd",
                hits_per_shot_xgmd_,
                1,
                "xgmd_bins",
                np.sum(self.nevt_accum),
                y_label = 'counts',
                format_thing='.'

            )

            for evr_str in ['duck','goose']:

                self.xgmd_duck_goose[evr_str]+=data_dict['xgmd_duck_goose'][evr_str]
                self.evt_num_duck_goose[evr_str]+=data_dict['evt_num_duck_goose'][evr_str]

                for (chan,vals_accum),vals_ in zip(self.etof_duck_goose_spec[evr_str].items(),data_dict['etof_duck_goose_spec'][evr_str].values()):
                    vals_accum[0] +=vals_[0]


            port_spectra_unwrap_duck_goose(
                "duck-goose hf accum",
                self.etof_duck_goose_spec['duck'],
                self.etof_duck_goose_spec['goose'],
                self.xgmd_duck_goose['duck'],
                self.xgmd_duck_goose['goose'],
                np.sum(self.nevt_accum),
                format_thing=["-", "-","-"],
                take_diff=True
            )

        for key, value in self.hf_int_strip.items():
            value.append(time_since_start, [len(data_dict[f"var_hsd_hf_times_{key}"])])
            value.update_plot(np.sum(self.nevt_accum), True)

        return None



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


def port_spectra_unwrap(ttl, spectra_dict, nrm_prm,x_label, nevt=0, y_label = 'counts (norm)',format_thing="-"):
    """
    want to loop through every port and plot the spectra for several different data formats (waveform and hit-found, single-shot and average, raw and FEX)
    this is a funciton to unwrap those dictionaries so the 'for-loop' doesnt need to be made for each plot.
    """

    fig = MultiPlot(nevt, ttl, ncols=4)
    for spectra_items in spectra_dict.items():
        name = spectra_items[0]
        times = spectra_items[1][x_label]
        spectra = spectra_items[1][0]
        plot_i = XYPlot(nevt, name, times, spectra / nrm_prm,
                    xlabel=x_label,
                    ylabel=y_label,
                    formats=format_thing,
)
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
