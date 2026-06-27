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

    'evr': {
        'evrs':[136,280, 281, 282],
        **gen_cnfg.eventcodes_cnfg
    },

    'gmd': {
            'scale':1,
             'break_bool':False,
             'analyzer':'GMD_Analyzer',
             'method_info': ('gmd', 'raw', 'energy')

    },
   
    'xgmd': {
            'scale':1,
             'break_bool':False,
             'analyzer':'GMD_Analyzer',
             'method_info': ('xgmd', 'raw', 'energy')

    },
       
   'scan': {
        **gen_cnfg.scan_cnfg
    },

    'im5k4': {
        'return_image': True,
        'integrate': None,
        'downbin': 8,
        **gen_cnfg.im5k4_cnfg
    }

})

