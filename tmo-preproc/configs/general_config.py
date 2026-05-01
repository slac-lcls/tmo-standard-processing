# ----------------------------------------------------------------
#          TMO Preprocessing General Configuration File
# ----------------------------------------------------------------


scan_cnfg = {'analyzer':'scan_Analyzer'}

#-----ATM Parameters-----

#Parameters for ATM Analysis
ATM_cnfg ={
        'tmo_dest': [('evr',136)],
        'ATMcnfg':
            {'gauss_sgm':25,
            'dark_baseline':10,
            'roll_rate':0.1,
            'min_xgmd':0.0,
            'evt_mistime':281,
            'evt_IRon':282,
            'ROI_IRcutoff':0.05},
            'analyzer' : 'ATMAnalyzer_SMD'
}


gmd_cnfg = {'scale':1,
            'break_bool':True,
            'analyzer':'GMD_Analyzer'}

xgmd_cnfg = {'scale':1,
             'break_bool':True,
             'analyzer':'GMD_Analyzer'}

eventcodes_cnfg = {'break_bool':True,
                   'analyzer':'Timing_Analyzer'}

destination_cnfg = {'analyzer':'Timing_Analyzer'}

wav8_cnfg = {'break_bool': True, 
                 'analyzer': 'wav8_Analyzer'}

mrco_waveforms_cnfg = {'break_bool': False,
                      'hf_cnfg': {'height': 50, 'prominence': 20, 'distance': 10},
                      'invert_waveform': False,
                      'analyzer': 'HSD_Analyzer'}

fzp_cnfg = {'break_bool':False,
           'cc_cnfg': {'margin':200, 'pattern_period':8, 'midpoint':1024},
            'analyzer': 'PiranhaAnalyzer'
           }



