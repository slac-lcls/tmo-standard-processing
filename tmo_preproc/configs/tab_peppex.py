# 
# 
#
# ██████╗ ███████╗██████╗ ██████╗ ███████╗██╗  ██╗    ████████╗ █████╗ ██████╗      ██████╗ ██████╗ ███╗   ██╗███████╗██╗ ██████╗ 
# ██╔══██╗██╔════╝██╔══██╗██╔══██╗██╔════╝╚██╗██╔╝    ╚══██╔══╝██╔══██╗██╔══██╗    ██╔════╝██╔═══██╗████╗  ██║██╔════╝██║██╔════╝ 
# ██████╔╝█████╗  ██████╔╝██████╔╝█████╗   ╚███╔╝        ██║   ███████║██████╔╝    ██║     ██║   ██║██╔██╗ ██║█████╗  ██║██║  ███╗
# ██╔═══╝ ██╔══╝  ██╔═══╝ ██╔═══╝ ██╔══╝   ██╔██╗        ██║   ██╔══██║██╔══██╗    ██║     ██║   ██║██║╚██╗██║██╔══╝  ██║██║   ██║
# ██║     ███████╗██║     ██║     ███████╗██╔╝ ██╗       ██║   ██║  ██║██████╔╝    ╚██████╗╚██████╔╝██║ ╚████║██║     ██║╚██████╔╝
# ╚═╝     ╚══════╝╚═╝     ╚═╝     ╚══════╝╚═╝  ╚═╝       ╚═╝   ╚═╝  ╚═╝╚═════╝      ╚═════╝ ╚═════╝ ╚═╝  ╚═══╝╚═╝     ╚═╝ ╚═════╝ 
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

v = 'peppex'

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

    'evr': {
        'evrs':[136],
        **gen_cnfg.eventcodes_cnfg
    },

    # 'welch': {
    #     'method_info': 'photon_energy_welch',
    #     **gen_cnfg.EPICS_cnfg
    # },

    'scan': {
        **gen_cnfg.scan_cnfg
    },
    
    # 'dest': {
    #     **gen_cnfg.destination_cnfg
    # },

    'peppex_raw': {
        'return_waveform': True,
        'channels': [0, 1],
        'roi': None,
        'integrate': None,
        **gen_cnfg.peppex_waveforms_cnfg
    },

    # 'peppex_padded': {
    #     'return_waveform': True,
    #     'channels': [0, 1],
    #     'roi': None,
    #     'integrate': None,
    #     **gen_cnfg.peppex_padded_cnfg
    # },
})


#-------------------------------
#            misc.
#-------------------------------

# These variables define the psana environment for parallelization
# These really shouldn't need to change
PS_SRV_NODES = 3
PS_EB_NODES = 3