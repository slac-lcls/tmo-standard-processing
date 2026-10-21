#
#
#
# ███╗   ███╗██████╗  ██████╗ ██████╗     ███████╗██╗  ██╗███╗   ███╗███████╗███╗   ███╗     ██████╗ ██████╗ ███╗   ██╗███████╗██╗ ██████╗ 
# ████╗ ████║██╔══██╗██╔════╝██╔═══██╗    ██╔════╝██║  ██║████╗ ████║██╔════╝████╗ ████║    ██╔════╝██╔═══██╗████╗  ██║██╔════╝██║██╔════╝ 
# ██╔████╔██║██████╔╝██║     ██║   ██║    ███████╗███████║██╔████╔██║█████╗  ██╔████╔██║    ██║     ██║   ██║██╔██╗ ██║█████╗  ██║██║  ███╗
# ██║╚██╔╝██║██╔══██╗██║     ██║   ██║    ╚════██║██╔══██║██║╚██╔╝██║██╔══╝  ██║╚██╔╝██║    ██║     ██║   ██║██║╚██╗██║██╔══╝  ██║██║   ██║
# ██║ ╚═╝ ██║██║  ██║╚██████╗╚██████╔╝    ███████║██║  ██║██║ ╚═╝ ██║███████╗██║ ╚═╝ ██║    ╚██████╗╚██████╔╝██║ ╚████║██║     ██║╚██████╔╝
# ╚═╝     ╚═╝╚═╝  ╚═╝ ╚═════╝ ╚═════╝     ╚══════╝╚═╝  ╚═╝╚═╝     ╚═╝╚══════╝╚═╝     ╚═╝     ╚═════╝ ╚═════╝ ╚═╝  ╚═══╝╚═╝     ╚═╝ ╚═════╝ 
#                                                                                                                      
#
# Configuration file for shared memory analysis for the multiresolution cookie box endstation
# More information is found in the documentation: 
# docs.google.com/document/d/1Ty1YtJac5oPWgrbKg4IphF8r4J4mgb3eygWby-M6Zjk/edit?tab=t.9pd0s57rduqf
                                                                    


#-------------------------------
#       Import Statements
#-------------------------------

from collections import OrderedDict
import importlib
import numpy as np
import string

gen_cnfg = importlib.import_module('tmo_preproc.configs.general_config')

from tmo_preproc.configs.config_utils import fzp_reject_roi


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

# Define what tofs you want to accumulate
# Change tofs to be a list-like object of integers containing some of all of
#    0, 22, 45, 67, 90, 112, 135, 157, 180, 202, 225, 247, 270, 292, 315, 337
# Do not change tof_keys, this automatically converts the tofs you designate to the corresponding letter
#    the letters are map 0-337 to K-Z
tofs = np.arange(0, 360, 22.5).astype(int)
tof_keys = np.array(list(string.ascii_uppercase))[np.round(np.array(tofs)/22.5).astype(int)+10]


#-------------------------------
#           OPCONFIG
#-------------------------------

# This dictionary defines how the keys are defined and what outputs you will create in the op
# There are a lot of different things the opconfig can do and parameters it can take
# I would highly reccomend checking out the documentation linked in the document's header

opconfig = {

    # The keymap defines what keys refer to what detector
    # Each key will point to an output of the event processor 
    # There are several "method"s that define how to do additional processing on the key outside of the evt processor
    # Some of these methods have additional arguments defined by "args"
    # By default, the method is "value", which just takes the value of the key

    #There is a standard keymap that can be found in the documentation

    'keymap': {
        'A': {'key': 'fzp', 
              'method': 'slice', 
              'args': slice(500,1600)},

        'H': {'key': 'wav8_ip1_cfd_2',
              'method': 'bin',
              'args': (0, 256, 512)},

        'I': {'key': 'gmd'},

        'J': {'key': 'xgmd'}
        },

    # regnames define what quantities should be accumulated for the output
    # The quantities MUST be defined in the keymap
    # There are three options: 
    #    * Q : run average of a quantity
    #    * QtQ : run average outer product of two variables
    #    * QQQ : run average 3D outer product of three variables

    'regnames': ['A', 'I', 'J', 'AtA', 'AtI', 'AtJ'] + tof_keys
}

# This line updates the keymap with the same configuration for every tof in a nice loop
# This saves the opconfig from being unbearably long
for tof, tof_key in zip(tofs, tof_keys):
    opconfig['keymap'].update({tof_key: {'key': f'var_mrco_padded_times_{tof}',
                                         'method': 'hsd_bin',
                                         'args': (0.8, 1.2, 1)}})


