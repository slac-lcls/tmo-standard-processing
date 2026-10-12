#
#
#
# ███╗   ███╗██████╗ ███████╗███████╗    ███████╗██╗  ██╗███╗   ███╗███████╗███╗   ███╗     ██████╗ ██████╗ ███╗   ██╗███████╗██╗ ██████╗ 
# ████╗ ████║██╔══██╗██╔════╝██╔════╝    ██╔════╝██║  ██║████╗ ████║██╔════╝████╗ ████║    ██╔════╝██╔═══██╗████╗  ██║██╔════╝██║██╔════╝ 
# ██╔████╔██║██████╔╝█████╗  ███████╗    ███████╗███████║██╔████╔██║█████╗  ██╔████╔██║    ██║     ██║   ██║██╔██╗ ██║█████╗  ██║██║  ███╗
# ██║╚██╔╝██║██╔══██╗██╔══╝  ╚════██║    ╚════██║██╔══██║██║╚██╔╝██║██╔══╝  ██║╚██╔╝██║    ██║     ██║   ██║██║╚██╗██║██╔══╝  ██║██║   ██║
# ██║ ╚═╝ ██║██████╔╝███████╗███████║    ███████║██║  ██║██║ ╚═╝ ██║███████╗██║ ╚═╝ ██║    ╚██████╗╚██████╔╝██║ ╚████║██║     ██║╚██████╔╝
# ╚═╝     ╚═╝╚═════╝ ╚══════╝╚══════╝    ╚══════╝╚═╝  ╚═╝╚═╝     ╚═╝╚══════╝╚═╝     ╚═╝     ╚═════╝ ╚═════╝ ╚═╝  ╚═══╝╚═╝     ╚═╝ ╚═════╝ 
#                                                                                                                                        
#
# Configuration file for shared memory analysis for the magnetic bottle endstation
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

# The tabualted preprocessing (and thus the shmem) is steered almost entirely by changing the dets dictioanry
# The dets dictionary is an ordered dictionary that tells the event processor how to process a given event
# This dictionary effectively tells the processing what detectors to process and how
# By commenting out certain detectors or uncommenting detectors, you can change what gets printed and saved to the *.h5 file
# There are additional arguments in most of the configurations that define additional processing steps that may be important
# The accumulation cnfg present in each of the sub-dictionaries determines things about plotting
# More information on what each analyzer can do is found in the documentation

dets = OrderedDict({

    # 'gmd': {
    #         **gen_cnfg.gmd_cnfg,
    #         'accumulation_cnfg': {
    #             'edges' : [0,0.05,0.001]},
    # },

    # 'xgmd': {
    #     **gen_cnfg.xgmd_cnfg,
    #     'accumulation_cnfg': {
    #         'edges' : [0,0.3,0.001]},
    # },

    'fzp': {
        **gen_cnfg.fzp_cnfg,
        'return_waveform': True,
        'roi': (0, 2048),
        'accumulation_cnfg': {},
        'plotting_cnfg': {
        'avg_N': 3},
        'break_bool':False,
    },

    # 'atm_ip1': {
    #     **gen_cnfg.atm_ip1_cnfg,
    #     'return_ATM_rc': True,
    #     'return_all_data': True,
    #     'accumulation_cnfg' : {
    #                 'epos_edges':[0,2048,5],
    #                 'eheight_edges':[0, 0.5, 0.01],
    #                 'esnr_edges':[0,5,0.25],
    #                 'xgmd_edges':[0,0.2,0.005],

    #                     },
    #     'plotting_cnfg' : {'xgmd_lim':0},
    # },

    # 'wav8_ip1': {
    #     'return_waveform': False,
    #     'channels': [0,2],
    #     'accumulation_cnfg': {
    #                     'duck_goose_seq' :  [[('evr', 136), ('evr', 280)], # duck sequence
    #                                          [('evr', 136), ('evr', 281)]] # goose sequence
    #                                 },
    #     **gen_cnfg.wav8_ip1_cnfg,
    #     'analyzer': 'wav8_DuckGoose_Analyzer'
    # },
    
#     'mbes_raw': {
#         **gen_cnfg.mbes_waveforms_cnfg, #change to mbes_padded_cnfg if you want to see FEX
#         'return_waveform': True,
#         'channels': [1],
#         'roi': (0, 59_400),
#         'integrate': None,
#         'accumulation_cnfg': {
#                 'hsd_max_edges':      [0,4096,10],
#                 'times_edges':        [0,20*10**-6,0.001*10**-6],
#                 'peak_heights_edges': [0,4096,10],
#                 'xgmd_edges' :        [0,0.05,0.001],
#                 'duck_goose_seq' :  [[('evr', 136), ('evr', 280)], # duck sequence
#                                      [('evr', 136), ('evr', 281)]] # goose sequence
#                             },
#         'plotting_cnfg' : 
#             {},
#         'break_bool': False,
#         'analyzer': 'HSD_DuckGoose_Analyzer',
#    },

#     'itof_waveforms': {
#         **gen_cnfg.itof_waveforms_cnfg,
#         'channels': [0],
#         'return_waveform': True,
#         # 'roi': (0, np.inf),
#         'integrate': None,
#         'accumulation_cnfg': {
#                 'hsd_max_edges':      [0,4096,10],
#                 'times_edges':        [0,20*10**-6,0.001*10**-6],
#                 'peak_heights_edges': [0,4096,10],
#                 'xgmd_edges' :        [0,0.05,0.001],
#                 'duck_goose_seq' :  [[('evr', 136), ('evr', 280)], # duck sequence
#                                      [('evr', 136), ('evr', 281)]] # goose sequence
#                             },
#         'plotting_cnfg' : 
#             {},
#         'analyzer': 'HSD_DuckGoose_Analyzer',
#    },
        

})

