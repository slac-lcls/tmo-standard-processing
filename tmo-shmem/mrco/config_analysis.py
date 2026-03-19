import numpy as np

callback_rate = 1  # how often to send data to the callback function

# experiment_name,run_number = 'tmol1043723', 324 # run with streaking
#experiment_name,run_number = 'tmox1009623', 285 # good laser run 
# experiment_name, run_number = 'tmo100850024', 298 # MBES scan run w/ obvious time dependence
# experiment_name, run_number = 'tmo100850024',  164 # static run w/ obvious time dependence
# experiment_name,run_number = 'tmo101347625',4 # test run from the MRCO commission from run 26
experiment_name, run_number = 'tmo101347625',87 # jitter measurement from timing commission for run 26

ds_kwarts = {}

# scan variable setup
scan_run = False


perform_fzp_cc_q = False
fzp_avg = 0

# set up event sequencing
# ~ list of tuples:
# ("small-data dictionary entry", True sequence)

duck_seq  = [("evr",280),("evr",282),("dest",4)]
goose_seq = [("evr",281),("evr",282),("dest",4)]


"""ATM analysis configuration"""
perform_ATM_q = True   # flag to perform ATM analysis, can make things slow~ whole procedure is about 2 milliseconds...
tt_gdlim = 0.00 # minimum gmd energy (in microjoules) to plot stuff for the ATM ~ will still do the analysis, this is just for looking at the traces where there'll likely be an edge
ATMcnfg = {
        'gauss_sgm':25,
        'dark_baseline':10,
        'roll_rate':0.1,
        'min_xgmd':tt_gdlim,
        'evt_mistime':281,
        'evt_IRon':282,
        'ROI_IRcutoff':0.05
        }
atm_epos_edges = [0,2048,10]
atm_eheight_edges = [0,1,0.05]
atm_esnr_edges = [0,10,0.5]


gmd_edges = [50,100,10]
xgmd_edges = [0,100,1]

perform_hf_q = True
hsd_slct = np.linspace(0,360-22.5,16,dtype=int)
#hsd_slct = [292, 225, 90, 315, 337, 157, 67, 180, 22, 0, 112, 135, 202, 270]
# hsd_slct = [0,1]
hsd_fex_max_edges = [0,500,1]
hsd_hf_heights_edges = [-10,500,1]
hf_cnfg = {'height':40,'prominence':30, 'distance':10}
hits_per_shot_edges = [0,20,1]

# etof_edges = [0,2*10**-6,0.0005*10**-6]
etof_edges = [0,59_400,10]

det_fail_readback = True
rate_readback = True


tmo_dest = 4