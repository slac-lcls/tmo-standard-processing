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


#-------------------------------
#         shmem setup 
#-------------------------------

# These are parameters specific to the shared memory that allows for the tab.py script to act as the shmem
# Some of these may not need to be touched run to run

# tells tab.py to run in shmem mode
mode = 'shmem'

# how many events to accumulate before sending to publish
events_per_callback = 1

#batch size for smalldata processing
batch_size = 1

# whether to write an output csv or not
write_csv = False

# should remain on 1 to print properly in the terminal
verbose = 1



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

    # #ebeam information dump, comment out if you don't want ebeam information
    # **gen_cnfg.ebeam_configs,

    # 'evr': {
    #     'evrs':[67, 68, 136],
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
    #     'return_all_data': False,
    #     **gen_cnfg.atm_ip1_cnfg
    # },
    
    # 'dest': {
    #     **gen_cnfg.destination_cnfg
    # },

    'cvmi': {
            'return_image': True,
            'downbin': 8,
            'accumulation_cnfg': {'duck_goose_seq' :  [[('evr', 70), ('evr', 67)], # duck sequence
                                            [('evr', 70), ('evr', 68)]]}, # goose sequence
            **gen_cnfg.cvmi_cnfg,
            'analyzer': 'cVMI_DuckGoose_Analyzer',
        },

})


#-------------------------------
#            misc.
#-------------------------------

# These variables define the psana environment for parallelization
# These really shouldn't need to change
PS_SRV_NODES = 3
PS_EB_NODES = 3