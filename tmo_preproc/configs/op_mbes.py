# 
# 
#
# ███╗   ███╗██████╗ ███████╗███████╗     ██████╗ ██████╗      ██████╗ ██████╗ ███╗   ██╗███████╗██╗ ██████╗ 
# ████╗ ████║██╔══██╗██╔════╝██╔════╝    ██╔═══██╗██╔══██╗    ██╔════╝██╔═══██╗████╗  ██║██╔════╝██║██╔════╝ 
# ██╔████╔██║██████╔╝█████╗  ███████╗    ██║   ██║██████╔╝    ██║     ██║   ██║██╔██╗ ██║█████╗  ██║██║  ███╗
# ██║╚██╔╝██║██╔══██╗██╔══╝  ╚════██║    ██║   ██║██╔═══╝     ██║     ██║   ██║██║╚██╗██║██╔══╝  ██║██║   ██║
# ██║ ╚═╝ ██║██████╔╝███████╗███████║    ╚██████╔╝██║         ╚██████╗╚██████╔╝██║ ╚████║██║     ██║╚██████╔╝
# ╚═╝     ╚═╝╚═════╝ ╚══════╝╚══════╝     ╚═════╝ ╚═╝          ╚═════╝ ╚═════╝ ╚═╝  ╚═══╝╚═╝     ╚═╝ ╚═════╝ 
#                                                                                                        
#
# Configuration file for the outer product accumulator for the magnetic bottle endstation
# This file prepares the outer product accumulator for analysis for the MBES endstation
# This file should be edited pretty heavily to steer the op in the right direction
# More information is found in the documentation:
# docs.google.com/document/d/1Ty1YtJac5oPWgrbKg4IphF8r4J4mgb3eygWby-M6Zjk/edit?tab=t.9pd0s57rduqf
                                                                    


#-------------------------------
#       Import Statements
#-------------------------------

from collections import OrderedDict
import importlib
import numpy as np

gen_cnfg = importlib.import_module('tmo_preproc.configs.general_config')

from tmo_preproc.configs.config_utils import fzp_reject_roi




#-------------------------------
#       Header Arguments
#-------------------------------

# Change this variable to change the corresponding suffix of the output *.h5 file
# This is important for version control and identification

v = 'et_cf4'


# This argument sets up folding in the outer product accumulator
# If folds_num > 1 then it generates that many "folds," which are randomly distributed data sets of each bin
# For example, folds_num = 10 makes 10 "folds" that are subsets of the full data set generated without replacement
# If folds_num = 1, then folding is turned off
# This argument is optional. If folds_num is not included, it will default to 1
folds_num = 1

# This argument sets up tabulation in the outer product accumulator
# If frac_tab > 0, then it tabulates the 'regnames' specified in the opconfig shot to shot
# These are saved in a separate file in the output destination, but there is a hard link included in the file itself
# If frac_tab = 0, then tabulation is turned off
# This argument is optional. If frac_tab is not included, it will default to 0
frac_tab = 0

# Arguments to be passed to ps.DataSource
# Typically used for development, I wouldn't be concerned with this argument if you're not familiar with it.
PSDSKwargs = {}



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

        'B': {'key': 'var_mbes_raw_times_0', 
              'method': 'hsd_bin', 
              'args': (3350*5, 8000*5, 1)},


        'D': {'key': 'var_mbes_raw_times_1', 
              'method': 'hsd_bin', 
              'args': (16750, 30000, 1)},

        'F': {'key': 'var_itof_raw_times_0',
             'method': 'hsd_bin',
             'args': (1000*5, 8000*5, 1)
        },

        # 'H': {'key': 'wav8_ip1_cfd_2',
        #       'method': 'bin',
        #       'args': (0, 256, 512)},

        'I': {'key': 'gmd'},

        'J': {'key': 'xgmd'}
        },

    # regnames define what quantities should be accumulated for the output
    # The quantities MUST be defined in the keymap
    # There are three options: 
    #    * Q : run average of a quantity
    #    * QtQ : run average outer product of two variables
    #    * QQQ : run average 3D outer product of three variables

    'regnames': [
                # 'A', "B", 
                'D', 'I', "F", "J",
                # "AtA","BtB",
                # "AtB",
                # "DtA","DtB",
                # "ItA","ItB",
                # "FtA","FtB",
                # "JtA","JtB",
                "DtD", "ItI", "FtF", "JtJ",
                'AtD', 'AtI', "AtF", "AtJ",
                "DtI", "DtF", "DtJ",
                "ItD", "ItF", "ItJ",
                "FtD", "FtI", "FtJ", 
                "JtD", "JtI", "JtF", 
                ]
}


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
    {'key': 'evr_136', 'comp_to': 1},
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
    # {'key': 'atm_ip1_delay', 'spec': (0.5e-12, 2.2e-12, 10)},
    # {'key': 'gmd', 'spec': 'quantile', 'args': 5},
    # {'key': 'gmd', 'spec': 'quantile', 'args': 5},
    # {'key': 'hf_w', 'spec': 'scantab'},
    # {'key': 'scanvar', 'spec': 'scantab'},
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

    #DO NOT CHANGE THIS KEY NAME!!!
    'scan_var': {
        **gen_cnfg.scan_cnfg
    },

    'fzp': {
        'return_waveform': True,
        'roi': (0, 2048),
        'com': False,
        # 'gauss_fit': {'return_spec': False},
        **gen_cnfg.fzp_cnfg
    },

    # 'wav8_ip1': {
    #     'return_waveform': False,
    #     'channels': [0,2],
    #     **gen_cnfg.wav8_ip1_cnfg
    # },

    # 'atm_ip1': {
    #     'return_ATM_rc': True,
    #     'return_all_data': True,
    #     **gen_cnfg.atm_ip1_cnfg,
    #     **gen_cnfg.ip1_delay_MixIn,
    # },
    
    'dest': {
        **gen_cnfg.destination_cnfg
    },

    'mbes_raw': {
        'return_waveform': True,
        'channels': [0, 1],
        'roi': None,
        'integrate': None,
        **gen_cnfg.mbes_waveforms_cnfg
    },

    'mbes_padded': {
        'return_waveform': True,
        'channels': [0, 1],
        'roi': None,
        'integrate': None,
        **gen_cnfg.mbes_padded_cnfg
    },

    'itof_raw': {
        'return_waveform': True,
        'channels': [0],
        'roi': None,
        'integrate': None,
        **gen_cnfg.itof_waveforms_cnfg
    },

    'itof_padded': {
        'return_waveform': True,
        'channels': [0],
        'roi': None,
        'integrate': None,
        **gen_cnfg.itof_padded_cnfg,
    }

})


#-------------------------------
#            misc.
#-------------------------------

# These variables define the psana environment for parallelization
# These really shouldn't need to change
PS_SRV_NODES = 3
PS_EB_NODES = 3
