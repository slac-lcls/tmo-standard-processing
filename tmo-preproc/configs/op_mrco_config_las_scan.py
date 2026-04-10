# ----------------------------------------------------------------
#        MRCO Outer Product Accumulator Configuration File
# ----------------------------------------------------------------
import numpy as np

#-----Modify output-----
#Suffix for op accum file
suffix = 'las_scan'

#-----Set binning parameters-----

#Type of binning to perform : None --- dont include binning from any parameter or motor 
#'scanvar' --- look at the motor being scanned from the scantab.h5 file e.g., 'hf_w'
#'parameter' --- bin from a parameter from the scan tab e.g., 'gmd'
#'atm' --- bin on atm corrected delay
#'wav8_<channel>' --- bin on max-min of the specified wav8 channel
# You can pass a list of parameters or just a single string
bin_type ='scanvar' 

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
folds_num = 1

#-----Set op accum parameters-----

# this is the configuration that has everything in it (inner (B) and outer (D) MBES and itof spectrum (F)), 
# reduce it down for more reliable performance and memory resources
# opconfig = {"keymap":{'K':'hsd_0','L':'hsd_22','M':'hsd_45','N':'hsd_67','O':'hsd_90','P':'hsd_112','Q':'hsd_135',
#                       'R':'hsd_157','S':'hsd_180','T':'hsd_202','U':'hsd_225','V':'hsd_247','W':'hsd_270','X':'hsd_292','Y':'hsd_315','Z':'hsd_337'},
#             #Regnames for Scanning
#             "regnames":['K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'S', 'T', 'U', 'V', 'W', 'X', 'Y', 'Z'], 
#             "chunk_size":100,
#              }

detector_selection = []
hsd_slct = [0,22,45,67,90,112,135,157,180,202,225,247,270,292,315,337]
reg_selection = ['all_detectors']


#ROI on ToF axis for electron spectrometer in HSD indicies (start, stop, downbin factor)
ETOF_roi = (0, 59_400, 30)

#ROI on FZP, reject other shots (start, stop)
#Setting to None skips this feature
FZP_reject_roi = None

#-----Irrelevant parameters-----
ITOF_roi = (0, 15_000)
