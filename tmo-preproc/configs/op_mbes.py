from collections import OrderedDict
import importlib
import sys
import os
import numpy as np

sys.path.append('/sdf/home/j/johntw/dev/')
import johntw_utils as jtw


sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
          "..")
          )

gen_cnfg = importlib.import_module('configs.general_config')

from configs.config_utils import fzp_reject_roi

corr = np.load('/sdf/data/lcls/ds/tmo/tmo100827624/results/johntw/run234_gaincorrection_spook.npy').squeeze()
corr = np.concatenate([np.zeros(650), corr, np.zeros(2048-1400)])

#version control
v = 'jtw_95_R2_raw'

#folds
folds_num = 1

PSDSKwargs = {}

opconfig = {
    'keymap': {
        'A': {'key': 'fzp', 
              'method': 'slice', 
              'args': slice(500,1600)},

        'B': {'key': 'var_mbes_raw_times_0', 
              'method': 'hsd_bin', 
              'args': (0, 1.0, 40)},

        'C': {'key': 'fzp',
              'method': 'autocorr',
              'args': {'slice': slice(0, 400), 'size': 2048}},

        'D': {'key': 'var_mbes_raw_times_1', 
              'method': 'hsd_bin', 
              'args': (0, 1.0, 40)},

        'F': {'key': 'itof_raw_0',
             'method': 'hsd_bin',
            'args': (0, 59400, 40)},

        'H': {'key': 'wav8_ip1_cfd_2',
              'method': 'bin',
              'args': (0, 256, 512)},

        'I': {'key': 'gmd'},

        'J': {'key': 'xgmd'}
        },

    'regnames': ['A', 'D', 'I', 'C', 'CtC', 'CtD'],

    'chunk_size': 10
}



filters = [
    {'key': 'dest', 'comp_to': 4},
    # {'key': 'evr_136', 'comp_to': 1},
    # {'key': 'fzp', 'method': 'com', 'comp': 'in_range', 'comp_to': (0,20)},
    # {'key': 'evr_281', 'comp_to': 1},
    fzp_reject_roi((680, 1370), threshold=0.04),
    {'key': 'fzp_r2', 'comp': '>', 'comp_to': 0.95}
    # {'key':'gmd', 'comp': '<', 'comp_to': 0.2},
]

bins = [
    {'key': 'evr_281', 'spec': np.array([-0.5, 0.5, 1.5])},
    {'key': 'fzp', 'method': 'com', 'spec': (700, 1400, 20)},
    # {'key': 'gmd', 'spec': 'quantile', 'args': 5},
    # {'key': 'hf_w', 'spec': 'scantab'},
    # {'key': 'scanvar', 'spec': 'scantab'},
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

    #DO NOT CHANGE THIS KEY NAME!!!
    'scan_var': {
        **gen_cnfg.scan_cnfg
    },

    'fzp': {
        'return_waveform': True,
        'roi': (0, 2048),
        'com': True,
        'gauss_fit': {'return_spec': False},
        'gain': corr,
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
        **gen_cnfg.mbes_waveforms_cnfg
    },

    'mbes_padded': {
        'return_waveform': True,
        'channels': [0, 1],
        'roi': None,
        'integrate': None,
        **gen_cnfg.mbes_padded_cnfg
    },

    'itof_raw': {
        'return_waveform': True,
        'channels': [0],
        'roi': None,
        'integrate': None,
        **gen_cnfg.itof_waveforms_cnfg
    }

})

PS_SRV_NODES = 3
PS_EB_NODES = 3
