from collections import OrderedDict
import importlib
import numpy as np

gen_cnfg = importlib.import_module('tmo_preproc.configs.general_config')

from tmo_preproc.configs.config_utils import fzp_reject_roi

tofs = np.arange(0, 360, 22.5).astype(int)
tof_keys = ['K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'S', 'T', 'U', 'V', 'W', 'X', 'Y', 'Z']

#version control
v = 'mrco_pb_3'

#folds
folds_num = 1

PSDSKwargs = {}

opconfig = {
    'keymap': {
        'A': {'key': 'fzp', 
              'method': 'slice', 
              'args': slice(500,1600)},

        'H': {'key': 'wav8_ip1_cfd_2',
              'method': 'bin',
              'args': (0, 256, 512)},

        'I': {'key': 'gmd'},

        'J': {'key': 'xgmd'},
        "B": {"key": "fzp",
              "method":"lambda",
              "args":lambda x: np.sum(x[1250:1500])
        }

        },

    'regnames': ['A',"B", 'I', 'J', 'AtA', 'AtI', 'AtJ'] + tof_keys + [f'At{tof}' for tof in tof_keys]
}

for tof, tof_key in zip(tofs, tof_keys):
    opconfig['keymap'].update({tof_key: {'key': f'var_mrco_padded_times_{tof}',
                                         'method': 'hsd_bin',
                                         'args': (0, 0.3, 10)}})

filters = [
    # {'key': 'dest', 'comp_to': 4},
    {'key': 'evr_136', 'comp_to': 1},
    {'key': 'gmd', 'comp': '>=', 'comp_to': 0.01},
    {'key': 'gmd', 'comp': '<=', 'comp_to': 0.065},
    # {'key': 'fzp', 'method': 'com', 'comp': 'in_range', 'comp_to': (0,20)},
    # {'key': 'evr_281', 'comp_to': 1},
    # fzp_reject_roi((765, 1420), threshold=0.01),
]

bins = [
    # {'key': 'evr_281', 'spec': np.array([-0.5, 0.5, 1.5])},
    #{'key': 'gmd', 'spec': 'quantile', 'args': 6},
    {'key':"fzp","method":"sum","method_args":slice(1250,1500),
	"spec":np.array([0.03999999999999204, 239.99999999999994, 442.84, 690.68, 1042.32, 1595.82, 2484.2800000000007, 3997.0600000000004, 6563.4800000000005, 11567.22, 87615.31999999999])}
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
        'com': False,
        **gen_cnfg.fzp_cnfg
    },

#    'wav8_ip1': {
#        'return_waveform': False,
#        'channels': [0,2],
#        **gen_cnfg.wav8_ip1_cnfg
#    },

#    'atm_ip1': {
#        'return_ATM_rc': True,
#        'return_all_data': True,
#        **gen_cnfg.atm_ip1_cnfg
#    },
    
    'dest': {
        **gen_cnfg.destination_cnfg
    },

    'mrco_raw': {
        'return_waveform': True,
        'channels': tofs,
        'roi': None,
        'integrate': None,
        **gen_cnfg.mrco_waveforms_cnfg
    },

    'mrco_padded': {
        'return_waveform': True,
        'channels': tofs,
        'roi': None,
        'integrate': None,
        **gen_cnfg.mrco_padded_cnfg
    },

#    'ccm0_raw': {
#        'return_waveform': True,
#        'channels': [0, 1, 2],
#        'roi': None,
#        'integrate': None,
#        **gen_cnfg.ccm0_waveforms_cnfg
#    },

})

PS_SRV_NODES = 3
PS_EB_NODES = 3
