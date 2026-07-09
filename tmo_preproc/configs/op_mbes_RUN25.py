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

from tmo_preproc.configs.config_utils import fzp_reject_roi

#version control
v = 'mbes_RUN25'

#folds
folds_num = 1

PSDSKwargs = {}

opconfig = {
    'keymap': {
        'A': {'key': 'fzp', 
              'method': 'slice', 
              'args': slice(500,1600)},

        'B': {'key': 'var_mbes_waveforms_times_0', 
              'method': 'hsd_bin', 
              'args': (0, 10_000, 40)},

        'D': {'key': 'var_mbes_waveforms_times_1', 
              'method': 'hsd_bin', 
              'args': (0, 10_000, 40)},

        'F': {'key': 'var_itof_waveforms_times_0',
              'method': 'hsd_bin',
              'args': (0, 4.5, 10)},

        'H': {'key': 'wav8_ip1_cfd_2',
              'method': 'bin',
              'args': (0, 256, 512)},

        'I': {'key': 'gmd'},

        'J': {'key': 'xgmd'}
        },

    'regnames': ['A', 'D', 'AtA', 'AtD']
}



filters = [
    {'key': 'dest', 'comp_to': 4},
    # {'key': 'evr_136', 'comp_to': 1},
    # {'key': 'fzp', 'method': 'com', 'comp': 'in_range', 'comp_to': (0,20)},
    # {'key': 'evr_281', 'comp_to': 1},
    # fzp_reject_roi((800, 1000)),
]

bins = [
    {'key': 'evr_281', 'spec': np.array([-0.5, 0.5, 1.5])},
    # {'key': 'gmd', 'spec': 'quantile', 'args': 5},
    # {'key': 'lxt_ttc_ip1', 'spec': 'scantab'},
    {'key': 'scanvar', 'spec': 'scantab'},
]

dets = OrderedDict({
    'gmd': {
        'method_info': ('xgmd', 'raw', 'milliJoulesPerPulse'),
        **gen_cnfg.gmd_cnfg
    },
    
    'xgmd': {
        'method_info': ('xgmd', 'raw', 'milliJoulesPerPulse'),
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
        'com': False,
        **gen_cnfg.fzp_cnfg
    },

    'wav8_ip1': {
        'return_waveform': False,
        'channels': [0,2],
        **gen_cnfg.wav8_ip1_cnfg
    },

    # 'atm_ip1': {
    #     'return_ATM_rc': True,
    #     'return_all_data': True,
    #     **gen_cnfg.atm_ip1_cnfg
    # },
    
    'dest': {
        **gen_cnfg.destination_cnfg
    },
    
    # 'mrco_waveforms': {
    #     'return_waveform': True,
    #     'channels': np.arange(0, 360, 22.5).astype(int),
    #     'roi': (0, 10000),
    #     'integrate': (2000, 4000),
    #     **gen_cnfg.mrco_waveforms_cnfg
    # },

    # 'mrco_padded': {
    #     'return_waveform': True,
    #     'channels': np.arange(0, 360, 22.5).astype(int),
    #     'roi': (0, 10000),
    #     'integrate': None,
    #     **gen_cnfg.mrco_padded_cnfg
    # },

    # 'ccm0_waveforms': {
    #     'return_waveform': True,
    #     'channels': None,
    #     'roi': (0, 10000),
    #     'integrate': None,
    #     **gen_cnfg.ccm0_waveforms_cnfg
    # },

    'mbes_waveforms': {
        'return_waveform': True,
        'channels': [0, 1],
        'roi': (0, 10000),
        'integrate': None,
        **gen_cnfg.mbes_waveforms_cnfg
    },

    # 'mbes_padded': {
    #     'return_waveform': True,
    #     'channels': [0, 1],
    #     'roi': (0, 10000),
    #     'integrate': None,
    #     **gen_cnfg.mbes_padded_cnfg
    # },

    # 'itof_waveforms': {
    #     'return_waveform': True,
    #     'channels': [0],
    #     'roi': (0, 59400),
    #     'integrate': None,
    #     **gen_cnfg.itof_waveforms_cnfg
    # }

})

PS_SRV_NODES = 3
PS_EB_NODES = 3