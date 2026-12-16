
#-------------------------------
#       Import Statements
#-------------------------------

from collections import OrderedDict
import importlib

gen_cnfg = importlib.import_module('tmo_preproc.configs.general_config')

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
 
 
    'gmd': {
        **gen_cnfg.gmd_cnfg,
        'method_info': ('gmd', 'raw', 'milliJoulesPerPulse'),

    },
    
    'xgmd': {
        **gen_cnfg.xgmd_cnfg,
        'method_info': ('xgmd', 'raw', 'milliJoulesPerPulse'),
    },

    'evr': {
        'evrs':[136, 280, 281, 282],
        **gen_cnfg.eventcodes_cnfg
    },

    'dream_l': {
        
        **gen_cnfg.dream_l_cnfg, #change to mbes_padded_cnfg if you want to see FEX
        'reconstruction': 'sorter',  # 'hitfinder' (dld_shf) or 'sorter' (RoentDek dld)

    },

})


#-------------------------------
#            misc.
#-------------------------------

# These variables define the psana environment for parallelization
# These really shouldn't need to change
PS_SRV_NODES = 15
PS_EB_NODES = 5