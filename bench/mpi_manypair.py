"""Aggregate cross node bandwidth with N concurrent sender/receiver pairs.

Run with --map-by ppr:N:node so ranks 0..N-1 land on node A and N..2N-1
on node B. Pair i is (i, i+N). Each pair pushes 100 x 8 MB one way.
Sanity guard: aborts if any pair shares a hostname.
"""
import time
import numpy as np
from mpi4py import MPI

comm = MPI.COMM_WORLD
rank = comm.Get_rank()
size = comm.Get_size()
half = size // 2

from socket import gethostname
hosts = comm.allgather(gethostname())
if rank == 0:
    bad = [i for i in range(half) if hosts[i] == hosts[i + half]]
    if bad:
        print(f'PLACEMENT ERROR: pairs {bad} are intra node, aborting', flush=True)
        comm.Abort(3)

big = np.zeros(1_000_000, dtype=np.float64)
M = 100
comm.Barrier()
t0 = time.time()
if rank < half:
    for _ in range(M):
        comm.Send(big, dest=rank + half)
else:
    for _ in range(M):
        comm.Recv(big, source=rank - half)
comm.Barrier()
dt = time.time() - t0
if rank == 0:
    total = half * M * big.nbytes
    print(f'aggregate: {total/dt/1e9:.2f} GB/s one way across {half} concurrent pairs '
          f'({M} x {big.nbytes/1e6:.0f} MB each, {dt:.2f} s)', flush=True)
