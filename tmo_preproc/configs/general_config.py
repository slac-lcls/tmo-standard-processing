# 
# 
# 
#  ██████╗ ███████╗███╗   ██╗███████╗██████╗  █████╗ ██╗          ██████╗ ██████╗ ███╗   ██╗███████╗██╗ ██████╗ 
# ██╔════╝ ██╔════╝████╗  ██║██╔════╝██╔══██╗██╔══██╗██║         ██╔════╝██╔═══██╗████╗  ██║██╔════╝██║██╔════╝ 
# ██║  ███╗█████╗  ██╔██╗ ██║█████╗  ██████╔╝███████║██║         ██║     ██║   ██║██╔██╗ ██║█████╗  ██║██║  ███╗
# ██║   ██║██╔══╝  ██║╚██╗██║██╔══╝  ██╔══██╗██╔══██║██║         ██║     ██║   ██║██║╚██╗██║██╔══╝  ██║██║   ██║
# ╚██████╔╝███████╗██║ ╚████║███████╗██║  ██║██║  ██║███████╗    ╚██████╗╚██████╔╝██║ ╚████║██║     ██║╚██████╔╝
#  ╚═════╝ ╚══════╝╚═╝  ╚═══╝╚══════╝╚═╝  ╚═╝╚═╝  ╚═╝╚══════╝     ╚═════╝ ╚═════╝ ╚═╝  ╚═══╝╚═╝     ╚═╝ ╚═════╝ 
# 
# This file is mainly used by the TMO team to designate detector configurations and other important information for the preprocessing
# Within this file are "cnfg" dictionaries that contain information about the detectors that should not change across our three types of processing
# Most of this stuff shouldn't need to be touched, with exception of the hit finding parameters for your releveant detector.
# More information on everything can be found in the tmo preprocessing documentation:
# docs.google.com/document/d/1Ty1YtJac5oPWgrbKg4IphF8r4J4mgb3eygWby-M6Zjk/edit?tab=t.9pd0s57rduqf
# Please reach out if anything is unclear








#-------------------------------
#       Import Statements
#-------------------------------
import numpy as np

from tmo_preproc.configs.config_utils import gen_hsd_padding







#------------------------------------
#       Endstation Independent
#------------------------------------

#Configuration for the scan variables
scan_cnfg = {'padding':-1,
             'break_bool':False,
             'analyzer':'scan_Analyzer'}


#Config for the BLD
#Superconducting beam uses the ('gmd', 'raw', 'milliJoulesPerPulse') detector configuration while NC uses ('gmd', 'raw', 'energy')
#As of writing this comment, only the normal conducting beam has the full BLD in it
gmd_cnfg = {'scale':1,
            'break_bool':True,
            'analyzer':'BLD_Analyzer',
            'padding': -1,
            'method_info': ('gmd', 'raw', 'milliJoulesPerPulse'),
            # 'method_info': ('gmd', 'raw', 'energy'),
            }

xgmd_cnfg = {'scale':1,
             'break_bool':True,
             'analyzer':'BLD_Analyzer',
             'padding': -1,
             'method_info': ('xgmd', 'raw', 'milliJoulesPerPulse'),
            #  'method_info': ('xgmd', 'raw', 'energy'),
            }


#configrations to print out all of the ebeam configurations
ebeam_dtrs = ['ebeamCharge', 'ebeamDumpCharge', 'ebeamEnergyBC1', 'ebeamEnergyBC2', 'ebeamL3Energy', 'ebeamLTU250', 'ebeamLTU450', 'ebeamLTUAngY', 'ebeamLTUPosX', 'ebeamLTUPosY', 'ebeamLUTAngX', 'ebeamPhotonEnergy', 'ebeamPkCurrBC1', 'ebeamPkCurrBC2', 'ebeamUndAngX', 'ebeamUndAngY', 'ebeamUndPosX', 'ebeamUndPosY', 'ebeamXTCAVAmpl', 'ebeamXTCAVPhase']
ebeam_configs = {
    nm : {'scale': 1, 
          'break_bool':True, 
          'analyzer':'BLD_Analyzer', 
          'padding':-1, 
          'method_info': met} 
          for nm, met in zip([dtr[5:] for dtr in ebeam_dtrs], [('ebeam', 'raw', dtr) for dtr in ebeam_dtrs])
}


