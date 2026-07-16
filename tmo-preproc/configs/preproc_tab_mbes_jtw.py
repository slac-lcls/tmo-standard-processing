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

verbose = 2

corr = np.load('/sdf/data/lcls/ds/tmo/tmo100827624/results/johntw/run234_gaincorrection_spook.npy').squeeze()
corr = np.concatenate([np.zeros(650), corr, np.zeros(2048-1400)])

dets = OrderedDict({
    'gmd': {
        **gen_cnfg.gmd_cnfg
    },
    
    # 'xgmd': {
    #     **gen_cnfg.xgmd_cnfg
    # },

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

    'fzp': {
        'return_waveform': True,
        'roi': (0, 2048),
        'com': True,
        'gauss_fit': {'return_spec': True},
        # 'gain': corr,
        **gen_cnfg.fzp_cnfg
    },

    # 'wav8_ip1': {
    #     'return_waveform': False,
    #     'channels': [0,2],
    #     **gen_cnfg.wav8_ip1_cnfg
    # },

    # 'atm_ip1': {
    #     'return_ATM_rc': True,
    #     'return_all_data': False,
    #     **gen_cnfg.atm_ip1_cnfg
    # },
    
    # 'dest': {
    #     **gen_cnfg.destination_cnfg
    # },

    # 'mbes_raw': {
    #     'return_waveform': True,
    #     'channels': [0, 1],
    #     'roi': None,
    #     'integrate': None,
    #     **gen_cnfg.mbes_waveforms_cnfg
    # },

    # 'mbes_padded': {
    #     'return_waveform': True,
    #     'channels': [0, 1],
    #     'roi': None,
    #     'integrate': None,
    #     **gen_cnfg.mbes_padded_cnfg
    # },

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