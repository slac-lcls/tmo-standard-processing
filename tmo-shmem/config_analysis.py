import numpy as np

callback_rate = 1  # how often to send data to the callback function

# experiment_name, run_number, endstation,hsd_slct = 'tmo101633026', 27, 'mrco',[0,22,45,67,90,112,135,157,180,202,225,247,270,292,315,337]
# experiment_name, run_number, endstation, hsd_slct = 'tmo100850024', 298, 'mbes',[0,1]
experiment_name, run_number, endstation, hsd_slct = 'tmo101633026', 199, 'mrco',[0,22,45,67,90,112,135,157,180,202,225,247,270,292,315,337]

waveform_method = 'padded' # "waveforms" or "padded"
wav8_hsd_slct = [0,2]


det_slct = [("hsd_padded",False),
            ("evr",True),
            ("xgmd_energy",False),
            ("gmd_energy",False),
            ("dest",False),
            ("imtt",True),
            ("fzp",False)]


ds_kwarts = {}

# scan variable setup
scan_run = False


perform_fzp_cc_q = False
fzp_avg = 0

# set up event sequencing
# ~ list of tuples:
# ("small-data dictionary entry", True sequence)

duck_seq  = [("evr",280),("evr",282)]
goose_seq = [("evr",281),("evr",282)]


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
atm_eheight_edges = [0,2,0.01]
atm_esnr_edges = [0,20,0.1]


gmd_edges = [-20,200,1]
xgmd_edges = [-20,200,1]

perform_hf_q = True
hsd_fex_max_edges = [0,500,1]
hsd_hf_heights_edges = [-10,500,1]
hf_cnfg = {'height':40,'prominence':30, 'distance':10}
hits_per_shot_edges = [0,20,1]

etof_edges = [0,10_000,25]

det_fail_readback = False
rate_readback = False


pv_correction = True