#Configuration for event codes and destination
#Destination is only relevant for superconducting operation

eventcodes_cnfg = {'break_bool':True,
                   'analyzer':'Timing_Analyzer',
                   'padding': np.ones(288)*-1,
                   'method_info': ('timing', 'raw', 'eventcodes')}

destination_cnfg = {'analyzer':'Timing_Analyzer',
                    'padding': -1,
                    'method_info': ('timing', 'raw', 'destination')}



#Configuration for the EPICS Archive readout

EPICS_cnfg = {'break_bool':False,
              'padding':-1,
              'analyzer': 'EPICS_Analyzer'}



#Config for the FZP detector 
#For runs earlier than run 25 with the piranha camera, the detector is of the form ('tmo_fzppiranha', 'raw', 'raw'), but after it is ('fzp_piranha', 'raw', 'raw')

fzp_cnfg = {'break_bool':False,
                    'cc_cnfg': {'margin':200, 'pattern_period':8, 'midpoint':1024},
                    'analyzer': 'Piranha_Analyzer',
                    'padding': np.ones(2048)*-1,
                    # 'method_info': ('tmo_fzppiranha', 'raw', 'raw'),
                    'method_info': ('fzp_piranha', 'raw', 'raw'),
                    }

fzp_opal_cnfg = {'break_bool': False,
                 'analyzer': 'Imager_Analyzer',
                 'padding': np.zeros((1024, 1024))*-1,
                 'method_info': ('fzp_opal', 'raw', 'image')}

#Configuration for the wav8 detectors, these have separate detectors between ip1 and ip2

wav8_ip1_cnfg = {'break_bool': True,
                    'analyzer': 'wav8_Analyzer',
                    'padding': np.ones((8, 256))*-1,
                    'method_info': ('laser_wav8_ip1', 'raw', 'raw_all')}

wav8_ip2_cnfg = {'break_bool': True,
                    'analyzer': 'wav8_Analyzer',
                    'padding': np.ones((8, 256))*-1,
                    'method_info': ('laser_wav8_ip2', 'raw', 'raw_all')}


#Configuration for the ATM analyzer classes, these are also separate between ip1 and ip2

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

#To turn an ATM Analyzer class into a delay binning class

ip1_delay_MixIn = {'timing_detector': 'lxt',
                   'pix2fs': 4.35e-15,
                   'pix0': 800,
                   'analyzer': 'ATM_Delay_Analyzer'}

ip2_delay_MixIn = {'timing_detector': 'lxt',
                   'pix2fs': 4.8e-15,
                   'pix0': 825,
                   'analyzer': 'ATM_Delay_Analyzer'}

#Configurations for TMO Imagers
#IM5K4 is at IP1 and IM6K4 is at IP2

im5k4_cnfg = {'break_bool': False,
              'analyzer': 'Imager_Analyzer',
              'padding': np.zeros((2048, 2048)),
              'method_info': ('im5k4', 'raw', 'value')}

im6k4_cnfg = {'break_bool': False,
              'analyzer': 'Imager_Analyzer',
              'padding': np.zeros((2048, 2048)),
              'method_info': ('im6k4', 'raw', 'value')}


#------------------------------------
#       Endstation Specific
#------------------------------------






#------------------------------------
#               MRCO
#------------------------------------


#Raw waveforms
mrco_waveforms_cnfg = {'break_bool': False,
                    'hf_cnfg': {'height': 50, 'prominence': 20, 'distance': 10},
                    'invert_waveform': False,
                    'analyzer': 'HSD_Analyzer',
                    # 'padding': gen_hsd_padding(np.arange(0,360,22.5).astype(int), 59400),
                    'padding': gen_hsd_padding(np.arange(0,360,22.5).astype(int), 11880),
                    'method_info': ('mrco_hsd', 'raw', 'waveforms')}


