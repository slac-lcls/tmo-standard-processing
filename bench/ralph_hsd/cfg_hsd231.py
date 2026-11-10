"""Ralph HSD loop config: MRCO tmo101204825 r231, HSD_Analyzer on all 16 tofs, FEX padded,
full 29,680-sample gate, hit finding, no waveform output.

This is the bench ladder L4 shape minus fzp/atm so the HSD analyzer dominates the per-shot
time. gmd/xgmd/evr are kept so the shot mix (gmd is present on only half the r231 shots)
matches production. Loadable by hsd_bench.py and by tab.py via the path form of -c.
"""
import os
from collections import OrderedDict

EXPERIMENT = 'tmo101204825'
RUN = 231

MRCO_CHANNELS_ALL = [0, 22, 45, 67, 90, 112, 135, 157,
                     180, 202, 225, 247, 270, 292, 315, 337]

dets = OrderedDict({
    'gmd': {
        'scale': 1,
        'break_bool': True,
        'analyzer': 'BLD_Analyzer',
        'method_info': ('gmd', 'raw', 'milliJoulesPerPulse'),
    },
    'xgmd': {
        'scale': 1,
        'break_bool': True,
        'analyzer': 'BLD_Analyzer',
        'method_info': ('xgmd', 'raw', 'milliJoulesPerPulse'),
    },
    'evr': {
        'evrs': [136, 280, 281, 282],
        'break_bool': True,
        'analyzer': 'Timing_Analyzer',
        'method_info': ('timing', 'raw', 'eventcodes'),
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

# tab.py knobs for the full pipeline headline run (1 node x 100 tasks)
PS_EB_NODES = 3
PS_SRV_NODES = 12        # 3 SRV h5 writers back-pressure MRCO vlen hit arrays at ~6 kHz (#108)
batch_size = 1000
# unique h5 name per job: two jobs on the same config clobber each other's part files
v = os.environ.get('TAB_SUFFIX', 'ralph_hsd231')
