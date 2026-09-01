import numpy as np
import os
import sys

from configs.config_utils import gen_hsd_padding
#General Processing

scan_cnfg = {'padding':-1,
             'break_bool':False,
             'analyzer':'scan_Analyzer'}

gmd_cnfg = {'scale':1,
            'break_bool':True,
            'analyzer':'GMD_Analyzer',
            'padding': -1,
            # 'method_info': ('gmd', 'raw', 'milliJoulesPerPulse'),
            'method_info': ('gmd', 'raw', 'energy'),
            }

xgmd_cnfg = {'scale':1,
             'break_bool':True,
             'analyzer':'GMD_Analyzer',
             'padding': -1,
            #  'method_info': ('xgmd', 'raw', 'milliJoulesPerPulse'),
             'method_info': ('xgmd', 'raw', 'energy'),
            }

eventcodes_cnfg = {'break_bool':True,
                   'analyzer':'Timing_Analyzer',
                   'padding': np.ones(288)*-1,
                   'method_info': ('timing', 'raw', 'eventcodes')}

destination_cnfg = {'analyzer':'Timing_Analyzer',
                    'padding': -1,
                    'method_info': ('timing', 'raw', 'destination')}

EPICS_cnfg = {'break_bool':False,
              'padding':-1,
              'analyzer': 'EPICS_Analyzer'}

#Multiendstation Detectors

fzp_cnfg = {'break_bool':False,
                    'cc_cnfg': {'margin':200, 'pattern_period':8, 'midpoint':1024},
                    'analyzer': 'Piranha_Analyzer',
                    'padding': np.ones(2048)*-1,
                    # 'method_info': ('tmo_fzppiranha', 'raw', 'raw'),
                    'method_info': ('fzp_piranha', 'raw', 'raw'),
                    }

wav8_ip1_cnfg = {'break_bool': True,
                    'analyzer': 'wav8_Analyzer',
                    'padding': np.ones((8, 256))*-1,
                    'method_info': ('laser_wav8_ip1', 'raw', 'raw_all')}

wav8_ip2_cnfg = {'break_bool': True,
                    'analyzer': 'wav8_Analyzer',
                    'padding': np.ones((8, 256))*-1,
                    'method_info': ('laser_wav8_ip2', 'raw', 'raw_all')}

atm_ip1_cnfg = {'break_bool': True,
                    'tmo_dest': [('evr', 136)],
                    'ATMcnfg': {'gauss_sgm':25,
                                'dark_baseline':10,
                                'roll_rate':0.1,
                                'min_xgmd':0.0,
                                'evt_mistime':281,
                                'evt_IRon':282,
                                'ROI_IRcutoff':0.05},
                    'analyzer': 'ATMAnalyzer_SMD',
                    'padding': np.ones(2048)*-1,
                    'method_info': ('atm_piranha_ip1', 'raw', 'raw')
                   }

atm_ip2_cnfg = {'break_bool': True,
                    'tmo_dest': [('evr', 136)],
                    'ATMcnfg': {'gauss_sgm':25,
                                'dark_baseline':10,
                                'roll_rate':0.1,
                                'min_xgmd':0.0,
                                'evt_mistime':281,
                                'evt_IRon':282,
                                'ROI_IRcutoff':0.05},
                    'analyzer': 'ATMAnalyzer_SMD',
                    'padding': np.ones(2048)*-1,
                    'method_info': ('atm_piranha_ip2', 'raw', 'raw')
                   }

#HSDS

#MRCO

mrco_waveforms_cnfg = {'break_bool': False,
                    'hf_cnfg': {'height': 50, 'prominence': 20, 'distance': 10},
                    'invert_waveform': False,
                    'analyzer': 'HSD_Analyzer',
                    'padding': gen_hsd_padding(np.arange(0,360,22.5).astype(int), 59400),
                    # 'padding': gen_hsd_padding(np.arange(0,360,22.5).astype(int), 11880),
                    'method_info': ('mrco_hsd', 'raw', 'waveforms')}

mrco_padded_cnfg = {'break_bool': False,
                    'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
                    'invert_waveform': False,
                    'analyzer': 'HSD_Analyzer',
                    'padding': gen_hsd_padding(np.arange(0,360,22.5).astype(int), 59400),
                    # 'padding': gen_hsd_padding(np.arange(0,360,22.5).astype(int), 11880),
                    'method_info': ('mrco_hsd', 'raw', 'padded')}

ccm0_waveforms_cnfg = {'break_bool': False,
                    'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
                    'invert_waveform': False,
                    'analyzer': 'HSD_Analyzer',
                    'padding': gen_hsd_padding([0,1,2], 11880),
                    'method_info': ('ccm0_hsd', 'raw', 'waveforms')}

#MBES

mbes_waveforms_cnfg = {'break_bool': True,
                    'hf_cnfg': {'height': 50, 'prominence': 100, 'distance': 10, 'width':(1, 40)},
                    'invert_waveform': True,
                    'analyzer': 'HSD_Analyzer',
                    'padding': gen_hsd_padding([0,1], 59400),
                    # 'padding': gen_hsd_padding([0,1], 11880),
                    'method_info': ('mbes_hsd', 'raw', 'waveforms')}

mbes_padded_cnfg = {'break_bool': True,
                    'hf_cnfg': {'height': 50, 'prominence': 100, 'distance': 10, 'width':(1, 40)},
                    'invert_waveform': True,
                    'analyzer': 'HSD_Analyzer',
                    'padding': gen_hsd_padding([0,1], 59400),
                    # 'padding': gen_hsd_padding([0,1], 23760),
                    'method_info': ('mbes_hsd', 'raw', 'padded')}

itof_waveforms_cnfg = {'break_bool': True,
                       'hf_cnfg': {'height': 70, 'prominence': 20, 'distance': 10},
                       'invert_waveform': True,
                       'analyzer': 'HSD_Analyzer',
                       'padding': gen_hsd_padding([0], 59400),
                       'method_info': ('itof_hsd', 'raw', 'waveforms')}

ccmcp_waveforms_cnfg = {
    'break_bool': False,
    'hf_cnfg': {'height': 100, 'prominence': 100, 'distance': 10, 'width': (1,40)},
    'invert_waveform': False,
    'analyzer': 'HSD_Analyzer',
    'padding': gen_hsd_padding([0,1,2], 11880),
    'method_info': ('ccmd_hsd', 'raw', 'waveforms'),
}

#cVMI
cvmi_cnfg = {
    'break_bool': True,
    'analyzer': 'cVMI_Analyzer',
    'padding': np.zeros((1024, 1024)) * -1,
    'method_info': ('tmo_opal1', 'raw', 'image')}


#Imagers

im5k4_cnfg = {'break_bool': False,
              'analyzer': 'Imager_Analyzer',
              'padding': np.zeros((2048, 2048)),
              'method_info': ('im5k4', 'raw', 'value')}

im6k4_cnfg = {'break_bool': False,
              'analyzer': 'Imager_Analyzer',
              'padding': np.zeros((2048, 2048)),
              'method_info': ('im6k4', 'raw', 'value')}

