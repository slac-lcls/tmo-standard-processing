"""Does DataSource(timestamps=...) skip bigdata I/O for unselected events?

Selects a 100k-timestamp slice from the middle of r298 (timestamps taken from
the smoke-run h5) and fetches hsd waveforms for each delivered event, recording
wall time and actual disk bytes (/proc/self/io). If sharding-by-timestamps is
efficient, disk bytes ~ selection bytes (~4 GB), not the ~200 GB a naive
event-skip to the same point reads.
"""
import os
import time
from socket import gethostname

import h5py
import numpy as np
from mpi4py import MPI
import psana

comm = MPI.COMM_WORLD
rank = comm.Get_rank()
size = comm.Get_size()

H5 = '/sdf/data/lcls/ds/tmo/tmo100850024/scratch/preproc/run298_smoke298.h5'
START, N = 1_000_000, 100_000

if rank == 0:
    with h5py.File(H5, 'r') as f:
        ts = np.sort(f['timestamp'][...].astype(np.uint64))[START:START + N]
else:
    ts = np.empty(N, dtype=np.uint64)
comm.Bcast(ts, root=0)

def io_read():
    with open('/proc/self/io') as f:
        for line in f:
            if line.startswith('read_bytes:'):
                return int(line.split()[1])
    return 0

t0 = time.time()
import traceback, sys
try:
    ds = psana.DataSource(exp='tmo100850024', run=298, timestamps=ts)
except Exception:
    print(f'rank {rank} DataSource FAILED:', flush=True)
    traceback.print_exc()
    sys.stdout.flush(); sys.stderr.flush()
    comm.Abort(2)

n_local = 0
t_first = None
io0 = io_read()
for run in ds.runs():
    if not run.detinfo:
        continue
    det = run.Detector('mbes_hsd')
    fzp = run.Detector('tmo_fzppiranha')
    for evt in run.events():
        if t_first is None:
            t_first = time.time()
        try:
            det.raw.waveforms(evt)
            fzp.raw.raw(evt)
        except Exception:
            pass
        n_local += 1

dt_io = io_read() - io0
big = 1e30
tot = comm.reduce(n_local, op=MPI.SUM, root=0)
tot_io = comm.reduce(dt_io, op=MPI.SUM, root=0)
tmin = comm.reduce(t_first if t_first else big, op=MPI.MIN, root=0)
tend = comm.reduce(time.time(), op=MPI.MAX, root=0)
if rank == 0:
    wall = tend - tmin if tmin < big else float('nan')
    print(f'RESULT shard_ts: {tot} events delivered of {N} requested, '
          f'wall {wall:.1f} s ({tot/wall:.0f} Hz), startup {tmin - t0:.1f} s, '
          f'disk {tot_io/1e9:.2f} GB (naive skip to 1M reads ~40 GB), '
          f'host {gethostname()}', flush=True)
