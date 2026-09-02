"""Ladder rung L4 for r298 — see preproc_tab_ladder298.py."""
from collections import OrderedDict
from tmo_preproc.configs.bench.preproc_tab_ladder298 import _all_dets

dets = OrderedDict({k: _all_dets[k] for k in ['gmd','xgmd','evr','fzp','atm_ip1','mbes_padded']})