#FEX Waveforms
mrco_padded_cnfg = {'break_bool': False,
                    'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
                    'invert_waveform': False,
                    'analyzer': 'HSD_Analyzer',
                    # 'padding': gen_hsd_padding(np.arange(0,360,22.5).astype(int), 59400),
                    'padding': gen_hsd_padding(np.arange(0,360,22.5).astype(int), 11880),
                    'method_info': ('mrco_hsd', 'raw', 'padded')}


#CCMCPs from a run 26 experiment, maybe these get removed at some point.=
ccm0_waveforms_cnfg = {'break_bool': False,
                    'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
                    'invert_waveform': False,
                    'analyzer': 'HSD_Analyzer',
                    'padding': gen_hsd_padding([0,1,2], 11880),
                    'method_info': ('ccm0_hsd', 'raw', 'waveforms')}





#------------------------------------
#               MBES
#------------------------------------

#Raw waveforms
mbes_waveforms_cnfg = {'break_bool': True,
                    'hf_cnfg': {'height': 50, 'prominence': 100, 'distance': 10, 'width':(1, 40)},
                    'invert_waveform': True,
                    'analyzer': 'HSD_Analyzer',
                    'padding': gen_hsd_padding([0,1], 59400),
                    # 'padding': gen_hsd_padding([0,1], 11880),
                    'method_info': ('mbes_hsd', 'raw', 'waveforms')}


#FEX Waveforms
mbes_padded_cnfg = {'break_bool': True,
                    'hf_cnfg': {'height': 50, 'prominence': 100, 'distance': 10, 'width':(1, 40)},
                    'invert_waveform': True,
                    'analyzer': 'HSD_Analyzer',
                    # 'padding': gen_hsd_padding([0,1], 59400),
                    'padding': gen_hsd_padding([0,1], 23760),
                    'method_info': ('mbes_hsd', 'raw', 'padded')}


#Ion tof
itof_waveforms_cnfg = {'break_bool': True,
                       'hf_cnfg': {'height': 70, 'prominence': 20, 'distance': 10},
                       'invert_waveform': True,
                       'analyzer': 'HSD_Analyzer',
                       'padding': gen_hsd_padding([0], 59400),
                       'method_info': ('itof_hsd', 'raw', 'waveforms')}

itof_padded_cnfg = {'break_bool': True,
                       'hf_cnfg': {'height': 110, 'prominence': 110, 'distance': 10, 'width': (1,40)},
                       'invert_waveform': True,
                       'analyzer': 'HSD_Analyzer',
                       'padding': gen_hsd_padding([0], 59400),
                       'method_info': ('itof_hsd', 'raw', 'padded')}

#MBES CCMCPs from some Run 26 testing, maybe these will get removed in the future
ccmcp_waveforms_cnfg = {'break_bool': False,
                        'hf_cnfg': {'height': 100, 'prominence': 100, 'distance': 10, 'width': (1,40)},
                        'invert_waveform': False,
                        'analyzer': 'HSD_Analyzer',
                        'padding': gen_hsd_padding([0,1,2], 11880),
                        'method_info': ('ccmd_hsd', 'raw', 'waveforms')}












#------------------------------------
#               DREAM
#------------------------------------

# PLACEHOLDER: samples per channel for the DREAM HSDs (gate_ns -> samples).
# Only used OFFLINE (run=None); online it is read from the detector config.
N_SAMPLES = 59_400
verbose=1
dream_padding = {                       # wire -> padding, as gen_hsd_padding gives it
    'mcp': gen_hsd_padding([0],    N_SAMPLES),
    'u':   gen_hsd_padding([0, 1], N_SAMPLES),
    'v':   gen_hsd_padding([0, 1], N_SAMPLES),
    'w':   gen_hsd_padding([0, 1], N_SAMPLES),
}

