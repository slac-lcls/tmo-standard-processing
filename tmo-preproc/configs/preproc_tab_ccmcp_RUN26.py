from collections import OrderedDict
import importlib
import sys
import os

sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
          "..")
          )

gen_cnfg = importlib.import_module('configs.general_config')

batch_size = 100
write_csv = False

verbose = 1

dets = OrderedDict({


    'gmd': {
            'scale':1,
             'break_bool':True,
             'analyzer':'GMD_Analyzer',
             'method_info': ('gmd', 'raw', 'energy')

    },
   
    'xgmd': {
            'scale':1,
             'break_bool':True,
             'analyzer':'GMD_Analyzer',
             'method_info': ('xgmd', 'raw', 'energy')

    },
   
   'ccmd_waveform': {
       'return_waveform': True,
       'channels': [0,1,2],
       'roi': (0, 11880),
       'integrate': None,
       'break_bool': False,
       'hf_cnfg': {'height': 100, 'prominence': 100, 'distance': 10, 'width': (1,40)},
       'invert_waveform': False,
       'analyzer': 'HSD_Analyzer',
       'method_info': 
           ('ccmd_hsd', 'raw', 'waveforms'),
  },
       
   'scan': {
        **gen_cnfg.scan_cnfg
    },

})

