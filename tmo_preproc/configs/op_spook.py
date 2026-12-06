from collections import OrderedDict
import importlib
import numpy as np

gen_cnfg = importlib.import_module('tmo_preproc.configs.general_config')

from tmo_preproc.config_utils import fzp_reject_roi

#version control
v = 'mbes_spook'

#folds
folds_num = 1

frac_tab = 25

PSDSKwargs = {}

opconfig = {
    'keymap': {
        'A': {'key': 'fzp', 
              'method': 'slice', 
              'args': slice(500,1600)},

        'B': {'key': 'var_mbes_raw_times_0', 
              'method': 'hsd_bin', 
              'args': (2.5, 6.0, 100)},

        'D': {'key': 'var_mbes_raw_times_1', 
              'method': 'hsd_bin', 
              'args': (2.5, 6.0, 100)},

        'F': {'key': 'var_itof_raw_times_0',
              'method': 'hsd_bin',
              'args': (0, 4.5, 100)},

        'H': {'key': 'wav8_ip1_cfd_2',
              'method': 'bin',
              'args': (0, 256, 512)},

        'I': {'key': 'gmd'},

        'J': {'key': 'xgmd'}
        },

    'regnames': ['A', 'D', 'I', 'AtA', 'AtD', 'AtI']
}

filters = [
    # {'key': 'dest', 'comp_to': 4},
    {'key': 'evr_136', 'comp_to': 1},
    # {'key': 'evr_281', 'comp_to': 0},
    # {'key': 'evr_281', 'comp_to': 1},
    # fzp_reject_roi((750, 1430), 0.001),
]

bins = [
    {'key': 'evr_281', 'spec': np.array([-0.5, 0.5, 1.5])},
    # {'key': 'gmd', 'spec': 'quantile', 'args': 5},
    # {'key': 'hf_w', 'spec': 'scantab'},
    # {'key': 'scanvar', 'spec': 'scantab'},
]

dets = OrderedDict({
    'gmd': {
        **gen_cnfg.gmd_cnfg,
        'method_info': ('gmd', 'raw', 'energy'),
    },
    
    'xgmd': {
        **gen_cnfg.xgmd_cnfg,
        'method_info': ('xgmd', 'raw', 'energy'),
    },

    'evr': {
        'evrs':[136, 280, 281, 282],
        **gen_cnfg.eventcodes_cnfg
    },

    # 'welch': {
    #     'method_info': 'photon_energy_welch',
    #     **gen_cnfg.EPICS_cnfg
    # },

    #DO NOT CHANGE THIS KEY NAME!!!
    'scan_var': {
        **gen_cnfg.scan_cnfg
    },

    'fzp': {
        'return_waveform': True,
        'roi': (0, 2048),
        'com': False,
        **gen_cnfg.fzp_cnfg
    },

    'wav8_ip1': {
        'return_waveform': False,
        'channels': [0,2],
        **gen_cnfg.wav8_ip1_cnfg
    },

    'atm_ip1': {
        'return_ATM_rc': True,
        'return_all_data': True,
        **gen_cnfg.atm_ip1_cnfg
    },
    
    'dest': {
        **gen_cnfg.destination_cnfg
    },

    'mbes_raw': {
        'return_waveform': True,
        'channels': [0, 1],
        'roi': None,
        'integrate': None,
        **gen_cnfg.mbes_waveforms_cnfg,
        'padding': gen_hsd_padding([0,1], 59400),
        'hf_cnfg': [{'height': 30, 'prominence': 30, 'distance': 5, 'width':(1, 40)},
                   {'height': 50, 'prominence': 100, 'distance': 10, 'width':(1, 40)}],
    },


})

PS_SRV_NODES = 3
PS_EB_NODES = 3