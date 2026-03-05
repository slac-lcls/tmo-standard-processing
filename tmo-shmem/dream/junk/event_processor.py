import numpy as np
from scipy.signal import find_peaks
from collections import OrderedDict
import sys

import copy


from locate_path import locate_import_path

sys.path.append(locate_import_path())
from tmo_utils.tmo_ana_tools import mrco_peaks2hits, fix_wf_baseline

class EventProcessor:

    def __init__(
        self,
        atm_analyzer,
        size = 16
    ):
        
        self.atm_analyzer = atm_analyzer 
        self.size = size
        self.hsd_edges = np.arange(0,59_400,10)
        self.hsd_bins = 0.5*(self.hsd_edges[0:-1]+self.hsd_edges[1:])
        self.hf_dict = {}
        for det in ['lmcp']:
            det_hf = '{}_hf'.format(det)
            self.hf_dict[det_hf] = {0: {'times': self.hsd_bins, 0 : np.zeros_like(self.hsd_bins)}}
        for det in ['lw','lu','lv']:
            det_hf = '{}_hf'.format(det)
            self.hf_dict[det_hf] = {0: {'times': self.hsd_bins, 0 : np.zeros_like(self.hsd_bins)},
                                    1: {'times': self.hsd_bins, 0 : np.zeros_like(self.hsd_bins)}}




    def process_smd_dict(self, smd_dict,clear_buffer):

        for det in ['lmcp','lw','lu','lv']:
            det_wf = '{}_wf'.format(det)
            det_pad = '{}_pad'.format(det)
            det_hf = '{}_hf'.format(det)
            smd_dict[det_pad] = {}
            smd_dict[det_hf] = {}
            for chan,vals in smd_dict[det_wf].items():
                
                chan_times = vals['times']
                chan_wf = np.array(vals[0],dtype='float')
                
                # pad the waveforms for hit-finding visualization
                smd_dict[det_pad].update( {chan : {'times': chan_times, 0 : np.nan*np.ones_like(chan_times) }})

                # perform the hit-finding
                tpk,_= find_peaks(-(chan_wf-2048.0),height=250,prominence=100)
                smd_dict[det_pad][chan][0][tpk] = chan_wf[tpk]

                self.hf_dict[det_hf][chan][0] += np.histogram(chan_wf,self.hsd_edges)[0]
                 
                 
            smd_dict[det_pad] = OrderedDict(sorted(smd_dict[det_pad].items()))
            smd_dict[det_hf] = self.hf_dict

        for key,val in smd_dict[det_hf].items():
            print(key)
            for key_i,val_i in val.items():
                print(key_i)
                print(val_i)
            # print(val)
        sys.exit()


        smd_dict.update(
            {

            }
        )
        return smd_dict
