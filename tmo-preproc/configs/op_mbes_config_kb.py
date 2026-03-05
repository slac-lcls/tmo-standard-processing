
# ----------------------------------------------------------------
#        MBES Outer Product Accumulator Configuration File
# ----------------------------------------------------------------

#-----Modify output-----
#Suffix for op accum file
suffix = 'no_bin'

#-----Set binning parameters-----

#Type of binning to perform : None --- dont include binning from any parameter or motor 
#'scanvar' --- look at the motor being scanned from the scantab.h5 file e.g., 'hf_w'
#'parameter' --- bin from a parameter from the scan tab e.g., 'gmd'
# You can pass a list of parameters or just a single string
bin_type = None

#(b0: lower bound of binning parameter region,
# b1: upper bound of binning parameter region,
#  n: Number of bins to sort data into. Set None for autodetection from scantab.)
# If you have a list of bin_types you should define a list of tuples for each bin, but if you only give
#       one tuple, it will apply that tuple to everything 
bins = (None, None, None)

#Parsing on event codes, 1 for on or 0 for off.
evrs = 0

#Number of folds to be generated for each bin
#Set 1 for off
folds_num = 1

#-----Set op accum parameters-----

# this is the configuration that has everything in it (inner (B) and outer (D) MBES and itof spectrum (F)), 
# reduce it down for more reliable performance and memory resources
opconfig = {"keymap":{'A':'fzp','B':'hsd_0','D':'hsd_1','I':'gmd','J':'xgmd'}, 
            "regnames":["A",'D','AtA', 'AtD',"I",'ItI','ItD',"J",'JtJ','JtD'],
             "chunk_size":100,
             }

#ROI for Ion ToF HSDs
ITOF_roi = (0, 15_000)

#ROI for Electron ToF axis in HSD indicies (start, stop, downbin factor)
ETOF_roi = (0, 9_000, 8)

#ROI on FZP, reject other shots (start, stop)
#Setting to None skips this feature
FZP_reject_roi = None

