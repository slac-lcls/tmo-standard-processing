"""Benchmark op config for tmo100850024 r298 (bench campaign).

Representative covariance load: fzp (800 px after ROI) auto- and cross-
correlated against binned mbes hit times, 2 goose bins. Detector stanzas
shared with the tab ladder. PSDSKwargs caps the run at 100k events.
"""
import copy
import numpy as np
from collections import OrderedDict
from tmo_preproc.configs.bench.preproc_tab_ladder298 import _all_dets

v = 'bench298'
folds_num = 1
frac_tab = 0

PSDSKwargs = {'max_events': 100_000}

opconfig = {
    'keymap': {
        'A': {'key': 'fzp',
              'method': 'slice',
              'args': slice(0, 800)},

        'B': {'key': 'var_mbes_padded_times_1',
              'method': 'hsd_bin',
              'args': (0, 5485, 40)},

        'I': {'key': 'gmd'},

        'J': {'key': 'xgmd'},
    },
    'regnames': ['A', 'B', 'I', 'J', 'AtA', 'AtB'],
}

filters = [
    {'key': 'evr_282', 'comp_to': 1},  # evr_136 never fires on these runs
]

bins = [
    {'key': 'evr_281', 'spec': np.array([-0.5, 0.5, 1.5])},
]

from tmo_preproc.configs.config_utils import gen_hsd_padding

# op builds a run=None padding-only sample event, so every stanza needs explicit
# padding, and the DuckGoose/ATM mixins (which need a live run) are avoided —
# matching how production op configs are written.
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
        'padding': np.ones(2048) * -1,   # pre-ROI frame size; analyzer applies the ROI
        'method_info': ('tmo_fzppiranha', 'raw', 'raw'),
    },
    'mbes_padded': {
        'return_waveform': True,
        'channels': [1],
        'roi': (0, 5485),
        'integrate': None,
        'break_bool': True,
        'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
        'invert_waveform': True,
        'analyzer': 'HSD_Analyzer',
        'padding': gen_hsd_padding([1], 23760),  # r298 gate is 4000 ns
        'method_info': ('mbes_hsd', 'raw', 'padded'),
    },
})

PS_SRV_NODES = 3
PS_EB_NODES = 3
