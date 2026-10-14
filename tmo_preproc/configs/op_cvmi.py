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

#version control
v = 'jtw_test_goose_thing'

#folds
folds_num = 1

#hyperparameter search stuff
frac_tab = 0

PSDSKwargs = {'max_events':1000}

opconfig = {
    'keymap': {
        # 'A': {'key': 'fzp', 
              
        #       'method': 'slice', 
        #       'args': slice(500,1600)},

        # 'H': {'key': 'wav8_ip1_cfd_2',
        #       'method': 'bin',
        #       'args': (0, 256, 512)},

        # 'I': {'key': 'gmd'},

        # 'J': {'key': 'xgmd'},

        'V': {'key': 'cvmi',
              'method': 'flatten'}
        },

    'regnames': ['V']
}



filters = [
    # {'key': 'dest', 'comp_to': 4},
    # {'key': 'evr_136', 'comp_to': 1},
    # {'key': 'fzp', 'method': 'com', 'comp': 'in_range', 'comp_to': (0,20)},
    # {'key': 'evr_281', 'comp_to': 1},
    # fzp_reject_roi((750, 1430), threshold=0.0001),
    # {'key':'gmd', 'comp': '<', 'comp_to': 0.2},
]

bins = [
    # {'key': 'evr_281', 'spec': np.array([-0.5, 0.5, 1.5])},
    {'key': 'evr_68', 'spec': np.array([-0.5, 0.5, 1.5])},
    # {'key': 'gmd', 'spec': 'quantile', 'args': 5},
    # {'key': 'gmd', 'spec': 'quantile', 'args': 5},
    # {'key': 'hf_w', 'spec': 'scantab'},
    # {'key': 'scanvar', 'spec': 'scantab'},
]

dets = OrderedDict({
    # 'gmd': {
    #     **gen_cnfg.gmd_cnfg
    # },
    
    # 'xgmd': {
    #     **gen_cnfg.xgmd_cnfg
    # },

    'evr': {
        'evrs':[68],
        **gen_cnfg.eventcodes_cnfg
    },

    # # 'welch': {
    # #     'method_info': 'photon_energy_welch',
    # #     **gen_cnfg.EPICS_cnfg
    # # },

    # #DO NOT CHANGE THIS KEY NAME!!!
    # 'scan_var': {
    #     **gen_cnfg.scan_cnfg
    # },

    # 'fzp': {
    #     'return_waveform': True,
    #     'roi': (0, 2048),
    #     'com': False,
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

    'cvmi': {
        'return_image': True,
        'downbin': 4,
        'return_image': True,
        **gen_cnfg.cvmi_cnfg
    },

})

PS_SRV_NODES = 3
PS_EB_NODES = 3
