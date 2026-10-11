from collections import OrderedDict

mode = 'shmem'
events_per_callback = 1
batch_size = 1
write_csv = False

dets = OrderedDict({

#     'mbes_padded': {
#         'return_waveform': True,
#         'channels': [0,1],
#         'roi': (0, 11880),
#         'integrate': None,
#         'accumulation_cnfg': {
#                 'hsd_max_edges':      [0,4096,10],
#                 'times_edges':        [0,2*10**-6,0.001*10**-6],
#                 'peak_heights_edges': [0,4096,10],
#                             },
#         'plotting_cnfg' : 
#             {},
#         'break_bool': True,
#         'invert_waveform': True,
#         'analyzer': 'HSD_Analyzer',
#         'method_info': 
#             ('mbes_hsd', 'raw', 'padded'),
#    },

#     'mbes_padded': {
#         'return_waveform': True,
#         'channels': [1],
#         'roi': (0, 5485),
#         'integrate': None,
#         'accumulation_cnfg': {
#                 'hsd_max_edges':      [0,4096,10],
#                 'times_edges':        [0,2*10**-6,0.001*10**-6],
#                 'peak_heights_edges': [0,4096,10],
#                 'xgmd_edges' :        [0,0.05,0.001],
#                 'duck_goose_seq' :  [[('dest', 4), ('evr', 280)], # duck sequence
#                                      [('dest', 4), ('evr', 281)]] # goose sequence
#                             },
#         'plotting_cnfg' : 
#             {},
#         'break_bool': False,
#         'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
#         'invert_waveform': True,
#         'analyzer': 'HSD_DuckGoose_Analyzer',
#         'method_info': 
#             ('mbes_hsd', 'raw', 'padded'),
#    },


    'fzp': {
        'return_waveform': True,
        'roi': (600, 1400),
        'accumulation_cnfg': {},
        'plotting_cnfg': {
        'avg_N': 3,
    },
        'break_bool':False,
        'cc_cnfg': {'margin':200, 'pattern_period':8, 'midpoint':1024},
        'analyzer': 'Piranha_Analyzer',
        'method_info': ('fzp_piranha', 'raw', 'raw')
    },


})

