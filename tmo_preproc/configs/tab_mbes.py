# 
# 
#
# ███╗   ███╗██████╗ ███████╗███████╗    ████████╗ █████╗ ██████╗      ██████╗ ██████╗ ███╗   ██╗███████╗██╗ ██████╗ 
# ████╗ ████║██╔══██╗██╔════╝██╔════╝    ╚══██╔══╝██╔══██╗██╔══██╗    ██╔════╝██╔═══██╗████╗  ██║██╔════╝██║██╔════╝ 
# ██╔████╔██║██████╔╝█████╗  ███████╗       ██║   ███████║██████╔╝    ██║     ██║   ██║██╔██╗ ██║█████╗  ██║██║  ███╗
# ██║╚██╔╝██║██╔══██╗██╔══╝  ╚════██║       ██║   ██╔══██║██╔══██╗    ██║     ██║   ██║██║╚██╗██║██╔══╝  ██║██║   ██║
# ██║ ╚═╝ ██║██████╔╝███████╗███████║       ██║   ██║  ██║██████╔╝    ╚██████╗╚██████╔╝██║ ╚████║██║     ██║╚██████╔╝
# ╚═╝     ╚═╝╚═════╝ ╚══════╝╚══════╝       ╚═╝   ╚═╝  ╚═╝╚═════╝      ╚═════╝ ╚═════╝ ╚═╝  ╚═══╝╚═╝     ╚═╝ ╚═════╝ 
#                                    
#                                                                                
# Configuration file for the tabulated preprocessing for the magnetic bottle endstation
# More information is found in the documentation:
# docs.google.com/document/d/1Ty1YtJac5oPWgrbKg4IphF8r4J4mgb3eygWby-M6Zjk/edit?tab=t.9pd0s57rduqf



#-------------------------------
#       Import Statements
#-------------------------------

from collections import OrderedDict
import importlib

gen_cnfg = importlib.import_module('tmo_preproc.configs.general_config')

v = 'et_0'

PSDSKwargs = {}


#-------------------------------
#       dets dictionary
#-------------------------------

# The tabulated preprocessing is steered almost entirely by changing the dets dictionary
# The dets dictionary is an ordered dictionary that tells the event processor how to process a given event
# This dictionary effectively tells the processing what detectors to process and how
# By commenting out certain detectors or uncommenting detectors, you can change what gets printed and saved to the *.h5 file
# There are additional arguments in most of the configurations that define additional processing steps that may be important
# There may also be important flags to set whether to save waveforms or not, which is important to make sure is how you want it
# More information on what each analyzer can do is found in the documentation

dets = OrderedDict({
    # 'gmd': {
    #     **gen_cnfg.gmd_cnfg
    # },
    
    # 'xgmd': {
    #     **gen_cnfg.xgmd_cnfg
    # },

    #ebeam information dump, comment out if you don't want ebeam information
    # **gen_cnfg.ebeam_configs,

    # 'evr': {
    #     'evrs':[136, 280, 281, 282],
    #     **gen_cnfg.eventcodes_cnfg
    # },

    # 'welch': {
    #     'method_info': 'photon_energy_welch',
    #     **gen_cnfg.EPICS_cnfg
    # },

    # 'scan': {
    #     **gen_cnfg.scan_cnfg
    # },

    # 'fzp': {
    #     'return_waveform': True,
    #     'roi': (0, 2048),
    #     'com': True,
    #     'gauss_fit': {'return_spec': True,
    #                   'num': 2},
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
    #     **gen_cnfg.atm_ip1_cnfg,
    #     **gen_cnfg.ip1_delay_MixIn,
    # },
    
    # 'dest': {
    #     **gen_cnfg.destination_cnfg
    # },

    'mbes_raw': {
        'return_waveform': True,
        'channels': [0, 1],
        'roi': None,
        'integrate': None,
        **gen_cnfg.mbes_waveforms_cnfg
    },


    # 'mbes_padded': {
    #     'return_waveform': True,
    #     'channels': [0, 1],
    #     'roi': None,
    #     'integrate': None,
    #     # 'return_waveform': False,
    #     # 'channels': [1],
    #     # 'roi': None,
    #     # 'integrate': (0.36, 0.42),
    #     **gen_cnfg.mbes_padded_cnfg
    # },


    'itof_raw': {
        'return_waveform': True,
        'channels': [0],
        'roi': None,
        'integrate': None,
        **gen_cnfg.itof_waveforms_cnfg
    },

    # 'itof_padded': {
    #     'return_waveform': True,
    #     'channels': [0],
    #     'roi': None,
    #     'integrate': None,
    #     **gen_cnfg.itof_padded_cnfg,
    # }

#     'ccmcp_raw': {
#         'return_waveform': True,
#         'channels': [0,1,2],
#         'roi': None,
#         'integrate': None,
#         **gen_cnfg.ccmcp_waveforms_cnfg
#    },    
})


#-------------------------------
#            misc.
#-------------------------------

# These variables define the psana environment for parallelization
# These really shouldn't need to change
PS_SRV_NODES = 3
PS_EB_NODES = 3