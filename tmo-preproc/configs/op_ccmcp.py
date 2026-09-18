from collections import OrderedDict
import importlib
import sys
import os
import numpy as np

from configs.config_utils import gen_hsd_padding


sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
          "..")
          )

gen_cnfg = importlib.import_module('configs.general_config')

from configs.config_utils import fzp_reject_roi

tofs = [0,1,2]
tof_keys = ['K', 'L', 'M']

#version control
v = 'cov'

#folds
folds_num = 1

PSDSKwargs = {}

opconfig = {
    'keymap': {

        'I': {'key': 'gmd'},

        'J': {'key': 'xgmd'}
        },

    'regnames': ['I', 'J', 'ItI', 'JtJ'] + tof_keys + [f'It{tof}' for tof in tof_keys] + [f'Jt{tof}' for tof in tof_keys] + [f'{tof_keys[i]}t{tof_keys[len(tof_keys)-1-j]}' for i in range(len(tof_keys)) for j in range(len(tof_keys)-i)]
}

for tof, tof_key in zip(tofs, tof_keys):
    opconfig['keymap'].update({tof_key: {'key': f'var_ccmcp_waveforms_times_{tof}',
                                         'method': 'hsd_bin',
                                         'args': (0, 10_000, 40)}})



filters = [
    # {'key': 'dest', 'comp_to': 4},
    {'key': 'evr_136', 'comp_to': 1},
    # {'key': 'fzp', 'method': 'com', 'comp': 'in_range', 'comp_to': (0,20)},
    # {'key': 'evr_281', 'comp_to': 1},
    # fzp_reject_roi((800, 1000)),
]

bins = [
    # {'key': 'evr_281', 'spec': np.array([-0.5, 0.5, 1.5])},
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
    # 'scan_var': {
    #     **gen_cnfg.scan_cnfg
    # },

   'ccmcp_waveforms': {
       'return_waveform': True,
       'channels': [0,1,2],
       'roi': (0, 11880),
        'padding': gen_hsd_padding([0,1,2], 11880),
       'integrate': None,
       'break_bool': False,
       'hf_cnfg': {'height': 100, 'prominence': 100, 'distance': 10, 'width': (1,40)},
       'invert_waveform': False,
       'analyzer': 'HSD_Analyzer',
       'method_info': 
           ('ccmd_hsd', 'raw', 'waveforms'),
  },
    

})

PS_SRV_NODES = 3
PS_EB_NODES = 3