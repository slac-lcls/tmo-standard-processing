from collections import OrderedDict
import importlib
import sys
import os
import numpy as np

sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
          "..")
          )

gen_cnfg = importlib.import_module('tmo_preproc.configs.general_config')


mode = 'shmem'  # or 'tab'


dets = OrderedDict({
    'gmd': {
            'scale':1,
             'break_bool':True,
             'analyzer':'GMD_Analyzer',
                         'accumulation_cnfg': {
                            'edges' : [0,0.25,0.01]
                },
            #  'method_info': ('xgmd', 'raw', 'milliJoulesPerPulse')}
             'method_info': ('gmd', 'raw', 'energy')

    },
    
    'xgmd': {
            'scale':1,
             'break_bool':True,
             'analyzer':'GMD_DuckGoose_Analyzer',
            'accumulation_cnfg': {
                    'duck_goose_seq': [
                        [('evr', 136), ('evr', 280)],  # duck
                        [('evr', 136), ('evr', 281)],  # goose
                    ],
            'edges' : [0,0.25,0.01]
                },
            #  'method_info': ('xgmd', 'raw', 'milliJoulesPerPulse')}
             'method_info': ('xgmd', 'raw', 'energy')

    },

    # 'evr': {
    #     'evrs':[280, 281, 282],
    #     **gen_cnfg.eventcodes_cnfg
    # },

    # 'welch': {
    #     'method_info': 'photon_energy_welch',
    #     **gen_cnfg.EPICS_cnfg
    # },

    # 'scan': {
    #     **gen_cnfg.scan_cnfg
    # },

    # 'fzp': {
    #     'return_waveform': True,
    #     'roi': (0, 2048),
    #     'com': True,
    #     **gen_cnfg.fzp_cnfg
    # },

    # 'wav8_ip1': {
    #     'return_waveform': False,
    #     'channels': [0,2],
    #     **gen_cnfg.wav8_ip1_cnfg
    # },

    'atm_ip1': {
        'return_ATM_rc': True,
        'return_all_data': True,
        'accumulation_cnfg' : {
                    'epos_edges':[0,2048,1],
                    'eheight_edges':[0, 1, 0.1],
                    'esnr_edges':[0,10,1]
                        },
        'plotting_cnfg' : {'xgmd_lim':0},
        **gen_cnfg.atm_ip1_cnfg
    },
    
    # 'dest': {
    #     **gen_cnfg.destination_cnfg
    # },
    
    'mrco_padded': {
        'return_waveform': True,
        'channels': [0], #[X for X in np.arange(0,360,22.5).astype(int)],
        'roi': (0, 1485),
        'integrate': None,
        'accumulation_cnfg': {
                'hsd_max_edges':      [0,4096,10],
                'times_edges':        [0,0.25*10**-6,0.001*10**-6],
                'peak_heights_edges': [0,4096,10],
                'duck_goose_seq' :  [[('evr', 136), ('evr', 280)], [('evr', 136), ('evr', 281)]]
                            },
        'plotting_cnfg' : 
            {},
        'break_bool': False,
        'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
        'invert_waveform': False,
        'analyzer': 'HSD_DuckGoose_Analyzer',
        'method_info': 
            ('mrco_hsd', 'raw', 'padded'),
   },



    # 'mrco_padded': {
    #     'return_waveform': True,
    #     'channels': None,
    #     'roi': (0, 10000),
    #     'integrate': None,
    #     'accumulation_cnfg' : {
    #                         'hsd_max_edges':[0,1000,10],
    #                         'times_edges':[0, 2e-6, 8.417508417508416e-10],
    #                         'peak_heights_edges':[0,2048,16]
    #                            },
    #     **gen_cnfg.mrco_padded_cnfg
    # },

    # 'ccm0_raw': {
    #     'return_waveform': True,
    #     'channels': None,
    #     'roi': (0, 10000),
    #     'integrate': None,
    #     **gen_cnfg.ccm0_raw_cnfg
    # },

})

