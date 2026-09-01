"""Cross-node MPI latency/bandwidth check under the production venv mpirun."""
import time
from socket import gethostname
import numpy as np
from mpi4py import MPI

comm = MPI.COMM_WORLD
rank = comm.Get_rank()
size = comm.Get_size()
peer = size - 1

hosts = comm.gather(gethostname(), root=0)
if rank == 0:
    print(f'ranks={size} hosts={sorted(set(hosts))}', flush=True)

if rank in (0, peer) and size > 1:
    # latency: 10k small pingpongs
    buf = np.zeros(1, dtype=np.float64)
    comm.Barrier()
    t0 = time.time()
    N = 10_000
    for _ in range(N):
        if rank == 0:
            comm.Send(buf, dest=peer); comm.Recv(buf, source=peer)
        else:
            comm.Recv(buf, source=0); comm.Send(buf, dest=0)
    if rank == 0:
        print(f'latency: {(time.time()-t0)/N/2*1e6:.2f} us one-way', flush=True)

    # bandwidth: 100 x 8MB messages
    big = np.zeros(1_000_000, dtype=np.float64)
    comm.Barrier()
    t0 = time.time()
    M = 100
    for _ in range(M):
        if rank == 0:
            comm.Send(big, dest=peer)
        else:
            comm.Recv(big, source=0)
    if rank == 0:
        dt = time.time() - t0
        print(f'bandwidth: {M*big.nbytes/dt/1e9:.2f} GB/s one-way', flush=True)
else:
    comm.Barrier(); comm.Barrier()
