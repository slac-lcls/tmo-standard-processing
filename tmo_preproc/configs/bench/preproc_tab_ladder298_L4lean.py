"""L4 full analysis but scalar-only h5 output — isolates the output-volume cost
(issue #41 item 7). Same analyzers as L4; return_all_data/return_waveform off."""
import copy
from collections import OrderedDict
from tmo_preproc.configs.bench.preproc_tab_ladder298 import _all_dets

dets = OrderedDict({k: copy.deepcopy(v) for k, v in _all_dets.items()})
dets['atm_ip1']['return_all_data'] = False
dets['atm_ip1']['return_ATM_rc'] = False
dets['mbes_padded']['return_waveform'] = False
dets['fzp']['return_waveform'] = False
dets['atm_ip1']['accumulation_cnfg'] = {}
