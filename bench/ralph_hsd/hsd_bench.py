#!/usr/bin/env python
"""Serial micro-benchmark and bit-exact gate for the HSD analyzers.

Runs psana in serial mode (plain python, no mpirun) over the first WARMUP+EVENTS events of a
run, drives the same EventProcessor that tab.py uses with the dets of a config module, and
reports per-analyzer read/analyze/accumulate times plus the evt_loop time. With --out it
pickles every per-shot output keyed by event timestamp; with --ref it compares against such a
pickle and exits 1 on any difference in event set, keys, shapes, dtypes or values.

Examples (after `source bench/ralph_hsd/env.sh`):
  python bench/ralph_hsd/hsd_bench.py --cfg bench/ralph_hsd/cfg_hsd231.py --events 2000 --out ref.pkl
  python bench/ralph_hsd/hsd_bench.py --cfg bench/ralph_hsd/cfg_hsd231.py --events 2000 --ref ref.pkl --tag slice-first

Cold-read discipline (same as bench/tier_baseline.py): --window K skips K*(warmup+events)
events before the timed window, so a window no earlier run on this NODE has used is cold. psana
reads bigdata in 16 MB chunks per stream (PS_BD_CHUNKSIZE), so the skip's last chunk reaches
~8k events into the next window on r231: windows under ~10k events after a skip are mostly
warm. Use --events 10000 or more for cold timing; window 0 is the exception. The
report prints the bytes the process actually fetched from storage during the timed window
(/proc/self/io read_bytes delta, page-cache hits excluded) and the per-event wait for psana to
deliver the next event, so coldness is observed, not assumed. A re-run of the same window
shows fetched ~0 MB. Bit-exact references exist for window 0 only; gate there, time on fresh
windows.

The code that ran is whatever `tmo_preproc` resolves to on PYTHONPATH; the report prints it.
"""
import argparse
import csv
import importlib.util
import os
import pickle
import socket
import sys
import time

import numpy as np
import psana

from tmo_preproc import event_processor as epd
from tmo_preproc.configs.config_utils import code_version

HERE = os.path.dirname(os.path.abspath(__file__))


