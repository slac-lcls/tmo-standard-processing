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
N_SAMPLES = 59_400*2
verbose=3
dream_padding = {                       # wire -> padding, as gen_hsd_padding gives it
    'mcp': gen_hsd_padding([0],    N_SAMPLES),
    'u':   gen_hsd_padding([0, 1], N_SAMPLES),
    'v':   gen_hsd_padding([0, 1], N_SAMPLES),
    'w':   gen_hsd_padding([0, 1], N_SAMPLES),
}

cfd_base = {
    'sample_interval': 10e-6 / N_SAMPLES,
    'delay':           2e-9,
    'fraction':        0.5,
    'threshold':       50,
    'walk':            0,
    'polarity':        'Positive',
    'timerange_low':   0,
    'timerange_high':  10e-6,
    'offset':          0,
}
cfd_cnfg = {wire: {ch: dict(cfd_base) for ch in chs}
            for wire, chs in {'mcp': [0], 'u': [0, 1], 'v': [0, 1], 'w': [0, 1]}.items()}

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