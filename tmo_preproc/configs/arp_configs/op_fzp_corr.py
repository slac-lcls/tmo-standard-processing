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
v = 'fzp_corr'

#folds
folds_num = 1

PSDSKwargs = {}

opconfig = {
    'keymap': {
        'A': {'key': 'fzp', 
              'method': 'slice', 
              'args': slice(500,1600)},

        'I': {'key': 'gmd'},

        'J': {'key': 'xgmd'}
        },

    'regnames': ['A', 'I', 'AtA', 'AtI']
}



filters = [
    # {'key': 'dest', 'comp_to': 4},
    {'key': 'evr_136', 'comp_to': 1},
    # {'key': 'evr_281', 'comp_to': 0},
    # {'key': 'evr_281', 'comp_to': 1},
    fzp_reject_roi((750, 1430), 0.001),
]

bins = [
    # {'key': 'evr_281', 'spec': np.array([-0.5, 0.5, 1.5])},
    # {'key': 'gmd', 'spec': 'quantile', 'args': 5},
    {'key': 'hf_w', 'spec': 'scantab'},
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
        'com': False,
        **gen_cnfg.fzp_cnfg
    },
    
    'dest': {
        **gen_cnfg.destination_cnfg
    },

})

PS_SRV_NODES = 3
PS_EB_NODES = 3