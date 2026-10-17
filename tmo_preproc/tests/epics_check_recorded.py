#!/usr/bin/env python
"""
epics_check_recorded.py

Read a RECORDED run and report which epics vars actually produced values.
Run this after recording a run, to confirm whether epics is being written
into the xtc at all (separating "epics not in stream" from "read access wrong").

Usage:
    python epics_check_recorded.py -e <exp> -r <run> [-n <max_events>]
"""
import argparse
from psana import DataSource


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('-e', '--exp', required=True, help='experiment, e.g. tmo101584326')
    ap.add_argument('-r', '--run', required=True, type=int, help='run number')
    ap.add_argument('-n', '--max_events', type=int, default=2000,
                    help='events to scan (default 2000; epics is ~10 Hz so go high)')
    args = ap.parse_args()

    ds = DataSource(exp=args.exp, run=args.run, max_events=args.max_events)
    myrun = next(ds.runs())

    epics_names = sorted({k[0] for k in myrun.epicsinfo.keys()})
    print(f'{len(epics_names)} epics vars declared; scanning up to {args.max_events} events\n',
          flush=True)

    dets = {}
    for name in epics_names:
        try:
            dets[name] = myrun.Detector(name)
        except Exception as e:
            print(f'  [skip] {name}: {e}', flush=True)

    count = {n: 0 for n in dets}
    first = {n: None for n in dets}
    last  = {n: None for n in dets}

    n_evt = 0
    for i, evt in enumerate(myrun.events()):
        n_evt = i + 1
        for name, det in dets.items():
            try:
                v = det(evt)
            except Exception:
                v = None
            if v is not None:
                count[name] += 1
                if first[name] is None:
                    first[name] = v
                last[name] = v
        if (i + 1) % 200 == 0:
            live = sum(1 for c in count.values() if c > 0)
            print(f'  ...{i+1} events, {live} vars have values', flush=True)
        if i + 1 >= args.max_events:
            break

    live = {n: c for n, c in count.items() if c > 0}
    print(f'\n==== {n_evt} events scanned ====')
    print(f'{len(live)} of {len(dets)} epics vars produced a value\n')

    if not live:
        print('NO epics var produced a value in the RECORDED run.')
        print('-> epics is not being written into the xtc (DAQ epics-forwarding issue),')
        print('   not a read-access problem. Raise with DAQ/controls.')
        return

    print(f'{"name":<32} {"n_vals":>7} {"changing":>9}   first -> last')
    print('-' * 90)
    for name in sorted(live, key=lambda n: -count[n]):
        chg = 'yes' if first[name] != last[name] else 'no'
        print(f'{name:<32} {count[name]:>7} {chg:>9}   {first[name]} -> {last[name]}',
              flush=True)

    changing = [n for n in live if first[n] != last[n]]
    pick = max(changing, key=lambda n: count[n]) if changing else max(live, key=lambda n: count[n])
    print(f'\nBEST TEST PV: {pick!r} ({count[pick]} values, '
          f'{"changing" if pick in changing else "stable"})')


if __name__ == '__main__':
    main()
