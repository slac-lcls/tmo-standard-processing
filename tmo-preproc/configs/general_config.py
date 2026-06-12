#General Processing

scan_cnfg = {'analyzer':'scan_Analyzer'}

gmd_cnfg = {'scale':1,
            'break_bool':True,
            'analyzer':'GMD_Analyzer',
            # 'method_info': ('gmd', 'raw', 'milliJoulesPerPulse')}
            'method_info': ('xgmd', 'raw', 'energy')}

xgmd_cnfg = {'scale':1,
             'break_bool':True,
             'analyzer':'GMD_DuckGoose_Analyzer',
            #  'method_info': ('xgmd', 'raw', 'milliJoulesPerPulse')}
             'method_info': ('xgmd', 'raw', 'energy')}

eventcodes_cnfg = {'break_bool':True,
                   'analyzer':'Timing_Analyzer',
                   'method_info': ('timing', 'raw', 'eventcodes')}

destination_cnfg = {'analyzer':'Timing_Analyzer',
                    'method_info': ('timing', 'raw', 'destination')}

EPICS_cnfg = {'break_bool':False,
              'analyzer': 'EPICS_Analyzer'}

#Multiendstation Detectors

fzp_cnfg = {'break_bool':False,
                    'cc_cnfg': {'margin':200, 'pattern_period':8, 'midpoint':1024},
                    'analyzer': 'Piranha_Analyzer',
                    'method_info': ('fzp_piranha', 'raw', 'raw')}

wav8_ip1_cnfg = {'break_bool': True,
                    'analyzer': 'wav8_Analyzer',
                    'method_info': ('laser_wav8_ip1', 'raw', 'raw_all')}

wav8_ip2_cnfg = {'break_bool': True,
                    'analyzer': 'wav8_Analyzer',
                    'method_info': ('laser_wav8_ip2', 'raw', 'raw_all')}

atm_ip1_cnfg = {'break_bool': True,
                    'tmo_dest': [('evr', 136)],
                    'ATMcnfg': {'gauss_sgm':25,
                                'dark_baseline':10,
                                'roll_rate':0.1,
                                'min_xgmd':0.0,
                                'evt_mistime':281,
                                'evt_IRon':282,
                                'ROI_IRcutoff':0.05},
                    'analyzer': 'ATMAnalyzer_SMD',
                    'method_info': [('atm_piranha_ip1', 'raw', 'raw')]
                   }

atm_ip2_cnfg = {'break_bool': True,
                    'tmo_dest': [('evr', 136)],
                    'ATMcnfg': {'gauss_sgm':25,
                                'dark_baseline':10,
                                'roll_rate':0.1,
                                'min_xgmd':0.0,
                                'evt_mistime':281,
                                'evt_IRon':282,
                                'ROI_IRcutoff':0.05},
                    'analyzer': 'ATMAnalyzer_SMD',
                    'method_info': [('atm_piranha_ip2', 'raw', 'raw')]
                   }

#HSDS

#MRCO

mrco_raw_cnfg = {'break_bool': False,
                    'hf_cnfg': {'height': 50, 'prominence': 20, 'distance': 10},
                    'invert_waveform': False,
                    'analyzer': 'HSD_Analyzer',
                    'method_info': ('mrco_hsd', 'raw', 'waveforms')}

mrco_padded_cnfg = {'break_bool': False,
                    'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
                    'invert_waveform': False,
                    'analyzer': 'HSD_Analyzer',
                    'method_info': ('mrco_hsd', 'raw', 'padded')}

ccm0_raw_cnfg = {'break_bool': False,
                    'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
                    'invert_waveform': False,
                    'analyzer': 'HSD_Analyzer',
                    'method_info': ('ccm0_hsd', 'raw', 'waveforms')}

#MBES

mbes_raw_cnfg = {'break_bool': True,
                    'hf_cnfg': {'height': 50, 'prominence': 20, 'distance': 10},
                    'invert_waveform': True,
                    'analyzer': 'HSD_Analyzer',
                    'method_info': ('mbes_hsd', 'raw', 'waveforms')}

mbes_padded_cnfg = {'break_bool': True,
                    'hf_cnfg': {'height': 50, 'prominence': 20, 'distance': 10},
                    'invert_waveform': True,
                    'analyzer': 'HSD_Analyzer',
                    'method_info': ('mbes_hsd', 'raw', 'padded')}

#ITOF

itof_raw_cnfg = {
        'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
        'break_bool': True,
        'invert_waveform': True,
        'method_info': 
            ('itof_hsd', 'raw', 'waveforms'),
}

