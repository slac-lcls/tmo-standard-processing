from collections import OrderedDict
import importlib
import sys
import os

sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
          "..")
          )

gen_cnfg = importlib.import_module('tmo_preproc.configs.general_config')


mode = 'shmem'
events_per_callback = 1
batch_size = 1
write_csv = False

verbose = 1

dets = OrderedDict({

    'itof_waveforms': {
        **gen_cnfg.itof_waveforms_cnfg,
        'channels': [0],
        'return_waveform': True,
        # 'roi': (0, np.inf),
        'integrate': None,
        'accumulation_cnfg': {
                'hsd_max_edges':      [0,4096,10],
                'times_edges':        [0,20*10**-6,0.001*10**-6],
                'peak_heights_edges': [0,4096,10],
                            },
        'plotting_cnfg' : 
            {},
        'analyzer': 'HSD_Analyzer',
   },
        


})

