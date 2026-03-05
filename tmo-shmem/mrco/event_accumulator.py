import config_analysis as cnfg

import numpy as np
from scipy.signal import find_peaks
from collections import OrderedDict
import sys

import copy


from locate_path import locate_import_path

sys.path.append(locate_import_path()) 
from tmo_utils.tmo_ana_tools import FEXpad_peaks2hits, fix_wf_baseline

HSD_BIN = 1.6826923076923078e-10



class EventAccumulator:

    def __init__(
        self,
        hsd_chans,
        hf_edges = np.array([-0.1,4,0.05])*10**-6,  
    ):
        self.hsd_chans = hsd_chans
        
        self.hf_edges = hf_edges

