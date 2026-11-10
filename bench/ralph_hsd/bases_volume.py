#!/usr/bin/env python
"""Candidate 7 (block 2): h5 bytes per surviving shot from var_*_left_bases / var_*_right_bases.

Uses the r231 window-0 reference records (the exact per-shot dicts tab.py hands to smd.event)
and psana smalldata's storage layout: every flat `var_*` key is its own ragged dataset
(len(data) elements, uncompressed) plus its own `<key>_len` int64 dataset (one entry per event);
scalars are one element each. Then replays the records through psana's own smalldata
CacheArray.append (the per-event SRV cost, np.append on every var key) with and without the
bases keys, flushing at cache_size elements like Server.append_to_cache, without the h5 write.
Measurement only; nothing in tmo_preproc changes.
"""
import pickle
import sys
import time

import numpy as np
from psana.smalldata import CacheArray

REF = sys.argv[1] if len(sys.argv) > 1 else \
    '/sdf/data/lcls/ds/tmo/tmo101204825/scratch/bench/ralph_hsd/ref_231_2000.pkl'
recs = pickle.load(open(REF, 'rb'))['records']
n = len(recs)


def nbytes(v):
    return np.asarray(v).nbytes


fam = {}
for r in recs:
    for k, v in r.items():
        if k.startswith('var_'):
            f = 'bases' if ('_left_bases_' in k or '_right_bases_' in k) else k.rsplit('_', 1)[0]
            data, ln = nbytes(v), 8
        else:
            f, data, ln = 'scalars', nbytes(v), 0
        a = fam.setdefault(f, [0, 0])
        a[0] += data
        a[1] += ln
tot = sum(a + b for a, b in fam.values()) + 8 * n          # + timestamp
print(f'{n} surviving r231 shots (window 0), h5 bytes per shot, uncompressed:')
for f, (a, b) in sorted(fam.items(), key=lambda x: -sum(x[1])):
    print(f'  {f:40s} data {a / n:8.1f}  _len {b / n:6.1f}  total {(a + b) / n:8.1f}  ({100 * (a + b) / tot:4.1f}%)')
print(f'  {"timestamp":40s} total {8.0:8.1f}')
print(f'  ALL {tot / n:.1f} B/shot')
hits = np.array([sum(len(v) for k, v in r.items() if '_left_bases_' in k) for r in recs])
print(f'hits per shot (16 chans): mean {hits.mean():.2f}, median {np.median(hits):.0f}, max {hits.max()}')

CACHE = 10000                                                   # Server default cache_size


def replay(skip_bases, reps):
    caches = {}
    t0 = time.perf_counter()
    for _ in range(reps):
        for r in recs:
            for k, v in r.items():
                if skip_bases and ('_left_bases_' in k or '_right_bases_' in k):
                    continue
                c = caches.get(k)
                isvar = k.startswith('var_')
                if c is None:
                    a = np.asarray(v)
                    c = caches[k] = CacheArray(a.shape[1:] if isvar else a.shape, a.dtype, CACHE, isvar)
                c.append(v)
                if c.size >= CACHE:
                    c.reset()
    return (time.perf_counter() - t0) / (reps * n) * 1e3


reps = 20
for _ in range(2):
    full, nob = replay(False, reps), replay(True, reps)
    print(f'SRV CacheArray.append replay, {reps * n} events: all keys {full:.4f} ms/evt, '
          f'without bases {nob:.4f} ms/evt, bases share {full - nob:.4f} ms/evt ({100 * (full - nob) / full:.1f}%)')
