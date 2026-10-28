#!/usr/bin/env python
"""
scan_tab_readout.py

Dump the structure of a scantab h5 for a given experiment/run.

Usage (matches the -e / -r convention of the other tools):
    python scan_tab_readout.py -e tmo101584326 -r 208
    python scan_tab_readout.py -e tmo101584326 -r 208 --side cds
    python scan_tab_readout.py -p /explicit/path/to/run208_scantab.h5

Path conventions:
    sdf : /sdf/data/lcls/ds/tmo/{EXP}/results/scantab/run{RUN}_scantab.h5
    cds : /cds/home/opr/tmoopr/daq_scan_preproc/{EXP}/run{RUN}_scantab.h5

If --side is not given, it is inferred from the hostname (drp* -> cds, else sdf).
An explicit -p/--path overrides the exp/run construction entirely.
"""
import argparse
import os
import socket
import sys


def scantab_path(experiment, run, side):
    if side == 'cds':
        return f'/cds/home/opr/tmoopr/daq_scan_preproc/{experiment}/run{run}_scantab.h5'
    # default: sdf
    return f'/sdf/data/lcls/ds/tmo/{experiment}/results/scantab/run{run}_scantab.h5'


def infer_side():
    host = socket.gethostname()
    return 'cds' if host[:3] == 'drp' else 'sdf'


def dump(path):
    import h5py

    if not os.path.exists(path):
        print(f'ERROR: scantab not found at {path}', file=sys.stderr)
        return 1

    print(f'=== file: {path} ===')
    with h5py.File(path, 'r') as f:
        print("\n=== all datasets ===")
        f.visit(print)

        print("\n=== attrs on root ===")
        for k, v in f.attrs.items():
            print(f"  {k}: {v}")

        print("\n=== dataset shapes/dtypes + small previews ===")

        def show(name, obj):
            if isinstance(obj, h5py.Dataset):
                print(f"{name}: shape={obj.shape} dtype={obj.dtype}")
                if obj.size <= 40:
                    print("   ", obj[()])

        f.visititems(show)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('-e', '--experiment', help='experiment name, e.g. tmo101584326')
    parser.add_argument('-r', '--run', help='run number, e.g. 208')
    parser.add_argument('-p', '--path', default=None,
                        help='explicit scantab path (overrides -e/-r construction)')
    parser.add_argument('--side', choices=['sdf', 'cds'], default=None,
                        help="path convention to use; inferred from hostname if omitted")
    args = parser.parse_args()

    if args.path is not None:
        path = args.path
    else:
        if not (args.experiment and args.run):
            parser.error('either -p/--path, or both -e/--experiment and -r/--run are required')
        side = args.side or infer_side()
        path = scantab_path(args.experiment, args.run, side)
        print(f'(side={side})')

    sys.exit(dump(path))


if __name__ == '__main__':
    main()