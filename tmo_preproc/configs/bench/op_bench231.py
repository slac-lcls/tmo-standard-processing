"""Benchmark op config for tmo101204825 r231 (MRCO, bench campaign).

16-tof covariance load per op_mrco's pattern: fzp (800 px) crossed against
binned hit times of every mrco tof — 16 At{tof} matrices of 800x250 plus AtA.
This is the accumulator-heavy case ("XtY contingent on upstream", issue #41).
"""
import numpy as np
from collections import OrderedDict
from tmo_preproc.configs.config_utils import gen_hsd_padding
from tmo_preproc.configs.bench.preproc_tab_ladder231 import MRCO_CHANNELS_ALL

v = 'bench231'
folds_num = 1
frac_tab = 0

PSDSKwargs = {'max_events': 100_000}

TOF_KEYS = ['K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R',
            'S', 'T', 'U', 'V', 'W', 'X', 'Y', 'Z']

opconfig = {
    'keymap': {
        'A': {'key': 'fzp',
              'method': 'slice',
              'args': slice(0, 800)},
        'I': {'key': 'gmd'},
        'J': {'key': 'xgmd'},
    },
    'regnames': ['A', 'I', 'J', 'AtA'] + TOF_KEYS + [f'At{k}' for k in TOF_KEYS],
}
for ch, key in zip(MRCO_CHANNELS_ALL, TOF_KEYS):
    opconfig['keymap'][key] = {'key': f'var_mrco_padded_times_{ch}',
                               'method': 'hsd_bin',
                               'args': (0, 10_000, 40)}

filters = [
    {'key': 'evr_282', 'comp_to': 1},  # evr_136 never fires on these runs
]

bins = []

dets = OrderedDict({
    'gmd': {
        'scale': 1,
        'break_bool': True,
        'analyzer': 'GMD_Analyzer',
        'padding': -1,
        'method_info': ('gmd', 'raw', 'milliJoulesPerPulse'),
    },
    'xgmd': {
        'scale': 1,
        'break_bool': True,
        'analyzer': 'GMD_Analyzer',
        'padding': -1,
        'method_info': ('xgmd', 'raw', 'milliJoulesPerPulse'),
    },
    'evr': {
        'evrs': [136, 280, 281, 282],
        'break_bool': True,
        'analyzer': 'Timing_Analyzer',
        'padding': np.ones(288) * -1,
        'method_info': ('timing', 'raw', 'eventcodes'),
    },
    'fzp': {
        'return_waveform': True,
        'roi': (600, 1400),
        'accumulation_cnfg': {},
        'plotting_cnfg': {'avg_N': 3},
        'break_bool': True,
        'cc_cnfg': {'margin': 200, 'pattern_period': 8, 'midpoint': 1024},
        'analyzer': 'Piranha_Analyzer',
        'padding': np.ones(2048) * -1,
        'method_info': ('fzp_piranha', 'raw', 'raw'),
    },
    'mrco_padded': {
        'return_waveform': True,
        'channels': MRCO_CHANNELS_ALL,
        'roi': (0, 29680),
        'integrate': None,
        'break_bool': True,
        'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
        'invert_waveform': False,
        'analyzer': 'HSD_Analyzer',
        'padding': gen_hsd_padding(MRCO_CHANNELS_ALL, 29700),  # nominal 5000 ns gate
        'method_info': ('mrco_hsd', 'raw', 'padded'),
    },
})

PS_SRV_NODES = 3
PS_EB_NODES = 3