def load_cfg(path):
    spec = importlib.util.spec_from_file_location('ralph_hsd_cfg', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def reset_timing(EP):
    for ana in EP.analyzers:
        for k in ana._timing:
            ana._timing[k] = {'sum': 0.0, 'sum_sq': 0.0, 'n': 0}


def read_bytes():
    '''Bytes this process fetched from the storage layer so far (page-cache hits excluded).'''
    try:
        with open('/proc/self/io') as f:
            for line in f:
                if line.startswith('read_bytes:'):
                    return int(line.split()[1])
    except OSError:
        pass
    return 0


def psana_release():
    parts = psana.__file__.split(os.sep)
    rel = [p for p in parts if p.startswith('lcls2_')]
    return rel[0] if rel else 'unknown'


def arrays_equal(a, b):
    a = np.asarray(a)
    b = np.asarray(b)
    if a.shape != b.shape:
        return False, f'shape {a.shape} vs {b.shape}'
    if a.dtype != b.dtype:
        return False, f'dtype {a.dtype} vs {b.dtype}'
    try:
        eq = np.array_equal(a, b, equal_nan=True)
    except TypeError:
        eq = np.array_equal(a, b)
    if eq:
        return True, ''
    try:
        d = float(np.max(np.abs(a.astype(float) - b.astype(float))))
        return False, f'max|diff|={d:.6g}'
    except Exception:
        return False, 'values differ'


def compare(ref, new, max_report=10):
    '''Return (n_mismatch, lines). Compares event sets, dropped sets, keys and every value.'''
    lines = []
    n_bad = 0
    if ref['timestamps'] != new['timestamps']:
        n_bad += 1
        lines.append(f'event set differs: ref {len(ref["timestamps"])} kept, new {len(new["timestamps"])} kept '
                     f'(first ref ts {ref["timestamps"][:1]}, first new ts {new["timestamps"][:1]})')
    if ref['dropped'] != new['dropped']:
        n_bad += 1
        lines.append(f'dropped set differs: ref {len(ref["dropped"])}, new {len(new["dropped"])}')
    if n_bad:
        return n_bad, lines
    for i, (ts, rd, nd) in enumerate(zip(ref['timestamps'], ref['records'], new['records'])):
        rk, nk = set(rd), set(nd)
        if rk != nk:
            n_bad += 1
            if len(lines) < max_report:
                lines.append(f'evt {i} ts {ts}: keys only in ref {sorted(rk - nk)}, only in new {sorted(nk - rk)}')
            continue
        for k in rd:
            ok, why = arrays_equal(rd[k], nd[k])
            if not ok:
                n_bad += 1
                if len(lines) < max_report:
                    lines.append(f'evt {i} ts {ts} key {k}: {why}')
    return n_bad, lines


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--cfg', required=True, help='config module path with EXPERIMENT, RUN, dets')
    p.add_argument('--events', type=int, default=2000, help='events measured after warmup')
    p.add_argument('--warmup', type=int, default=50, help='events processed before timers reset')
    p.add_argument('--window', type=int, default=0,
                   help='cold-read window index: skip K*(warmup+events) events first (default 0)')
    p.add_argument('--out', help='pickle every per-shot output here (reference generation)')
    p.add_argument('--ref', help='compare per-shot outputs against this pickle (bit-exact gate)')
    p.add_argument('--tag', default='', help='free text label for the csv / report line')
    p.add_argument('--csv', default=os.path.join(HERE, 'results.csv'))
    p.add_argument('--no-csv', action='store_true')
    args = p.parse_args()

    cfg = load_cfg(args.cfg)
    exp, run_num = cfg.EXPERIMENT, cfg.RUN
    host = socket.gethostname()
    code = code_version()
    rel = psana_release()
    print(f'[hsd_bench] tmo_preproc from {epd.__file__}')
    span = args.warmup + args.events
    skip = args.window * span
    print(f'[hsd_bench] code {code} | psana {rel} | host {host} | cfg {os.path.basename(args.cfg)} '
          f'| {exp} r{run_num} | window {args.window} (skip {skip}) warmup {args.warmup} events {args.events}', flush=True)

    t0 = time.time()
    ds = psana.DataSource(exp=exp, run=run_num, max_events=skip + span)
    run = next(ds.runs())
    EP = epd.EventProcessor(run, cfg.dets)
    print(f'[hsd_bench] DataSource + EventProcessor ready in {time.time() - t0:.1f} s', flush=True)

    timestamps, dropped, records = [], [], []
    n_loop, loop_sum, wait_sum, t_wall0 = 0, 0.0, 0.0, time.time()
    rb0, t_skip0, n_skipped = read_bytes(), time.time(), 0
    prev_end = time.time()
    for nevt, evt in enumerate(run.events()):
        if nevt < skip:
            n_skipped += 1          # pure skip: no analysis, so the window stays untouched
            prev_end = time.time()
            continue
        i = nevt - skip
        if i == 0 and skip:
            print(f'[hsd_bench] skipped {n_skipped} events in {time.time() - t_skip0:.1f} s', flush=True)
        if i == args.warmup:
            reset_timing(EP)
            loop_sum, wait_sum, t_wall0 = 0.0, 0.0, time.time()
            rb0 = read_bytes()
            prev_end = time.time()
        wait = time.time() - prev_end
        tic = time.time()
        data = EP.evt_loop(evt)
        dt = time.time() - tic
        prev_end = time.time()
        if i < args.warmup:
            continue
        n_loop += 1
        loop_sum += dt
        wait_sum += wait
        if data is None:
            dropped.append(evt.timestamp)
            continue
        timestamps.append(evt.timestamp)
        records.append(data)
    t_wall = time.time() - t_wall0
    fetched_mb = (read_bytes() - rb0) / 1e6

    if n_loop == 0:
        print('[hsd_bench] no events after warmup; nothing measured')
        sys.exit(2)

    # timing table, same columns as tab.py's Timing Summary
    print('')
    print(f'  {"analyzer":<28} {"key":<14} {"read":>9} {"analyze":>9} {"accum":>9}  (ms, mean over {n_loop} shots)')
    print(f'  {"-"*74}')
    hsd = {'read': 0.0, 'analyze': 0.0, 'accumulate': 0.0}
    total = 0.0
    for ana in EP.analyzers:
        r, a, ac = (ana._timing_stats(k)[0] for k in ('read', 'analyze', 'accumulate'))
        total += r + a + ac
        name = ana.cnfg['analyzer']
        if name.startswith('HSD'):
            hsd['read'] += r
            hsd['analyze'] += a
            hsd['accumulate'] += ac
        print(f'  {name:<28} {ana.cnfg["key"]:<14} {r:>9.3f} {a:>9.3f} {ac:>9.3f}')
    print(f'  {"-"*74}')
    loop_ms = 1000 * loop_sum / n_loop
    wait_ms = 1000 * wait_sum / n_loop
    wall_hz = n_loop / t_wall
    print(f'  analyzers total {total:.3f} ms | evt_loop {loop_ms:.3f} ms/shot | evt_wait (psana read+build) '
          f'{wait_ms:.3f} ms/shot | serial wall {wall_hz:.0f} Hz | dropped {len(dropped)}/{n_loop}')
    kb_per_evt = 1e3 * fetched_mb / n_loop
    # on-disk size is ~46 KB/event for r231 and ~69 KB/event for r298 (xtc bytes / events).
    # The wekafs kernel client on milano compute nodes does NOT account reads in /proc/self/io
    # (login nodes do), so a zero there means "unknown", not "warm".
    if fetched_mb == 0 and not host.startswith('sdfiana'):
        cold = 'UNKNOWN (wekafs on this node does not account read_bytes; rely on a fresh window + evt_wait)'
    else:
        cold = 'COLD' if kb_per_evt >= 20 else ('WARM (page cache)' if kb_per_evt < 2 else 'PARTIAL')
    print(f'  storage: fetched {fetched_mb:.1f} MB during the timed window = {kb_per_evt:.1f} KB/event '
          f'({cold}); window {args.window}')
    print('')

    bitexact = 'none'
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, 'wb') as f:
            pickle.dump({'meta': {'code': code, 'psana': rel, 'host': host, 'cfg': os.path.basename(args.cfg),
                                  'exp': exp, 'run': run_num, 'warmup': args.warmup, 'events': args.events,
                                  'window': args.window,
                                  'tmo_preproc': epd.__file__, 'written': time.strftime('%Y-%m-%dT%H:%M:%S')},
                         'timestamps': timestamps, 'dropped': dropped, 'records': records}, f,
                        protocol=pickle.HIGHEST_PROTOCOL)
        print(f'[hsd_bench] wrote {len(records)} per-shot records to {args.out}')
    if args.ref:
        with open(args.ref, 'rb') as f:
            ref = pickle.load(f)
        n_bad, lines = compare(ref, {'timestamps': timestamps, 'dropped': dropped, 'records': records})
        bitexact = 'PASS' if n_bad == 0 else 'FAIL'
        print(f'[hsd_bench] reference {args.ref} (code {ref["meta"].get("code")}, {len(ref["records"])} records)')
        for ln in lines:
            print(f'    {ln}')
        print(f'BITEXACT: {bitexact} ({n_bad} mismatches)')

    print(f'HSD_BENCH tag={args.tag or "-"} cfg={os.path.basename(args.cfg)} window={args.window} events={n_loop} '
          f'dropped={len(dropped)} hsd_read_ms={hsd["read"]:.4f} hsd_analyze_ms={hsd["analyze"]:.4f} '
          f'hsd_accum_ms={hsd["accumulate"]:.4f} evt_loop_ms={loop_ms:.4f} evt_wait_ms={wait_ms:.4f} '
          f'wall_hz={wall_hz:.1f} fetched_mb={fetched_mb:.1f} code={code} psana={rel} host={host} bitexact={bitexact}')

    if not args.no_csv:
        new = not os.path.exists(args.csv)
        with open(args.csv, 'a', newline='') as f:
            w = csv.writer(f)
            if new:
                w.writerow(['utc', 'tag', 'cfg', 'window', 'events', 'dropped', 'hsd_read_ms', 'hsd_analyze_ms',
                            'hsd_accum_ms', 'evt_loop_ms', 'evt_wait_ms', 'wall_hz', 'fetched_mb', 'code', 'psana',
                            'host', 'bitexact'])
            w.writerow([time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), args.tag, os.path.basename(args.cfg),
                        args.window, n_loop, len(dropped), f'{hsd["read"]:.4f}', f'{hsd["analyze"]:.4f}',
                        f'{hsd["accumulate"]:.4f}', f'{loop_ms:.4f}', f'{wait_ms:.4f}', f'{wall_hz:.1f}',
                        f'{fetched_mb:.1f}', code, rel, host, bitexact])

    sys.exit(1 if bitexact == 'FAIL' else 0)


if __name__ == '__main__':
    main()
