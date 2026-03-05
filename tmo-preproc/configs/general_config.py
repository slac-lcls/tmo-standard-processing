# ----------------------------------------------------------------
#          TMO Preprocessing General Configuration File
# ----------------------------------------------------------------

#-----ATM Parameters-----
#Flag to perform ATM analysis
#This can make things show ~ The whole procedure is about 2 ms
perform_ATM_q = False

ATM_motor = None

#Parameters for ATM Analysis
ATMcnfg = {
        'gauss_sgm':25,
        'dark_baseline':10,
        'roll_rate':0.1,
        'min_xgmd':0.0,
        'evt_mistime':281,
        'evt_IRon':282,
        'ROI_IRcutoff':0.05
        }

#Record the reflection coefficient of the ATM trace ~ avoid doing for the entire run
record_atmRc = False

#ATM conversion parameters: Jitter = pix2fs*(pix - pix0)
pix2fs = 4.8*10**-15
pix0 = 825

#-----Hit Finding Parameters-----
#If False, hitfinding will not be done and the waveforms will be used instead. 
#This is really only intended for MRCO, but it could be used elsewhere
hitfind = True


#Hitfinding parameters to pass into scipy.signal.find_peaks
hf_cnfg = {'height': 50, 'prominence': 20, 'distance': 10}

record_hsd_hf_diagnostics = False


# ----------------------------------------------------------------
#             DO NOT TOUCH ANYTHING BELOW THIS LINE
#      IF SOMETHING IS INCORRECT, LET A TMO TEAM MEMBER KNOW
# ----------------------------------------------------------------

#Experiment number
# EXPNAME = 'tmo101347625' #MRCO Checkout
# EXPNAME = 'tmol1043723' #Streaking
# EXPNAME = 'tmol1034324' #Calegari
# EXPNAME = 'tmo100827624' #Atto Campaign 24
# EXPNAME = 'tmo100867224' #Picon
# EXPNAME = 'tmol1047024' #Artem
# EXPNAME = 'tmo100850024' # Guhrer
# EXPNAME = 'tmo101347625' #MrCO checkout run 25
# EXPNAME = 'tmox1009623' #MrCO commissioning
# EXPNAME = 'tmo101347425' #timing checkout run 25
# EXPNAME = 'tmo101347725' #DREAM Comms run 25
# EXPNAME = 'tmo101333524' #DREAM Comms run 24
# EXPNAME = 'tmo101347825' #DREAM ES
# EXPNAME = 'tmo101234325' #Poullain
# EXPNAME = 'tmo101347525' #MBES commissioning
# EXPNAME = 'tmo101235825' # worner
# EXPNAME = 'tmol1045823'
EXPNAME = 'tmo101204825'

#Path to folder containing tmo-preproc and tmo_utils
# folder_path = f'/sdf/data/lcls/ds/tmo/{EXPNAME}/results/'
# folder_path = '/sdf/home/k/kborne/dev'

folder_path = '/sdf/home/j/johntw/dev'

#psana information
PS_SRV_NODES = 3
PS_EB_NODES = 3

#Endstation ('mbes', 'mrco', 'dream')
endstation = 'mrco'

#-----Pulse Energy Calibration Parameters-----
#Two pulse two color from gmd and xgmd calibration
tptc_cnfg = {'m_pu' : 3.6824726, 'm_pr' : 4.488934, 'gmd_sub': 0.0}


#Hard cutoff on FZP
#Should not change from experiment to experiment unless under extreme conditions
FZP_roi = (500,1600)

#Arguments to pass into ps.DataSource
PSDSkwargs = {}
live_mode = True 

#True reads raw waveforms
#False reads FEX waveforms
read_raw = False

#Duck and Goose Event Codes
evrs_slct = [280,281,282] 
duck_seq  = [("evr",280),("evr",282),("dest",4)]
goose_seq = [("evr",281),("evr",282),("dest",4)]

#Readback
det_fail_readback = False

#-----Additional Metrics Parameters-----
laser = False
laser_roi = (0,10000,100)
xleap = False
