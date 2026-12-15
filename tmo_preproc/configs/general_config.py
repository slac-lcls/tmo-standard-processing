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

#value of an hsd bin in s
hsd_dt = 168.26923076934193e-12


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
            # 'method_info': ('gmd', 'raw', 'milliJoulesPerPulse'), # OLD
            'method_info': ('gmd', 'raw', 'energy'), # NEW
            }

xgmd_cnfg = {'scale':1,
             'break_bool':True,
             'analyzer':'BLD_Analyzer',
             'padding': -1,
             # 'method_info': ('xgmd', 'raw', 'milliJoulesPerPulse'), # OLD
             'method_info': ('xgmd', 'raw', 'energy'), # NEW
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
                    'dt': hsd_dt,
                    'analyzer': 'HSD_Analyzer',
                    # 'padding': gen_hsd_padding(np.arange(0,360,22.5).astype(int), 59400),
                    'padding': gen_hsd_padding(np.arange(0,360,22.5).astype(int), 11880),
                    'method_info': ('mrco_hsd', 'raw', 'waveforms')}


#FEX Waveforms
mrco_padded_cnfg = {'break_bool': False,
                    'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
                    'invert_waveform': False,
                    'dt': hsd_dt,
                    'analyzer': 'HSD_Analyzer',
                    # 'padding': gen_hsd_padding(np.arange(0,360,22.5).astype(int), 59400),
                    'padding': gen_hsd_padding(np.arange(0,360,22.5).astype(int), 11880),
                    'method_info': ('mrco_hsd', 'raw', 'padded')}


#CCMCPs from a run 26 experiment, maybe these get removed at some point.=
ccm0_waveforms_cnfg = {'break_bool': False,
                    'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
                    'invert_waveform': False,
                    'dt': hsd_dt,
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
                    'dt': hsd_dt,
                    'analyzer': 'HSD_Analyzer',
                    'padding': gen_hsd_padding([0,1], 59400),
                    # 'padding': gen_hsd_padding([0,1], 11880),
                    'method_info': ('mbes_hsd', 'raw', 'waveforms')}


#FEX Waveforms
mbes_padded_cnfg = {'break_bool': True,
                    'hf_cnfg': {'height': 50, 'prominence': 100, 'distance': 10, 'width':(1, 40)},
                    'invert_waveform': True,
                    'dt': hsd_dt,
                    'analyzer': 'HSD_Analyzer',
                    # 'padding': gen_hsd_padding([0,1], 59400),
                    'padding': gen_hsd_padding([0,1], 23760),
                    'method_info': ('mbes_hsd', 'raw', 'padded')}


#Ion tof
itof_waveforms_cnfg = {'break_bool': True,
                       'hf_cnfg': {'height': 110, 'prominence': 110, 'distance': 10, 'width': (1,40)},
                       'invert_waveform': True,
                       'dt': hsd_dt,
                       'analyzer': 'HSD_Analyzer',
                       'padding': gen_hsd_padding([0], 59400),
                       'method_info': ('itof_hsd', 'raw', 'waveforms')}

itof_padded_cnfg = {'break_bool': True,
                       'hf_cnfg': {'height': 110, 'prominence': 110, 'distance': 10, 'width': (1,40)},
                       'invert_waveform': True,
                       'dt': hsd_dt,
                       'analyzer': 'HSD_Analyzer',
                       'padding': gen_hsd_padding([0], 59400),
                       'method_info': ('itof_hsd', 'raw', 'padded')}

#MBES CCMCPs from some Run 26 testing, maybe these will get removed in the future
ccmcp_waveforms_cnfg = {'break_bool': False,
                        'hf_cnfg': {'height': 100, 'prominence': 100, 'distance': 10, 'width': (1,40)},
                        'invert_waveform': False,
                        'dt': hsd_dt,
                        'analyzer': 'HSD_Analyzer',
                        'padding': gen_hsd_padding([0,1,2], 11880),
                        'method_info': ('ccmd_hsd', 'raw', 'waveforms')}



#------------------------------------
#               DREAM
#------------------------------------

#LMCP FEX Waveforms
lmcp_padded_cnfg = {'break_bool': True,
                    'hf_cnfg': {'height': 50, 'prominence': 20, 'distance': 10},
                    'invert_waveform': True,
                    'dt': hsd_dt,
                    'analyzer': 'HSD_Analyzer',
                    'padding': gen_hsd_padding([0], 89099),
                    'method_info': ('dream_hsd_lmcp', 'raw', 'padded')}

#SMCP FEX Waveforms
smcp_padded_cnfg = {'break_bool': True,
                    'hf_cnfg': {'height': 50, 'prominence': 20, 'distance': 10},
                    'invert_waveform': True,
                    'dt': hsd_dt,
                    'analyzer': 'HSD_Analyzer',
                    'padding': gen_hsd_padding([0], 89099),
                    'method_info': ('dream_hsd_smcp', 'raw', 'padded')}


#------------------------------------
#               DREAM
#------------------------------------

#PEPPEX Waveforms

peppex_waveforms_cnfg = {'break_bool': True,
                    'invert_waveform': False,
                    'dt': hsd_dt,
                    'analyzer': 'HSD_Analyzer',
                    'padding': gen_hsd_padding([0, 1], 17820),
                    'method_info': ('hsd_peppex', 'raw', 'waveforms')}

peppex_padded_cnfg = {'break_bool': True,
                    'invert_waveform': False,
                    'dt': hsd_dt,
                    'analyzer': 'HSD_Analyzer',
                    'padding': gen_hsd_padding([0, 1], 159784),
                    'method_info': ('hsd_peppex', 'raw', 'padded')}