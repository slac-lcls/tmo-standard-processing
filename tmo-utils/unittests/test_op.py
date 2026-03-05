import torch as tch
import time
import numpy as np
from mpi4py import MPI

# The following way of import is for the in-package unit tests
import sys
import os
sys.path.append(os.path.dirname(os.path.realpath(__file__)) + "/../src")

from outprod import OutProdStreamer

comm = MPI.COMM_WORLD
rank = comm.Get_rank()
mpi_size = comm.Get_size()

np.set_printoptions(4)

config = {"keymap":{'A':'fzp', 'B':'hsd11', 'I':'hsd12'},
          "regnames":["A", "AtA", "B", "AtB", "cAB"],
          "chunk_size":50,
          # "dtype":'float32'
         }


def rep_test1(Nreps):
    if rank==0:
        print(f"Test in balenced situation\nCase A.size=({Na},), B.size=({Nb},), namesOI={config['regnames']}")
        print(f"Nshot={Ns * mpi_size} distributed on {mpi_size} cores")
    tt = np.zeros((Nreps,))
    np.random.seed(2024)
    for i in range(Nreps):
        t0 = time.monotonic()
        test1(Ns, Na, Nb)
        t1 = time.monotonic()
        tt[i] = t1-t0
    mean_tt, std_tt = tt.mean(), tt.std()
    if rank==0:
        print(f'Elapsed Time (sec): {mean_tt:.4f} +/- {std_tt:.4f}')
        print(f'Avg Time/shot on each node (msec): {mean_tt/Ns*1e3:.4f} +/- {std_tt/Ns*1e3:.4f}')

def test1(Ns, Na, Nb):
    opstream = OutProdStreamer(config)
    for i in range(Ns):
        # if rank==1: print(f"#shot={i}",end='\r\b')
        evt_data = {'fzp':np.random.randn(Na), 'hsd11':np.random.randn(Nb)}
        opstream.run(evt_data)
    return opstream.summary()
    # return opstream.output

def test2(Ns, Na, Nb, imbalance):
    # Imbalanced shot distribution
    if rank==mpi_size-1:
        print(f"Testing workload imbalanced situation: N =",[Ns+imbalance*r for r in range(mpi_size)])
    opstream = OutProdStreamer(config)
    for i in range(Ns + rank*imbalance):
        if rank==2: print(f"#shot={i}",end='\r\b')
        # if rank==1 and i > 2: continue
        evt_data = {'fzp':np.random.randn(Na), 'hsd11':np.random.randn(Nb)}
        opstream.run(evt_data)
    out = opstream.summary()
    # if rank==2: print(f"#shot={i+1} All Finished")
    # comm.Barrier()
    if rank==2: print(f"All Finished")
    return out

def npbaseline(A, B):
    # Alat = A.sum(axis=0)
    # Blat = B.sum(axis=0)
    # AtBlat = A.T @ B
    # comm.Reduce(Alat, Atot)
    # comm.Reduce(Blat, Btot)
    # comm.Reduce(AtBlat, AtBtot)
    Am, Bm = A.mean(axis=0), B.mean(axis=0)
    AtBtot = A.T @ B
    AtBtot /= A.shape[0]
    AtA = A.T @ A
    AtA /= A.shape[0]
    # Atot /= (Ns * mpi_size)
    # Btot /= (Ns * mpi_size)
    # CAB = AtBtot - Atot[:, None] * Btot[None,:]
    CAB = AtBtot - Am[:, None] * Bm[None,:]
    CAB *= (A.shape[0])/(A.shape[0]-1)
    return dict(A=Am, B=Bm, AtB=AtBtot, CAB=CAB)

def rel_err(a,b):
    return np.linalg.norm(a-b) / (np.linalg.norm(a+b)/2)


def validation(N_tot, Na, Nb):
    assert N_tot % mpi_size == 0
    if rank==0:
        print(f"Validation case A.size=({Na},), B.size=({Nb},)")
        print(f"Nshot={N_tot} distributed on {mpi_size} cores")
    np.random.seed(2024)
    A = np.random.randn(N_tot, Na).astype(np.float64)
    B = np.random.randn(N_tot, Nb).astype(np.float64)
    bsln = npbaseline(A, B)

    opstream = OutProdStreamer(config)
    N_loc = N_tot // mpi_size
    slc = slice(rank*N_loc, (rank+1)*N_loc)
    Aloc = np.zeros_like(A[slc])
    Bloc = np.zeros_like(B[slc])
    # if rank!=0:
    #     A,B = None,None
    sc_counts = [Na*N_loc]*mpi_size
    sc_disp = np.cumsum([0]+sc_counts)[:-1]
    comm.Scatterv([A,sc_counts,sc_disp, MPI.DOUBLE], Aloc)
    sc_counts = [Nb*N_loc]*mpi_size
    sc_disp = np.cumsum([0]+sc_counts)[:-1]
    comm.Scatterv([B,sc_counts,sc_disp, MPI.DOUBLE], Bloc)
    # print(f"rank={rank}, slc={slc}", Bloc.shape, Bloc.sum(), B[slc].sum())
    for i in range(N_loc):
        opstream.run({'fzp':Aloc[i], 'hsd11':Bloc[i]})
    # print(f"rank={rank}, for-loop finished")
    output = opstream.summary()

    if rank==0:
        passed = True
        for ky, bval in bsln.items():
            val = output[ky].detach().numpy()
            if not np.allclose(bval, val, rtol=1e-9, atol=1e-10):
                print(f"Notable err on {ky}, rel.err={rel_err(bval,val)}")
                passed = False
        if passed:
            print("Validation All Passed")
        return True
    return

if __name__ == "__main__":
    Ns = 200
    Na, Nb = 102, 204
    validation(Ns, Na, Nb)

    Nreps = 7
    Ns = 250
    Na, Nb = 1024, 2048
    config["regnames"].pop()
    rep_test1(Nreps)

    Ns = 20
    Na, Nb = 102, 204
    for imb in [2,10,200]:
        test2(Ns, Na, Nb, imbalance=imb)

    print(tch.cuda.is_available())
    print(tch.cuda.device_count())
