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

gen_cnfg = importlib.import_module('configs.general_config')

#version control
v = 'jtw'

#folds
folds_num = 1

PSDSKwargs = {}

opconfig = {
    'keymap': {
        'A': ('fzp', None),
        'B': ('var_mbes_padded_times_0', (0, 5000, 1, 'hsd')),
        'D': ('var_mbes_padded_times_1', (0, 5000, 1, 'hsd')),
        'S': ('var_mrco_padded_times_180', (0, 10000, 1, 'hsd')),
        'H': ('wav8_ip1_cfd_2', (0,256,512)),
        'I': ('gmd', None),
        'J': ('xgmd', None)
        },
    'regnames': ['S', 'StS', 'I', 'J']
}

filters = [
    # ('dest', 'value', '=', 4),
    ('evr_136', 'value', '=', 1),
    # ('evr_281', 'value', '=', 0),
    # ('var_mbes_padded_times_1', 'mean', '=', 1),
    # ('fzp', 'com', 'in_range', (0, 20))
]

bins = [
    # ('gmd', 'value', (0,10,10)),
    # ('xgmd', 'value', (0,10,10)),
    # ('fzp', 'com', (1100, 1200, 100))
    # ('evr_281', 'value', np.array([-0.5, 0.5, 1.5]))
]

dets = OrderedDict({
    'gmd': {
        **gen_cnfg.gmd_cnfg
    },
    
    'xgmd': {
        **gen_cnfg.xgmd_cnfg
    },

    'evr': {
        'evrs':[136, 280, 281, 282],
        **gen_cnfg.eventcodes_cnfg
    },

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

    # 'atm_ip1': {
    #     'return_ATM_rc': True,
    #     'return_all_data': True,
    #     **gen_cnfg.atm_ip1_cnfg
    # },
    
    # 'dest': {
    #     **gen_cnfg.destination_cnfg
    # },
    
    'mrco_raw': {
        'return_waveform': True,
        'channels': np.arange(0, 360, 22.5).astype(int),
        'roi': (0, 10000),
        'integrate': (2000, 4000),
        **gen_cnfg.mrco_raw_cnfg
    },

    'mrco_padded': {
        'return_waveform': True,
        'channels': np.arange(0, 360, 22.5).astype(int),
        'roi': (0, 10000),
        'integrate': None,
        **gen_cnfg.mrco_padded_cnfg
    },

    # 'ccm0_raw': {
    #     'return_waveform': True,
    #     'channels': None,
    #     'roi': (0, 10000),
    #     'integrate': None,
    #     **gen_cnfg.ccm0_raw_cnfg
    # },

    # 'mbes_raw': {
    #     'return_waveform': True,
    #     'channels': [1],
    #     'roi': (0, 10000),
    #     'integrate': None,
    #     **gen_cnfg.mbes_raw_cnfg
    # },

    # 'mbes_padded': {
    #     'return_waveform': True,
    #     'channels': [0, 1],
    #     'roi': (0, 10000),
    #     'integrate': None,
    #     **gen_cnfg.mbes_padded_cnfg
    # },

})

PS_SRV_NODES = 3
PS_EB_NODES = 3