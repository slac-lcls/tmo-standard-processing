"""Ladder rung L4ch1 for r231 — see preproc_tab_ladder231.py."""
import copy
from collections import OrderedDict
from tmo_preproc.configs.bench.preproc_tab_ladder231 import _all_dets

dets = OrderedDict({k: copy.deepcopy(_all_dets[k]) for k in ['gmd','xgmd','evr','fzp','atm_ip1','mrco_padded']})
dets['mrco_padded']['channels'] = [0]
