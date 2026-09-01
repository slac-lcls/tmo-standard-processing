"""Smoke-test config for tmo100850024 r298 (PR #70 merge verification).

Minimal detector set, modeled on preproc_tab_mbes. r298 is a run-period-24
experiment whose gmd exposes milliJoulesPerPulse, not energy, so the
general_config default method_info is overridden.
"""
from collections import OrderedDict
import importlib

gen_cnfg = importlib.import_module('tmo_preproc.configs.general_config')

dets = OrderedDict({
    'gmd': {
        **gen_cnfg.gmd_cnfg,
        'method_info': ('gmd', 'raw', 'milliJoulesPerPulse'),
    },

    'evr': {
        'evrs': [136, 280, 281, 282],
        **gen_cnfg.eventcodes_cnfg
    },
})
