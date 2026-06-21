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

verbose = False

dets = OrderedDict({


   'gmd': {
           'scale':1,
            'break_bool':True,
            'analyzer':'GMD_Analyzer',
                        'accumulation_cnfg': {
                           'edges' : [0,0.05,0.001]
               },
            'method_info': ('gmd', 'raw', 'milliJoulesPerPulse')

   },
   
   'xgmd': {
           'scale':1,
            'break_bool':True,
            'analyzer':'GMD_DuckGoose_Analyzer',
           'accumulation_cnfg': {
                   'duck_goose_seq': [
                       [('dest', 4), ('evr', 280)],  # duck
                       [('dest', 4), ('evr', 281)],  # goose
                   ],
           'edges' : [0,0.05,0.001]
               },
            'method_info': ('xgmd', 'raw', 'milliJoulesPerPulse')

   },

   'fzp': {
       'return_waveform': True,
       'roi': (600, 1400),
       'accumulation_cnfg': {},
       'plotting_cnfg': {
       'avg_N': 3,
   },
       'break_bool':False,
       'cc_cnfg': {'margin':200, 'pattern_period':8, 'midpoint':1024},
       'analyzer': 'Piranha_Analyzer',
       'method_info': ('tmo_fzppiranha', 'raw', 'raw')
   },


   'atm_ip1': {
       'return_ATM_rc': True,
       'return_all_data': True,
       'accumulation_cnfg' : {
                   'epos_edges':[0,2048,1],
                   'eheight_edges':[0, 0.5, 0.01],
                   'esnr_edges':[0,5,0.25],
                   'xgmd_edges':[0,0.05,0.001],

                       },
       'plotting_cnfg' : {'xgmd_lim':0},
       'break_bool': True,
       'tmo_dest': [('evr', 136)],
       'ATMcnfg': {'gauss_sgm':25,
                   'dark_baseline':10,
                   'roll_rate':0.1,
                   'min_xgmd':0.0,
                   'evt_mistime':281,
                   'evt_IRon':282,
                   'ROI_IRcutoff':0.05},
       'analyzer': 'ATMAnalyzer_SMD',
       'method_info': ('atm_piranha_ip1', 'raw', 'raw')
   },

   
   'mbes_waveform': {
       'return_waveform': True,
       'channels': [0,1],
       'roi': (0, 5485),
       'integrate': None,
       'accumulation_cnfg': {
               'hsd_max_edges':      [0,4096,10],
               'times_edges':        [0,2*10**-6,0.001*10**-6],
               'peak_heights_edges': [0,4096,10],
               'xgmd_edges' :        [0,0.05,0.001],
               'duck_goose_seq' :  [[('evr', 136), ('evr', 280)], # duck sequence
                                    [('evr', 136), ('evr', 281)]] # goose sequence
                           },
       'plotting_cnfg' : 
           {},
       'break_bool': False,
       'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
       'invert_waveform': True,
       'analyzer': 'HSD_DuckGoose_Analyzer',
       'method_info': 
           ('mbes_hsd', 'raw', 'waveform'),
  },

    
   'itof_waveform': {
       'return_waveform': True,
       'channels': [0,1],
       'roi': (0, 5485),
       'integrate': None,
       'accumulation_cnfg': {
               'hsd_max_edges':      [0,4096,10],
               'times_edges':        [0,2*10**-6,0.001*10**-6],
               'peak_heights_edges': [0,4096,10],
               'xgmd_edges' :        [0,0.05,0.001],
               'duck_goose_seq' :  [[('evr', 136), ('evr', 280)], # duck sequence
                                    [('evr', 136), ('evr', 281)]] # goose sequence
                           },
       'plotting_cnfg' : 
           {},
       'break_bool': False,
       'hf_cnfg': {'height': 70, 'prominence': 50, 'distance': 10},
       'invert_waveform': True,
       'analyzer': 'HSD_DuckGoose_Analyzer',
       'method_info': 
           ('itof_hsd', 'raw', 'waveform'),
  },
       

})

