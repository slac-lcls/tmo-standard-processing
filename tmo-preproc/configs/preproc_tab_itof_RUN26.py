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

   'fzp': {
       'return_waveform': True,
       'roi': (0, 2048),
       'break_bool':False,
       'cc_cnfg': {'margin':200, 'pattern_period':8, 'midpoint':1024},
       'analyzer': 'Piranha_Analyzer',
       'method_info': ('fzp_piranha', 'raw', 'raw')
   },


#    'atm_ip1': {
#        'return_ATM_rc': True,
#        'return_all_data': False,
#        'break_bool': True,
#        'tmo_dest': [('evr', 136)],
#        'ATMcnfg': {'gauss_sgm':25,
#                    'dark_baseline':10,
#                    'roll_rate':0.1,
#                    'min_xgmd':0.0,
#                    'evt_mistime':281,
#                    'evt_IRon':282,
#                    'ROI_IRcutoff':0.05},
#        'analyzer': 'ATMAnalyzer_SMD',
#        'method_info': ('atm_piranha_ip1', 'raw', 'raw')
#    },

   
#   'mbes_waveform': {
#       'return_waveform': True,
#       'channels': [0,1],
#       'roi': (0, 59_400),
#       'integrate': None,
#       'break_bool': False,
#       'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
#       'invert_waveform': True,
#       'analyzer': 'HSD_Analyzer',
#       'method_info': 
#           ('mbes_hsd', 'raw', 'waveforms'),
#  },

    
   'itof_waveform': {
       'return_waveform': True,
       'channels': [0],
       'roi': (0, 59_400),
       'integrate': None,
       'break_bool': False,
       'hf_cnfg': {'height': 70, 'prominence': 50, 'distance': 10},
       'invert_waveform': True,
       'analyzer': 'HSD_Analyzer',
       'method_info': 
           ('itof_hsd', 'raw', 'waveforms'),
  },
       
   'scan': {
        **gen_cnfg.scan_cnfg
    },

})

