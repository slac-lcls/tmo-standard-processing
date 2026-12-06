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

# HitFinder parameters, dream_ana alg.yaml 'l' hr section (times in ns, rMCP in mm)
hr_cnfg = {
    'runtime_u': 154.5, 'runtime_v': 150.5, 'runtime_w': 154.0,
    'u_diff_offset': 1.5, 'v_diff_offset': -2.5, 'w_diff_offset': 6,
    'tsum_avg_u': 47.5, 'tsum_hw_u': 3,
    'tsum_avg_v': 16.8, 'tsum_hw_v': 4,
    'tsum_avg_w': 28,   'tsum_hw_w': 5,
    'f_u': 0.784, 'f_v': 0.8075, 'f_w': 0.784,
    'rMCP': 62,
    # sorter only (dream_ana dld); the hitfinder ignores these
    'pos_offset_x': 0, 'pos_offset_y': 0, 'w_offset': 0.725,
    'dtime_dld': 20, 'dtime_mcp': 20, 'mth_max': 20, 'max_hits': 15,
}

dets = OrderedDict({
    'dream_l': {
        'analyzer': 'HSD_DREAM_Analyzer',
        'spec_side': 'l',                                  # 'l' long side, 's' short side
        'wires': ['mcp', 'u', 'v', 'w'],
        'channels': {'mcp': [0], 'u': [0, 1], 'v': [0, 1], 'w': [0, 1]},
        'hsd_method': 'padded',
        'invert_waveform': True,
        'hr_cnfg': hr_cnfg,
        'reconstruction': 'sorter',                     # 'hitfinder' (dld_shf) or 'sorter' (RoentDek dld)
        'sorter_dir': '/sdf/group/lcls/ds/tools/conda_envs/dream/config/dream/tmo101247125/1/',   # sorter only
        'cfd_cnfg': cfd_cnfg,                                  # per wire/channel
        'roi': None,
        'padding': dream_padding,                          # required offline, optional online
        'break_bool': True,
        'accumulation_cnfg': {'times_edges': [0, 10e-6, 0.01e-6],
                              'peak_heights_edges': [0, 2048, 10],
                              'tsum_edges': [-10, 10, 0.1],      # ns, relative to tsum_avg_*
                              'diff_edges': [-160, 160, 1],     # ns
                              'n_edges': [-0.5, 17, 1],         # hits per shot (bin centres 0..16)
                              'y_edges': [-70, 70, 1],          # mm, detector axes (rMCP = 62)
                              'z_edges': [-70, 70, 1],
                              'tof_edges': [0, 10e-6, 50e-9],   # s, hit time
                              'r_edges': [0, 70, 0.5],          # mm, radius on the detector
                              'm_edges': [-0.5, 10.5, 1]},      # sorter method code
        'return_waveform': True,
    },
})