"""Ablation-ladder config for tmo100850024 r298 (bench campaign).

Stanzas lifted from preproc_tab_accum_mbes_RUN24 (same detector names),
offline mode. The BENCH_DETS env var selects which detectors run, so one
config serves every rung of the ladder:

  BENCH_DETS=gmd,xgmd,evr                    # L1 scalars
  BENCH_DETS=gmd,xgmd,evr,fzp                # L2 + fzp readout/correction
  BENCH_DETS=gmd,xgmd,evr,fzp,atm_ip1        # L3 + ATM edge finding
  BENCH_DETS=gmd,xgmd,evr,fzp,atm_ip1,mbes_padded   # L4 + hsd hit finding

Unset BENCH_DETS = all detectors (full pipeline).
"""
from collections import OrderedDict
import importlib
import os

gen_cnfg = importlib.import_module('tmo_preproc.configs.general_config')

_all_dets = OrderedDict({
    'gmd': {
        'scale': 1,
        'break_bool': True,
        'analyzer': 'GMD_Analyzer',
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
        **gen_cnfg.eventcodes_cnfg,
    },

    'fzp': {
        'return_waveform': True,
        'roi': (600, 1400),
        'accumulation_cnfg': {},
        'plotting_cnfg': {'avg_N': 3},
        'break_bool': False,
        'cc_cnfg': {'margin': 200, 'pattern_period': 8, 'midpoint': 1024},
        'analyzer': 'Piranha_Analyzer',
        'method_info': ('tmo_fzppiranha', 'raw', 'raw'),
    },

    'atm_ip1': {
        'return_ATM_rc': True,
        'return_all_data': True,
        'accumulation_cnfg': {
            'epos_edges': [0, 2048, 1],
            'eheight_edges': [0, 0.5, 0.01],
            'esnr_edges': [0, 5, 0.25],
            'xgmd_edges': [0, 0.05, 0.001],
        },
        'plotting_cnfg': {'xgmd_lim': 0},
        'break_bool': True,
        'tmo_dest': [('dest', 4)],
        'ATMcnfg': {'gauss_sgm': 25,
                    'dark_baseline': 10,
                    'roll_rate': 0.1,
                    'min_xgmd': 0.0,
                    'evt_mistime': 281,
                    'evt_IRon': 282,
                    'ROI_IRcutoff': 0.05},
        'analyzer': 'ATMAnalyzer_SMD',
        'method_info': ('tmo_atmpiranha', 'raw', 'raw'),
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

_selected = os.environ.get('BENCH_DETS', '')
if _selected:
    _keys = [k.strip() for k in _selected.split(',') if k.strip()]
    dets = OrderedDict({k: _all_dets[k] for k in _keys})
else:
    dets = _all_dets
