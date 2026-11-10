"""Ralph HSD loop config: MBES tmo100850024 r298, HSD_DuckGoose_Analyzer on channel 1, FEX
padded, 5,485-sample roi, hit finding, waveform output, per-shot accumulation.

This is the bench ladder L4 shape minus fzp/atm. It exercises the subclass chain
HSD_DuckGoose -> HSD_xgmd -> HSD_Analyzer plus return_waveform and accumulation_cnfg, which
r231 does not. Loadable by hsd_bench.py and by tab.py via the path form of -c.
"""
import os
from collections import OrderedDict

EXPERIMENT = 'tmo100850024'
RUN = 298

dets = OrderedDict({
    'gmd': {
        'scale': 1,
        'break_bool': True,
        'analyzer': 'BLD_Analyzer',
        'accumulation_cnfg': {'edges': [0, 0.05, 0.001]},
        'method_info': ('gmd', 'raw', 'milliJoulesPerPulse'),
    },
    'xgmd': {
        'scale': 1,
        'break_bool': True,
        'analyzer': 'GMD_DuckGoose_Analyzer',
        'accumulation_cnfg': {
            'duck_goose_seq': [
                [('dest', 4), ('evr', 280)],  # duck
                [('dest', 4), ('evr', 281)],  # goose
            ],
            'edges': [0, 0.05, 0.001],
        },
        'method_info': ('xgmd', 'raw', 'milliJoulesPerPulse'),
    },
    'evr': {
        'evrs': [136, 280, 281, 282],
        'break_bool': True,
        'analyzer': 'Timing_Analyzer',
        'method_info': ('timing', 'raw', 'eventcodes'),
    },
    'mbes_padded': {
        'return_waveform': True,
        'channels': [1],
        'roi': (0, 5485),
        'integrate': None,
        'accumulation_cnfg': {
            'hsd_max_edges': [0, 4096, 10],
            'times_edges': [0, 2e-6, 0.001e-6],
            'peak_heights_edges': [0, 4096, 10],
            'xgmd_edges': [0, 0.05, 0.001],
            'duck_goose_seq': [[('dest', 4), ('evr', 280)],
                               [('dest', 4), ('evr', 281)]],
        },
        'plotting_cnfg': {},
        'break_bool': False,
        'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
        'invert_waveform': True,
        'analyzer': 'HSD_DuckGoose_Analyzer',
        'method_info': ('mbes_hsd', 'raw', 'padded'),
    },
})

PS_EB_NODES = 3
PS_SRV_NODES = 3
batch_size = 1000
v = os.environ.get('TAB_SUFFIX', 'ralph_hsd298')
