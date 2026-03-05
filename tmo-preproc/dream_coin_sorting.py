import h5py
import sys
import time
import argparse

import numpy as np

from math import comb
from mpi4py import MPI
from itertools import combinations



sys.path.append("../../")

# get number of processors and processor rank
comm = MPI.COMM_WORLD
size = comm.Get_size()
rank = comm.Get_rank()


parser = argparse.ArgumentParser(description='Preprocessing Tabulation Application')
parser.add_argument('-r', '--run', type=int, required=True, help='Run number')
parser.add_argument('-e', '--experiment', type=str,  required=True,help='experiment name e.g., tmo101247125')
parser.add_argument('-c', '--coin_order', type=int, required = True,help= 'coincidence order', default=2)

ARGS = parser.parse_args()


run = ARGS.run
exp= ARGS.experiment

hf = h5py.File(f"/sdf/data/lcls/ds/tmo/{exp}/scratch/arp/h5/run{run}.h5", "r")
num_hits = hf['ragged']['var_hit_l_len'][...]

start_indices = np.append(0,np.cumsum(num_hits))

indx = start_indices[rank::size]
num_hits_indx = num_hits[rank::size]

coin_order = ARGS.coin_order

num_perms = 0
for i,hits in enumerate(num_hits_indx):
    num_perms+=comb(hits,coin_order)

hits = hf['ragged']['var_hit_l']

t_coin = np.zeros((num_perms,coin_order), dtype=np.float32)
x_coin = np.zeros((num_perms,coin_order), dtype=np.float32)
y_coin = np.zeros((num_perms,coin_order), dtype=np.float32)

print(f"Rank {rank} processing {len(indx)} hits with {num_perms} pairs.")


coin_indx = 0

tic = time.time()
for n,(i,l) in enumerate(zip(indx,num_hits_indx)):
    if n % 5_000 == 0:
        print(f"Rank {rank} processing  {np.round(n/len(num_hits_indx)*100, 2)}%")
    if (l > 1):
        t = hits['t'][i:i+l]
        x = hits['x'][i:i+l]
        y = hits['y'][i:i+l]
        sl = np.arange(coin_indx,coin_indx + comb(l,2))
        t_coin[sl]= np.array(list(combinations(t, coin_order)), dtype=np.float32)
        x_coin[sl]= np.array(list(combinations(x, coin_order)), dtype=np.float32)
        y_coin[sl]= np.array(list(combinations(y, coin_order)), dtype=np.float32)

        coin_indx += comb(l,coin_order)
print(f"Rank {rank} finished processing hits in {time.time() - tic:.2f} seconds.")

local_results = {
    't_coin': t_coin,
    'x_coin': x_coin,
    'y_coin': y_coin
}

if rank > 0:
    tic = time.time()
    print(f"Rank {rank} sending results with {len(t_coin)} pairs.")
    comm.send(local_results, dest=0,tag=14)
    print(f"Rank {rank} sent: {time.time() - tic} seconds.")
else:
    for i in range(1, size):
        results = comm.recv(source=i, tag=14)
        t_coin = np.concatenate((t_coin, results['t_coin']))
        x_coin = np.concatenate((x_coin, results['x_coin']))
        y_coin = np.concatenate((y_coin, results['y_coin']))

    with h5py.File(f"/sdf/data/lcls/ds/tmo/{exp}/scratch/arp_comms/h5/run{run}_coin_test.h5", "w") as hf:
        
        hf.create_dataset('t_coin', data=t_coin)
        hf.create_dataset('x_coin', data=x_coin)
        hf.create_dataset('y_coin', data=y_coin)
print('Done!')
