#!/usr/bin/env python
"""Measure the find_peaks floor inside the real HSD analyze path.

Wraps scipy.signal.find_peaks as seen by event_processor with a perf_counter timer, runs
hsd_bench.py's main unchanged, and prints the mean find_peaks time per analyzed shot
(summed over channels) next to hsd_analyze_ms. Wrapper overhead is ~2 perf_counter calls
per channel. All hsd_bench.py arguments pass through; use --no-csv so the csv keeps only
untimed-by-wrapper rows.

  python bench/ralph_hsd/floor.py --cfg bench/ralph_hsd/cfg_hsd231.py --events 2000 --no-csv
"""
import os
import runpy
import sys
import time

from tmo_preproc import event_processor as epd

_fp = epd.sps.find_peaks
stats = {'t': 0.0, 'calls': 0, 'active': False}


def timed_find_peaks(*a, **k):
    t = time.perf_counter()
    r = _fp(*a, **k)
    stats['t'] += time.perf_counter() - t
    stats['calls'] += 1
    return r


epd.sps.find_peaks = timed_find_peaks
# hsd_bench resets analyzer timers after warmup; reset ours at the same point
_reset = None
sys.argv = [os.path.join(os.path.dirname(__file__), 'hsd_bench.py')] + sys.argv[1:]
bench = runpy.run_path(sys.argv[0], run_name='ralph_hsd_bench')
_orig_reset = bench['reset_timing']


def reset_timing(EP):
    _orig_reset(EP)
    stats['t'], stats['calls'] = 0.0, 0
    stats['EP'] = EP


bench['main'].__globals__['reset_timing'] = reset_timing
try:
    bench['main']()
except SystemExit:
    pass
EP = stats['EP']
n = sum(a._timing['analyze']['n'] for a in EP.analyzers if a.cnfg['analyzer'].startswith('HSD'))
print(f'FLOOR find_peaks_ms_per_shot={1000 * stats["t"] / max(n, 1):.4f} calls={stats["calls"]} '
      f'analyzed_shots={n} calls_per_shot={stats["calls"] / max(n, 1):.1f}')
