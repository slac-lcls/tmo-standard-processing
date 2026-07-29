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

    'scan': {
        **gen_cnfg.scan_cnfg
    },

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
    #     'return_all_data': False,
    #     **gen_cnfg.atm_ip1_cnfg
    # },
    
    # 'dest': {
    #     **gen_cnfg.destination_cnfg
    # },

    # 'mrco_raw': {
    #     'return_waveform': True,
    #     'channels': None,
    #     'roi': None,
    #     'integrate': (2000, 4000),
    #     **gen_cnfg.mrco_waveforms_cnfg
    # },

    # 'mrco_padded': {
    #     'return_waveform': True,
    #     'channels': None,
    #     'roi': None,
    #     'integrate': None,
    #     **gen_cnfg.mrco_padded_cnfg
    # },

    # 'ccm0_raw': {
    #     'return_waveform': True,
    #     'channels': None,
    #     'roi': None,
    #     'integrate': None,
    #     **gen_cnfg.ccm0_waveforms_cnfg
    # },

    'mrco_padded': {
            'sf_config': {'streakfinder': 'StreakRiver', 'spline': np.load('/sdf/data/lcls/ds/tmo/tmo101582226/results/streaking_results/run[114 115 116 117 118]_mrco_spline.npy', allow_pickle=True),
                          'pspec': [5, 8, 200], 'pROI': (5.915, 6.222), 'R': -450, 'rej_tofs': [67,90,270], 'hsd_ROI': (0, 1200, 1),  
                          't0_path': '/sdf/home/j/johntw/t0s_bs.h5', 'alpha_path': '/sdf/home/j/johntw/MRCO_calibration_data.h5'},
            'return_waveform': True,
            'channels': None,
            'roi': None,
            'integrate': None,
            **gen_cnfg.mrco_padded_cnfg,
            'analyzer': 'MRCO_Streakfinder_Analyzer',
        },

})

PS_SRV_NODES = 3
PS_EB_NODES = 3
