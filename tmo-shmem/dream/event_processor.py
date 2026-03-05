import numpy as np
from scipy.signal import find_peaks
from collections import OrderedDict
import sys

import os
import copy

# Add repo root to path for tmo_utils imports
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))
from tmo_utils.tmo_ana_tools import mrco_peaks2hits, fix_wf_baseline


class EventProcessor:

    def __init__(
        self,
        atm_analyzer,
        dest=4,
        hsd_slct=[0, 1],
        t0_list={key: 0 for key in [0, 1]},
        wf_threshold_q=False,
        wf_threshold=-3,
        hist_times=np.linspace(0, 10, 100),
        tof_roi=(0, 10),
        tmo_dest=4,
        height_fex_pk_fnd=10,
        prominence_fex_pk_fnd=130 * 16,
        amplitude_bins=np.arange(0, (1 << 15) + 1, 1 << 6),
        tof_int_roi=(0, 10),
        hsd_times=np.linspace(0, 10, 100),
        hist_count_bin=np.arange(0, 25),
        size=16,
        hsd_bin_len_dict = {0:59_400*2,1:59_400*2}
    ):

        self.dest = dest

        self.atm_analyzer = atm_analyzer

        self.hsd_slct = hsd_slct
        self.t0_list = t0_list
        self.tof_int_roi = tof_int_roi

        self.wf_threshold_q = wf_threshold_q
        self.wf_threshold = wf_threshold
        self.hist_times = hist_times
        self.tof_roi = tof_roi

        self.tmo_dest = tmo_dest

        self.height_fex_pk_fnd = height_fex_pk_fnd
        self.prominence_fex_pk_fnd = prominence_fex_pk_fnd

        self.amplitude_bins = amplitude_bins

        self.hsd_times = hsd_times

        self.bins = 0.5 * (self.hist_times[:-1] + self.hist_times[:-1])
        self.hist_count_bin = hist_count_bin
        self.size = size
        
        self.hsd_bin_len_dict = hsd_bin_len_dict

        HSD_BIN = 1.6826923076923078e-10

        self.wf_duck_goose = {
            key: 
                {
                    hsd_num: {
                        'times': np.arange(0, self.hsd_bin_len_dict[hsd_num]) * HSD_BIN,
                        0: np.zeros(self.hsd_bin_len_dict[hsd_num])
                    }
                    for hsd_num in self.hsd_slct
                }
            
            for key in ['duck', 'goose','unknown']
        }

        self.hf_duck_goose = {
            key: 
                {
                    hsd_num: {
                        'times': self.bins,
                        0: np.zeros(len(self.bins))
                    }
                    for hsd_num in self.hsd_slct
                }
            
            for key in ['duck', 'goose','unknown']
        }


        self.gmd_duck_goose  = {'duck': 0, 'goose': 0,'unknown': 0}
        self.xgmd_duck_goose = {'duck': 0, 'goose': 0,'unknown': 0}

        self.scan_pt = np.array([])
        self.scan_yield = {'duck':[],'goose':[],'unknown':[]}
        self.scan_gmd = {'duck':[],'goose':[],'unknown':[]}

        hsd_amp_bin = np.arange(0,2048,10)
        hsd_amp_hist = np.zeros(len(hsd_amp_bin))
        

    def process_smd_dict(self, smd_dict, clear_buffer):
        """ "'
        ~ hsd_waveforms' currently has all the hsd-channels, so we want to select and process only those in 'hsd_slct'
        ~ want to convert the 'times' axis to microseconds
        ~ and make it an orderd dictionary.
        """

        # event code logic into the dictionary for single shot processing
        smd_dict.update({
            "xrays_on": smd_dict["dest"] == self.tmo_dest,
            "duck_q":  smd_dict["evr"][282] & smd_dict["evr"][280],
            "goose_q": smd_dict["evr"][282] & smd_dict["evr"][281],
            })

        print(f"duck: {smd_dict['duck_q']}, goose: {smd_dict['goose_q']}")
        for key, value in smd_dict["hsd_waveforms"].items():
            # fix the baseline
            #smd_dict['hsd_waveforms'][key][0] = -fix_wf_baseline(np.array(value[0],dtype=float),bgfrom=0)
            smd_dict['hsd_waveforms'][key][0] = -(smd_dict['hsd_waveforms'][key][0]-16384.0)/16
            if self.wf_threshold_q:
                # apply a threshold to the data
                wf_thing = np.array(smd_dict["hsd_waveforms"][key][0])
                indices = wf_thing > self.wf_threshold
                wf_thing[indices] = 0
                smd_dict["hsd_waveforms"][key][0] = wf_thing


        # subtract off the t0 value for each hsd channel ~ makes defining uniform ROIs easier
        for key in self.hsd_slct:
            smd_dict["hsd_waveforms"][key]["times"] = (
                smd_dict["hsd_waveforms"][key]["times"] - self.t0_list[key] * 10**-6
            )

        hf_fex_hist_dict = (
            {}
        )  # preallocate the single shot histograms from the fex hit found data
        hf_fex_pks_counts_dict = {}  # preallocate the yields from the hit found data
        peak_heights_hist = (
            {}
        )  # preallocate the yields amplitudes from the hit found data
        peak_wf_pad = (
            {}
        )  # preallocate a dictionary for superposing the hits found onto the waveforms

       

        smd_dict["hsd_waveforms"] = OrderedDict(
            sorted(
                {
                    k: {
                        **v,
                        "times": v["times"],
                        # Slice times and the corresponding data in waveforms
                        0: v[0][
                            np.searchsorted(
                                v["times"], self.tof_roi[0] * 10**-6, side="left"
                            ) : np.searchsorted(
                                v["times"], self.tof_roi[1] * 10**-6, side="right"
                            )
                        ],
                        "times": v["times"][
                            np.searchsorted(
                                v["times"], self.tof_roi[0] * 10**-6, side="left"
                            ) : np.searchsorted(
                                v["times"], self.tof_roi[1] * 10**-6, side="right"
                            )
                        ]
                        * 10**6,
                    }
                    for k, v in smd_dict["hsd_waveforms"].items()
                    if k in self.hsd_slct
                }.items()
            )
        )

         # operations on hsd-FEX ~ looping over each items 
        for key in self.hsd_slct:
            peak_heights_hist[key] = np.zeros(len(self.amplitude_bins) - 1)
            hsd_ts = np.array(smd_dict["hsd_waveforms"][key]["times"])
            peak_wf_pad_ts = np.nan * np.ones(len(hsd_ts))
                # tpk,_= find_peaks(-(chan_wf-2048.0),height=250,prominence=100)
            tpk,_= find_peaks(smd_dict["hsd_waveforms"][key][0],height=50,prominence=50)
            
            heights  = np.zeros_like(tpk)
            hit_hist, _ = np.histogram(hsd_ts[tpk], bins=self.hist_times)

            hf_fex_pks_counts_dict[key] = len(tpk)

            peak_wf_pad_ts[tpk] = smd_dict["hsd_waveforms"][key][0][tpk]

            # Update dictionary
            hf_fex_hist_dict[key] = {"times": self.bins, 0: hit_hist}

            peak_wf_pad[key] = {"times": hsd_ts, 0: peak_wf_pad_ts}

            # peak heights distribution histogram
            for ph in heights:
                bin_index = np.digitize(ph, self.amplitude_bins) - 1
                if bin_index >= 0 and bin_index < len(self.amplitude_bins):
                    peak_heights_hist[key][bin_index] += 1

        # Process each waveform entry in smd_dict['hsd_waveforms'] ~ reducing the total waveform to the hit-found edges

        # operations on hsd-WAVEFORMS looping over each items
        wf_int_dict = {}
        for key, value in smd_dict[
            "hsd_waveforms"
        ].items():  # truncate the waveforms for plotting speed
            pt0 = np.argmin(np.abs(value["times"] - self.tof_int_roi[0]))
            pt1 = np.argmin(np.abs(value["times"] - self.tof_int_roi[1]))
            wf = value[0][pt0:pt1]
            wf_int_dict[key] = np.sum(wf)

        counts_roi_dict = {}
        counts_roi_dict_hist = {}
        for (
            key,
            value,
        ) in (
            hf_fex_hist_dict.items()
        ):  # get the yield for a certain ROI of the hit-found spectrum
            pt0 = np.argmin(np.abs(value["times"] - self.tof_int_roi[0]))
            pt1 = np.argmin(np.abs(value["times"] - self.tof_int_roi[1]))
            counts_roi = np.sum(value[0][pt0:pt1])

            counts_roi_dict[key] = counts_roi
            counts_roi_hist = np.histogram(counts_roi, self.hist_count_bin)[0]
            counts_roi_dict_hist[key] = counts_roi_hist

        # Combine eToF spectrum into the duck and goose

        if clear_buffer:
            for evt_key in ['duck','goose']:
                for key in self.hsd_slct:    
                    # self.wf_duck_goose[evt_key][key][0] = np.zeros_like(smd_dict['hsd_waveforms'][key][0])
                    self.hf_duck_goose[evt_key][key][0] = np.zeros_like(hf_fex_hist_dict[key][0])

                self.xgmd_duck_goose[evt_key] = 0
                self.gmd_duck_goose[evt_key] = 0

                self.scan_yield[evt_key] = np.zeros_like(self.scan_pt)
                self.scan_gmd[evt_key] = np.zeros_like(self.scan_pt)


        if smd_dict["duck_q"]: 
            evt_key = 'duck'
        elif smd_dict["goose_q"]: 
            evt_key = 'goose'
        else:
            evt_key = 'unknown'


        for key in self.hsd_slct:
            # self.wf_duck_goose[evt_key][key][0] += smd_dict['hsd_waveforms'][key][0]
            self.hf_duck_goose[evt_key][key][0] += hf_fex_hist_dict[key][0]

        self.xgmd_duck_goose[evt_key]+= smd_dict['xgmd_energy']
        self.gmd_duck_goose[evt_key]+= smd_dict['gmd_energy']

        if not np.isin(smd_dict['scan_var'],self.scan_pt):
            self.scan_pt = np.append(self.scan_pt,smd_dict['scan_var'])
            for key in ['duck','goose','unknown']:
                self.scan_yield[key] = np.append(self.scan_yield[key],0)
                self.scan_gmd[key] = np.append(self.scan_gmd[key],0)

        scan_val_pt = np.where(self.scan_pt==smd_dict['scan_var'])[0]
        self.scan_yield[evt_key][scan_val_pt]+=counts_roi_dict[0]
        self.scan_gmd[evt_key][scan_val_pt]+=smd_dict['gmd_energy']
        
        rank_hist = np.histogram(smd_dict["rank"], np.arange(0, self.size))[0]

   


        smd_dict.update(
            {
                "hsd_waveforms_int": OrderedDict(sorted(wf_int_dict.items())),
                "hsd_fex_pks_hist": OrderedDict(sorted(hf_fex_hist_dict.items())),
                "peak_heights_hist": OrderedDict(sorted(peak_heights_hist.items())),
                "hsd_fex_pks_counts_roi": OrderedDict(sorted(counts_roi_dict.items())),
                "hsd_fex_pks_counts_hist": OrderedDict(
                    sorted(counts_roi_dict_hist.items())
                ),
                "wf_duck_goose" : OrderedDict(sorted(self.wf_duck_goose.items())),
                "hf_duck_goose" : OrderedDict(sorted(self.hf_duck_goose.items())),
                "xgmd_duck_goose" : OrderedDict(sorted(self.xgmd_duck_goose.items())),
                "gmd_duck_goose" : OrderedDict(sorted(self.gmd_duck_goose.items())),
                "rank_hist": rank_hist,
                "peak_wf_pad": OrderedDict(sorted(peak_wf_pad.items())),
                "scan_pt" : self.scan_pt,
                "scan_gmd": self.scan_gmd,
                "scan_yield" : self.scan_yield
            }
        )
        return smd_dict
