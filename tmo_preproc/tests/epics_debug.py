#!/usr/bin/env python
"""
epics_find_live.py

Scan every EPICS variable the DAQ forwards into the shmem stream and report
which ones actually produce non-None values over a window of events. Use the
output to pick a known-live PV for testing the EPICSMixin read.

Run on drp (shmem) or point it at an offline exp/run.
"""
from psana import DataSource

# ---- datasource: shmem on drp, or swap for exp/run offline -----------------
ds = DataSource(shmem="tmo_meb1")
# ds = DataSource(exp='tmo101584326', run=277, max_events=500)

MAX_EVENTS = 500          # how many events to scan
PRINT_EVERY = 100         # progress ping

myrun = next(ds.runs())

# every epics var name the DAQ exposes
epics_names = sorted({k[0] for k in myrun.epicsinfo.keys()})
print(f'scanning {len(epics_names)} epics vars over up to {MAX_EVENTS} events\n', flush=True)

# build a Detector for each name once
dets = {}
for name in epics_names:
    try:
        dets[name] = myrun.Detector(name)
    except Exception as e:
        print(f'  [skip] {name}: Detector() failed ({e})', flush=True)

# track, per var: how many non-None reads, first value, last value
nonnone_count = {name: 0 for name in dets}
first_val     = {name: None for name in dets}
last_val      = {name: None for name in dets}

n_evt = 0
for i, evt in enumerate(myrun.events()):
    n_evt = i + 1
    for name, det in dets.items():
        try:
            v = det(evt)
        except Exception:
            v = None
        if v is not None:
            nonnone_count[name] += 1
            if first_val[name] is None:
                first_val[name] = v
            last_val[name] = v
    if (i + 1) % PRINT_EVERY == 0:
        live_so_far = sum(1 for c in nonnone_count.values() if c > 0)
        print(f'  ...{i+1} events scanned, {live_so_far} vars have given a value', flush=True)
    if i + 1 >= MAX_EVENTS:
        break

# ---- report ----------------------------------------------------------------
live = {n: c for n, c in nonnone_count.items() if c > 0}

print(f'\n==== scanned {n_evt} events ====')
print(f'{len(live)} of {len(dets)} epics vars produced at least one value\n')

if not live:
    print('NO epics var produced a value. Either the stream has no epics updates '
          'in this window, or the read access (det(evt)) is wrong for this version.')
else:
    # sort by how often they updated (most frequent = best test PV)
    print(f'{"name":<32} {"n_vals":>7}  {"changing?":>9}   first -> last')
    print('-' * 90)
    for name in sorted(live, key=lambda n: -nonnone_count[n]):
        changing = 'yes' if first_val[name] != last_val[name] else 'no'
        print(f'{name:<32} {nonnone_count[name]:>7}  {changing:>9}   '
              f'{first_val[name]} -> {last_val[name]}', flush=True)

    # best pick: most-updating AND changing
    changing_vars = [n for n in live if first_val[n] != last_val[n]]
    if changing_vars:
        best = max(changing_vars, key=lambda n: nonnone_count[n])
        print(f'\nBEST TEST PV (most updates, value is changing): {best!r} '
              f'({nonnone_count[best]} values)')
    else:
        best = max(live, key=lambda n: nonnone_count[n])
        print(f'\nMost-updating var (but value is stable in this window): {best!r}')
