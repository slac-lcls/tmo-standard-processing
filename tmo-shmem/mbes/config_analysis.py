import numpy as np

callback_rate = 1

experiment_name = 'tmo100850024'
run_number = 164 # static run w/ obvious time dependence
# run_number = 298 # scan run w/ obvious time dependence
ds_kwarts = {'max_events' : 500_000}

# scan variable setup
scan_run = False


perform_fzp_cc_q = True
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
atm_esnr_edges = [0,100,0.5]


gmd_edges = [50,350,10]
xgmd_edges = [10,50,2]

perform_hf_q = True
hsd_slct = [0, 1, 2]
hsd_fex_max_edges = [0,500,1]
hsd_hf_heights_edges = [-10,500,1]
hf_cnfg = {'height':50,'prominence':100, 'distance':10}
hits_per_shot_edges = [0,20,1]
AtA_cov_roi = [(800,1000),(1200,1400)]

etof_edges = [0,20000,10]


tmo_dest = 4

det_fail_readback = False
rate_readback = True

pv_correction_q = True
