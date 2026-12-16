"""
Test config for HSD_DREAM_Analyzer. Same format as the other job configs:
each entry's keys (minus 'analyzer') are the analyzer's __init__ keyword arguments.

Load with:  from dream_test_config import dets
"""

#-------------------------------
#       Import Statements
#-------------------------------

from collections import OrderedDict
import importlib

gen_cnfg = importlib.import_module('tmo_preproc.configs.general_config')

mode = 'shmem'

# how many events to accumulate before sending to publish
events_per_callback = 1


dets = OrderedDict({
    'dream_l': {
        
        **gen_cnfg.dream_l_cnfg, #change to mbes_padded_cnfg if you want to see FEX

        'accumulation_cnfg': {'times_edges': [0, 10e-6, 0.01e-6],
                              'peak_heights_edges': [0, 2048, 10],
                              'tsum_edges': [-10, 10, 0.1],      # ns, relative to tsum_avg_*
                              'diff_edges': [-160, 160, 1],     # ns
                              'n_edges': [-0.5, 17, 1],         # hits per shot (bin centres 0..16)
                              'y_edges': [-70, 70, 1],          # mm, detector axes (rMCP = 62)
                              'z_edges': [-70, 70, 1],
                              'tof_edges': [0, 10e-6, 50e-9],   # s, hit time
                              'r_edges': [0, 70, 0.5],          # mm, radius on the detector
                              'm_edges': [-0.5, 10.5, 1]},      # sorter method code
        'return_waveform': True,
    },
})