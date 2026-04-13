# ----------------------------------------------------------------
#        MBES Outer Product Accumulator Configuration File
# ----------------------------------------------------------------
import numpy as np

#-----Modify output-----
#Suffix for op accum file
suffix = ''

#-----Set binning parameters-----

#Type of binning to perform : None --- dont include binning from any parameter or motor 
#'scanvar' --- look at the motor being scanned from the scantab.h5 file e.g., 'hf_w'
#'parameter' --- bin from a parameter from the scan tab e.g., 'gmd'
#'atm' --- bin on atm corrected delay
#'wav8_<channel>' --- bin on max-min of the specified wav8 channel
# You can pass a list of parameters or just a single string
bin_type = None

#(b0: lower bound of binning parameter region,
# b1: upper bound of binning parameter region,
#  n: Number of bins to sort data into. Set None for autodetection from scantab.)
# If you have a list of bin_types you should define a list of tuples for each bin, but if you only give
#       one tuple, it will apply that tuple to everything 
#You can pass an np array to manually define bin edges
bins = (None, None, None)

#Parsing on event codes, 1 for on or 0 for off. 2 will generate a goose for each bin.
#You can pass in a list for multiple bins, but you should only set goosing for one bin.
evrs = 0

#Number of folds to be generated for each bin
#Set 1 for off
folds_num = 10

#-----Set op accum parameters-----

# this is the configuration that has everything in it (inner (B) and outer (D) MBES and itof spectrum (F)), 
# reduce it down for more reliable performance and memory resources
opconfig = {"keymap":{'A':'fzp','B':'hsd_0','C':'fzp_autocorr','D':'hsd_1','E':'fzp_fft','F':'hsd_ion','H':'wav8_2','I':'gmd','J':'xgmd'}, 
            "regnames":['A','C', 'E', 'D', 'H', 'CtE', 'EtD', 'CtD', 'CED',  "I",'ItI', 'ItC', 'ItE', 'ItD', "J", 'JtC', 'JtE', 'JtJ', 'JtD'],
             "chunk_size":100,
             }

#ROI for Ion ToF HSDs
ITOF_roi = (0, 15_000)

#ROI for Electron ToF axis in HSD indicies (start, stop, downbin factor)
ETOF_roi = (1_800, 2_400, 600)

#ROI on FZP, reject other shots (start, stop)
#Setting to None skips this feature
FZP_reject_roi = (750, 1420)