#-------------------------------
#       Bins and Filters
#-------------------------------

# bins and filters are the main way you can steer what shots are collected and where
# filtering is important to make sure you're only including shots you care about
# binning is important to retain additional correlations that are not reflected in the op itself
# both bins and filters have really complicated formatting that is described in great detail in the documentation


# filters is a list of dictionaries that describe a condition for a given shot
# for example: {'key': 'evr_282', 'comp_to': 1} checks if the laser on event code is 1 on any given shot
# if this condition is NOT True, then the shot is skipped and the shot is not accumulated
filters = [
    # {'key': 'dest', 'comp_to': 4},
    # {'key': 'evr_136', 'comp_to': 1},
    # {'key': 'fzp', 'method': 'com', 'comp': 'in_range', 'comp_to': (0,20)},
    # {'key': 'evr_281', 'comp_to': 1},
    # fzp_reject_roi((750, 1430), threshold=0.0001),
    # {'key':'gmd', 'comp': '<', 'comp_to': 0.2},
]

# bins is also a list of dictionaries that describe a condition for every shot
# unlike filters, we can bin the shot on the outcome of this condition
# if the shot falls outside of these bins, it will be rejected
bins = [
    # {'key': 'evr_281', 'spec': np.array([-0.5, 0.5, 1.5])},
    # {'key': 'runnum', 'spec': np.array([30.5, 31.5, 32.5])}
]



#-------------------------------
#       dets dictionary
#-------------------------------

# The dets dictionary is an ordered dictionary that tells the event processor how to process a given event
# This dictionary effectively tells the processing what detectors to process and how
# For the outer product accumulator, you shouldn't need to comment or uncomment any of these detectors, all of that is handled in the op.py script
# The op will delete unnecessary keys or detectors that aren't in the DAQ
# However, you will need to make sure the processing defined in the dets dictionary is consistent with how you want it
# For more information, the documentation does over this dictionary in excrucating detail
# uncomment what you don't want to run in the shmem

dets = OrderedDict({

    'gmd': {
            **gen_cnfg.gmd_cnfg,
            'accumulation_cnfg': {
                'edges' : [0,0.05,0.001]},
    },

    'xgmd': {
        **gen_cnfg.xgmd_cnfg,
        'accumulation_cnfg': {
            'edges' : [0,0.3,0.001]},
    },

    'evr': {
            'evrs':[136, 280, 281, 282],
            **gen_cnfg.eventcodes_cnfg
        },

    'fzp': {
        **gen_cnfg.fzp_cnfg,
        'return_waveform': True,
        'roi': (0, 2048),
        'accumulation_cnfg': {},
        'plotting_cnfg': {
        'avg_N': 3},
        'break_bool':False,
    },

    'fzp_opal': {
        'return_image': True,
        'integrate': [(200, 300), None],
        'downbin': None,
        'accumulation_cnfg': {
            'sum_edges': [0, 1e9, 1e8]
        },
        **gen_cnfg.fzp_opal_cnfg
    },

    # 'dest': {
    #         **gen_cnfg.destination_cnfg
    #     },

    # 'atm_ip1': {
    #     **gen_cnfg.atm_ip1_cnfg,
    #     **gen_cnfg.ip1_delay_MixIn, #comment or uncomment to do online delay calibration
    #     'return_ATM_rc': True,
    #     'return_all_data': True,
    #     'accumulation_cnfg' : {
    #                 'epos_edges':[0,2048,5],
    #                 'eheight_edges':[0, 0.5, 0.01],
    #                 'esnr_edges':[0,5,0.25],
    #                 'xgmd_edges':[0,0.2,0.005],
    #                 'delay_edges':[0.5e-12, 2.2e-12, 0.1e-12],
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
    
#     'mrco_raw': {
#         **gen_cnfg.mrco_waveforms_cnfg, #change to mbes_padded_cnfg if you want to see FEX
#         'return_waveform': True,
#         'channels': list(np.arange(0, 360, 22.5).astype(int)),
#         'roi': (0, 11880),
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
#         'analyzer': 'HSD_Analyzer',
#    },
        

})

#-------------------------------
#            misc.
#-------------------------------

# These variables define the psana environment for parallelization
# These really shouldn't need to change
PS_SRV_NODES = 3
PS_EB_NODES = 3
