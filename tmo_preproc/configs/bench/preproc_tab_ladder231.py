"""Ablation-ladder base for tmo101204825 r231 (MRCO, bench campaign).

Stanzas from preproc_tab_mrco_RUN26 with r231 fixes: gmd/xgmd expose
milliJoulesPerPulse (not energy); the hsd gate is 29,680 samples. Rungs are
selected by the L*.py wrappers:

  L1  gmd + xgmd + evr
  L2  + fzp
  L3  + atm
  L4  + mrco_hsd, ALL 16 tofs, full gate, hit finding, no waveform output
  L4ch1  single tof (production RUN26 shape), no waveform output
  L4wf1  single tof with waveform output (production-exact)
"""
from collections import OrderedDict

MRCO_CHANNELS_ALL = [0, 22, 45, 67, 90, 112, 135, 157,
                     180, 202, 225, 247, 270, 292, 315, 337]

_all_dets = OrderedDict({
    'gmd': {
        'scale': 1,
        'break_bool': True,
        'analyzer': 'GMD_Analyzer',
        'method_info': ('gmd', 'raw', 'milliJoulesPerPulse'),
    },
    'xgmd': {
        'scale': 1,
        'break_bool': True,
        'analyzer': 'GMD_Analyzer',
        'method_info': ('xgmd', 'raw', 'milliJoulesPerPulse'),
    },
    'evr': {
        'evrs': [136, 280, 281, 282],
        'break_bool': True,
        'analyzer': 'Timing_Analyzer',
        'method_info': ('timing', 'raw', 'eventcodes'),
    },
    'fzp': {
        'return_waveform': True,
        'roi': (600, 1400),
        'break_bool': False,
        'cc_cnfg': {'margin': 200, 'pattern_period': 8, 'midpoint': 1024},
        'analyzer': 'Piranha_Analyzer',
        'method_info': ('fzp_piranha', 'raw', 'raw'),
    },
    'atm_ip1': {
        'return_ATM_rc': False,
        'return_all_data': False,
        'break_bool': True,
        'tmo_dest': [('evr', 136)],
        'ATMcnfg': {'gauss_sgm': 25,
                    'dark_baseline': 10,
                    'roll_rate': 0.1,
                    'min_xgmd': 0.0,
                    'evt_mistime': 281,
                    'evt_IRon': 282,
                    'ROI_IRcutoff': 0.05},
        'analyzer': 'ATMAnalyzer_SMD',
        'method_info': ('atm_piranha_ip1', 'raw', 'raw'),
    },
    'mrco_padded': {
        'return_waveform': False,
        'channels': MRCO_CHANNELS_ALL,
        'roi': (0, 29680),
        'integrate': None,
        'break_bool': False,
        'hf_cnfg': {'height': 100, 'prominence': 20, 'distance': 10},
        'invert_waveform': False,
        'analyzer': 'HSD_Analyzer',
        'method_info': ('mrco_hsd', 'raw', 'padded'),
    },
})
