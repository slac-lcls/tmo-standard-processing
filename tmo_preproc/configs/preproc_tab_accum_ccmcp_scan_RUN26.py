from collections import OrderedDict

mode = 'shmem'

dets = OrderedDict({
#    'gmd': {
#            'scale':1,
#             'break_bool':True,
#             'analyzer':'GMD_Analyzer',
#                         'accumulation_cnfg': {
#                            'edges' : [0,0.05,0.001]
#                },
#             'method_info': ('gmd', 'raw', 'energy')
#
#    },
#    
#
    
    'ccmcp_waveforms': {
        'return_waveform': True,
        'channels': [1],
        'roi': (0, 5485),
        'integrate': None,
        'accumulation_cnfg': {
                'hsd_max_edges':      [0,4096,10],
                'times_edges':        [0,2*10**-6,0.001*10**-6],
                'peak_heights_edges': [0,4096,10],
                'xgmd_edges' :        [0,0.05,0.001],
                            },
        'plotting_cnfg' : 
            {},
        'break_bool': False,
        'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
        'invert_waveform': False,
        'analyzer': 'HSD_scan_Analyzer',
        'method_info': 
            ('ccmd_hsd', 'raw', 'waveforms'),
   },


})