# PyCFD parameters from dream_ana (delay s; threshold in adu = raw/16, since the
# fex baseline equals dream_ana's offset, 26200). Edit any channel independently below.
cfd_mcp = {'delay': 4e-9, 'fraction': 1, 'threshold': 1500 / 16, 'walk': 0}
cfd_dld = {'delay': 5e-9, 'fraction': 1, 'threshold': 1300 / 16, 'walk': 0}
cfd_v1  = {'delay': 5e-9, 'fraction': 1, 'threshold': 2620 / 16, 'walk': 0}   # dream_hsd_lv0
cfd_w2  = {'delay': 5e-9, 'fraction': 1, 'threshold': 2620 / 16, 'walk': 0}   # dream_hsd_lw1

# HitFinder parameters, dream_ana alg.yaml 'l' hr section (times in ns, rMCP in mm)
hr_cnfg = {
    'runtime_u': 154.5, 'runtime_v': 150.5, 'runtime_w': 154.0,
    'u_diff_offset': 1.5, 'v_diff_offset': -2.5, 'w_diff_offset': 6,
    'tsum_avg_u': 47.5, 'tsum_hw_u': 3,
    'tsum_avg_v': 16.8, 'tsum_hw_v': 4,
    'tsum_avg_w': 28,   'tsum_hw_w': 5,
    'f_u': 0.784, 'f_v': 0.8075, 'f_w': 0.784,
    'rMCP': 62,
    # sorter only (dream_ana dld); the hitfinder ignores these
    'pos_offset_x': 0, 'pos_offset_y': 0, 'w_offset': 0.725,
    'dtime_dld': 20, 'dtime_mcp': 20, 'mth_max': 20, 'max_hits': 15,
}

cfd_cnfg = {
    'mcp': {0: dict(cfd_mcp)},
    'u':   {0: dict(cfd_dld), 1: dict(cfd_dld)},
    'v':   {0: dict(cfd_v1),  1: dict(cfd_dld)},
    'w':   {0: dict(cfd_dld), 1: dict(cfd_w2)},
}

dream_l_cnfg = {
    'break_bool': True,
    'cfd_cnfg': cfd_cnfg,   # per wire/channel
    'invert_waveform': True,
    'analyzer': 'HSD_DREAM_Analyzer',
    'padding': dream_padding, # required offline, optional online
        'spec_side': 'l',                                  # 'l' long side, 's' short side
        'wires': ['mcp', 'u', 'v', 'w'],
        'channels': {'mcp': [0], 'u': [0, 1], 'v': [0, 1], 'w': [0, 1]},
        'hsd_method': 'padded',
        'hr_cnfg': hr_cnfg,
        'sorter_dir': '/sdf/group/lcls/ds/tools/conda_envs/dream/config/dream/tmo101247125/1/',   # sorter only
        'roi': None,

}


#------------------------------------
#        ---- tof only DREAM ---- 
#------------------------------------

#LMCP FEX Waveforms
lmcp_padded_cnfg = {'break_bool': True,
                    'hf_cnfg': {'height': 50, 'prominence': 20, 'distance': 10},
                    'invert_waveform': True,
                    'analyzer': 'HSD_Analyzer',
                    'padding': gen_hsd_padding([0], 89099),
                    'method_info': ('dream_hsd_lmcp', 'raw', 'padded')}

#SMCP FEX Waveforms
smcp_padded_cnfg = {'break_bool': True,
                    'hf_cnfg': {'height': 50, 'prominence': 20, 'distance': 10},
                    'invert_waveform': True,
                    'analyzer': 'HSD_Analyzer',
                    'padding': gen_hsd_padding([0], 89099),
                    'method_info': ('dream_hsd_smcp', 'raw', 'padded')}


#------------------------------------
#               DREAM
#------------------------------------

#PEPPEX Waveforms

peppex_waveforms_cnfg = {'break_bool': True,
                    'invert_waveform': False,
                    'analyzer': 'HSD_Analyzer',
                    'padding': gen_hsd_padding([0, 1], 17820),
                    'method_info': ('hsd_peppex', 'raw', 'waveforms')}

peppex_padded_cnfg = {'break_bool': True,
                    'invert_waveform': False,
                    'analyzer': 'HSD_Analyzer',
                    'padding': gen_hsd_padding([0, 1], 159784),
                    'method_info': ('hsd_peppex', 'raw', 'padded')}