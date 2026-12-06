"""
Test config for HSD_DREAM_Analyzer. Same format as the other job configs:
each entry's keys (minus 'analyzer') are the analyzer's __init__ keyword arguments.

Load with:  from dream_test_config import dets
"""
from collections import OrderedDict
from tmo_preproc.configs.config_utils import gen_hsd_padding

mode = 'shmem'


# PLACEHOLDER: samples per channel for the DREAM HSDs (gate_ns -> samples).
# Only used OFFLINE (run=None); online it is read from the detector config.
N_SAMPLES = 59_400
verbose=1
dream_padding = {                       # wire -> padding, as gen_hsd_padding gives it
    'mcp': gen_hsd_padding([0],    N_SAMPLES),
    'u':   gen_hsd_padding([0, 1], N_SAMPLES),
    'v':   gen_hsd_padding([0, 1], N_SAMPLES),
    'w':   gen_hsd_padding([0, 1], N_SAMPLES),
}

# PyCFD parameters from dream_ana (delay s; threshold in adu = raw/16, since the
# fex baseline equals dream_ana's offset, 26200). Edit any channel independently below.
cfd_mcp = {'delay': 4e-9, 'fraction': 1, 'threshold': 1500 / 16, 'walk': 0}
cfd_dld = {'delay': 5e-9, 'fraction': 1, 'threshold': 1300 / 16, 'walk': 0}
cfd_v1  = {'delay': 5e-9, 'fraction': 1, 'threshold': 2620 / 16, 'walk': 0}   # dream_hsd_lv0
cfd_w2  = {'delay': 5e-9, 'fraction': 1, 'threshold': 2620 / 16, 'walk': 0}   # dream_hsd_lw1

cfd_cnfg = {
    'mcp': {0: dict(cfd_mcp)},
    'u':   {0: dict(cfd_dld), 1: dict(cfd_dld)},
    'v':   {0: dict(cfd_v1),  1: dict(cfd_dld)},
    'w':   {0: dict(cfd_dld), 1: dict(cfd_w2)},
}

dets = OrderedDict({
    'dream_l': {
        'analyzer': 'HSD_DREAM_Analyzer',
        'spec_side': 'l',                                  # 'l' long side, 's' short side
        'wires': ['mcp', 'u', 'v', 'w'],
        'channels': {'mcp': [0], 'u': [0, 1], 'v': [0, 1], 'w': [0, 1]},
        'hsd_method': 'padded',
        'invert_waveform': True,
        'cfd_cnfg': cfd_cnfg,                                  # per wire/channel
        'roi': None,
        'padding': dream_padding,                          # required offline, optional online
        'break_bool': True,
        'accumulation_cnfg': {'times_edges': [0, 10e-6, 0.01e-6],
                              'peak_heights_edges': [0,2048, 10]
                              },
        'return_waveform': True
    },
})