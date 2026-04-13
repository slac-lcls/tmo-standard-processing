# ----------------------------------------------------------------
#        MRCO Outer Product Accumulator Configuration File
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
evrs = 1

#Number of folds to be generated for each bin
folds_num = 1

#-----Set op accum parameters-----

# this is the configuration that has everything in it (inner (B) and outer (D) MBES and itof spectrum (F)), 
# reduce it down for more reliable performance and memory resources
opconfig = {"keymap":{'A':'fzp','H':'wav8_2','I':'gmd','J':'xgmd','K':'hsd_0','L':'hsd_22','M':'hsd_45','N':'hsd_67','O':'hsd_90','P':'hsd_112','Q':'hsd_135',
                      'R':'hsd_157','S':'hsd_180','T':'hsd_202','U':'hsd_225','V':'hsd_247','W':'hsd_270','X':'hsd_292','Y':'hsd_315','Z':'hsd_337'}, 
            #Regnames for Covariance 
            #  "regnames":['I', 'J', 'K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'S', 'T', 'U', 'V', 'W', 'X', 'Y', 'Z',
            #               'ItI', 'ItJ', 'ItK', 'ItL', 'ItM', 'ItN', 'ItO', 'ItP', 'ItQ', 'ItR', 'ItS', 'ItT', 'ItU',
            #                 'ItV', 'ItW', 'ItX', 'ItY', 'ItZ', 'JtJ', 'JtK', 'JtL', 'JtM', 'JtN', 'JtO', 'JtP', 'JtQ',
            #                   'JtR', 'JtS', 'JtT', 'JtU', 'JtV', 'JtW', 'JtX', 'JtY', 'JtZ', 'KtK', 'KtL', 'KtM', 'KtN',
            #                     'KtO', 'KtP', 'KtQ', 'KtR', 'KtS', 'KtT', 'KtU', 'KtV', 'KtW', 'KtX', 'KtY', 'KtZ', 'LtL',
            #                       'LtM', 'LtN', 'LtO', 'LtP', 'LtQ', 'LtR', 'LtS', 'LtT', 'LtU', 'LtV', 'LtW', 'LtX', 'LtY',
            #                         'LtZ', 'MtM', 'MtN', 'MtO', 'MtP', 'MtQ', 'MtR', 'MtS', 'MtT', 'MtU', 'MtV', 'MtW', 'MtX',
            #                           'MtY', 'MtZ', 'NtN', 'NtO', 'NtP', 'NtQ', 'NtR', 'NtS', 'NtT', 'NtU', 'NtV', 'NtW', 'NtX',
            #                             'NtY', 'NtZ', 'OtO', 'OtP', 'OtQ', 'OtR', 'OtS', 'OtT', 'OtU', 'OtV', 'OtW', 'OtX', 'OtY',
            #                               'OtZ', 'PtP', 'PtQ', 'PtR', 'PtS', 'PtT', 'PtU', 'PtV', 'PtW', 'PtX', 'PtY', 'PtZ', 'QtQ',
            #                                 'QtR', 'QtS', 'QtT', 'QtU', 'QtV', 'QtW', 'QtX', 'QtY', 'QtZ', 'RtR', 'RtS', 'RtT', 'RtU',
            #                                   'RtV', 'RtW', 'RtX', 'RtY', 'RtZ', 'StS', 'StT', 'StU', 'StV', 'StW', 'StX', 'StY', 'StZ',
            #                                     'TtT', 'TtU', 'TtV', 'TtW', 'TtX', 'TtY', 'TtZ', 'UtU', 'UtV', 'UtW', 'UtX', 'UtY', 'UtZ',
            #                                       'VtV', 'VtW', 'VtX', 'VtY', 'VtZ', 'WtW', 'WtX', 'WtY', 'WtZ', 'XtX', 'XtY', 'XtZ', 'YtY',
            #                                         'YtZ', 'ZtZ'],
            #Regnames for Spooktroscopy
            # "regnames":['A', 'I', 'J', 'K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'S', 'T', 'U', 'V', 'W', 'X', 'Y', 'Z'
            #              , 'AtA', 'AtI', 'AtJ', 'AtK', 'AtL', 'AtM', 'AtN', 'AtO', 'AtP', 'AtQ', 'AtR', 'AtS', 'AtT', 'AtU', 'AtV', 'AtW', 'AtX', 'AtY', 'AtZ'
            #              , 'ItI', 'JtJ', 'KtK', 'LtL', 'MtM', 'NtN', 'OtO', 'PtP', 'QtQ', 'RtR', 'StS', 'TtT', 'UtU', 'VtV', 'WtW', 'XtX', 'YtY', 'ZtZ'
            #              ],
            #Regnames for Scanning
            "regnames":['H', 'I', 'J', 'K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'S', 'T', 'U', 'V', 'W', 'X', 'Y', 'Z'], 
            "chunk_size":100,
             }


#ROI on ToF axis for electron spectrometer in HSD indicies (start, stop, downbin factor)
ETOF_roi = (1_000, 6_000, 1)

#ROI on FZP, reject other shots (start, stop)
#Setting to None skips this feature
FZP_reject_roi = None

#-----Irrelevant parameters-----
ITOF_roi = (0, 15_000)