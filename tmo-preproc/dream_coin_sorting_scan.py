import h5py
import sys
import time

import numpy as np

from math import comb  #Binomial Coefficent C(k,n) = n!/(k!(n-k)!). Returns total # of combinations. Number of ways you can choose k items from a set of n items
from mpi4py import MPI #Allows script to use multiple processors for parallel computation        
from itertools import combinations  #Combinations(iterable,r). Returns all iteration combinations of length r. ex. A,B,C r=2 -> (A,B),(A,C),(B,C)

sys.path.append("../../") #Moves to home directory?

# get number of processors and processor rank
comm = MPI.COMM_WORLD #Splits computation across several processes giving them a unique rank (number 0,1,2 etc)
size = comm.Get_size() #Total number of workers in MPI (processes,threads etc)
rank = comm.Get_rank() #Current worker's ID in MPI

run = 211
exp='tmo101347825'
coin_num = 2

#hf = h5py.File(f"/sdf/data/lcls/ds/tmo/{exp}/scratch/arp_comms/h5/run{run}.h5", "r") #loads h5 file

hf = h5py.File(f"/sdf/data/lcls/ds/tmo/{exp}/scratch/arp/h5/run{run}.h5", "r")
num_hits = hf['ragged']['var_hit_l_len'][...] #number of hits from h5 file

#scan_var = hf['ragged']['var_hit_l']['scan:var1'][...]
#scan_var = hf['x']['scan:var1'][...]

start_indices = np.append(0,np.cumsum(num_hits)) #appends a cumulative sum of num_hits array to start indices (1,2,3)->(1,3,5)

indx = start_indices[rank::size] #Start at rank, go to end in steps of size. Distributes work evenly without overlap.
num_hits_indx = num_hits[rank::size] #num_hits with same evenly distributed work across rank as indx

num_perms = 0
for i,hits in enumerate(num_hits_indx): #loops through num_hits_indx and take the value hits at index i
    num_perms+=comb(hits,coin_num)             #Sum of combination pairs of # of hits value in rank ex (5,3,1) - > comb(5,2)+comb(3,2)+comb(1,2)=10+3+0=13

hits = hf['ragged']['var_hit_l'] #number of hits from h5

t_coin = np.zeros((num_perms,coin_num), dtype=np.float32) #initializes 2D (num_perms,2) time coincidence zeros array type float
x_coin = np.zeros((num_perms,coin_num), dtype=np.float32) #initializes 2D (num_perms,2) x coincidence zeros array type float
y_coin = np.zeros((num_perms,coin_num), dtype=np.float32) #initializes 2D (num_perms,2) y coincidence zeros array type float

# scan1_coin = np.zeros((num_perms), dtype=np.float32)
# scan2_coin = np.zeros((num_perms), dtype=np.float32)

# gmd_coin = np.zeros((num_perms), dtype=np.float32)
# xgmd_coin = np.zeros((num_perms), dtype=np.float32)

ts_coin = np.zeros((num_perms), dtype=int)

# dest_coin = np.zeros((num_perms), dtype=int)

# t280_coin = np.zeros((num_perms), dtype=int)
# t281_coin = np.zeros((num_perms), dtype=int)
# t282_coin = np.zeros((num_perms), dtype=int)

print(f"Rank {rank} processing {len(indx)} hits with {num_perms} combinations.")


coin_indx = 0

tic = time.time() #grabs current time from sys clock
for n,(i,l) in enumerate(zip(indx,num_hits_indx)): #Loops through a combined tuple of indx,num_hits_indx with index n and tuple values (i,l)
    if n % 5_000 == 0:                                                                 #for every 5,000 loops
        print(f"Rank {rank} processing  {np.round(n/len(num_hits_indx)*100, 2)}%")     #Print the progress in a given rank
    if (l > (coin_num-1)):                                                       #If more than 1 hit
        comb_i = comb(l,coin_num)

        t = hits['t'][i:i+l]                                          #From hits dictionary, key 't', t = slice from i to i+l 
        x = hits['x'][i:i+l]
        y = hits['y'][i:i+l]

        # scan1 = hits['scan:var1'][i:i+l]
        # scan2 = hits['scan:var2'][i:i+l]

        # gmd = hits['bld:gmd'][i:i+l]
        # xgmd = hits['bld:xgmd'][i:i+l]


        ts = hits['time_stamp'][i:i+l]


        # dest = hits['timing:dest'][i:i+l]

        # t280 = hits['timing:280'][i:i+l]
        # t281 = hits['timing:281'][i:i+l]
        # t282 = hits['timing:282'][i:i+l]

        sl = np.arange(coin_indx,coin_indx + comb(l,coin_num))     #makes range starting at coin_index to the number of pairs in this hit
        
        t_coin[sl]= np.array(list(combinations(t, coin_num)), dtype=np.float32) #makes an array of all combintations for number of hits
        x_coin[sl]= np.array(list(combinations(x, coin_num)), dtype=np.float32)
        y_coin[sl]= np.array(list(combinations(y, coin_num)), dtype=np.float32)
        
        # scan1_coin[sl]= np.array(comb_i*[scan1[0]], dtype=np.float32)
        # scan2_coin[sl]= np.array(comb_i*[scan2[0]], dtype=np.float32)
        
        # gmd_coin[sl]= np.array(comb_i*[gmd[0]], dtype=np.float32)
        # xgmd_coin[sl]= np.array(comb_i*[xgmd[0]], dtype=np.float32)
        
        ts_coin[sl]= np.array(comb_i*[ts[0]], dtype=int)
        
        # dest_coin[sl] = np.array(comb_i*[dest[0]], dtype=int)

        # t280_coin[sl]= np.array(comb_i*[t280[0]], dtype=int)
        # t281_coin[sl]= np.array(comb_i*[t281[0]], dtype=int)
        # t282_coin[sl]= np.array(comb_i*[t282[0]], dtype=int)

        coin_indx += comb(l,coin_num)

print(f"Rank {rank} finished processing hits in {time.time() - tic:.2f} seconds.")

local_results = {

    't_coin': t_coin,
    'x_coin': x_coin,
    'y_coin': y_coin,
    
    # 'scan_1coin': scan1_coin,
    # 'scan_2coin': scan2_coin,
    
    # 'gmd_coin': gmd_coin,
    # 'xgmd_coin': xgmd_coin,
    
    'ts_coin': ts_coin,
    
    # 't280_coin': t280_coin,
    # 't281_coin': t281_coin,
    # 't282_coin': t282_coin
}

if rank > 0:
    
    tic = time.time()
    print(f"Rank {rank} sending results with {len(t_coin)} combinations.")
    comm.send(local_results, dest=0,tag=14) #sends arrays to rank 0
    print(f"Rank {rank} sent: {time.time() - tic} seconds.")

else:
    for i in range(1, size):
        results = comm.recv(source=i, tag=14)

        t_coin = np.concatenate((t_coin, results['t_coin']))
        x_coin = np.concatenate((x_coin, results['x_coin']))
        y_coin = np.concatenate((y_coin, results['y_coin']))

        # scan1_coin = np.concatenate((scan1_coin, results['scan_1coin']))
        # scan2_coin = np.concatenate((scan2_coin, results['scan_2coin']))

        # gmd_coin = np.concatenate((gmd_coin, results['gmd_coin']))
        # xgmd_coin = np.concatenate((xgmd_coin, results['xgmd_coin']))

        ts_coin = np.concatenate((ts_coin, results['ts_coin']))

        # t280_coin = np.concatenate((t280_coin, results['t280_coin']))
        # t281_coin = np.concatenate((t281_coin, results['t281_coin']))
        # t282_coin = np.concatenate((t282_coin, results['t282_coin']))

    #with h5py.File(f"/sdf/data/lcls/ds/tmo/{exp}/scratch/arp_comms/h5/run{run}_{coin_num}-coin.h5", "w") as hf:
    with h5py.File(f"/sdf/data/lcls/ds/tmo/{exp}/scratch/arp/h5/run{run}_scan_{coin_num}-coin.h5", "w") as hf:
        
        hf.create_dataset('t_coin', data=t_coin)
        hf.create_dataset('x_coin', data=x_coin)
        hf.create_dataset('y_coin', data=y_coin)

        # hf.create_dataset('scan1_coin', data=scan1_coin)
        # hf.create_dataset('scan2_coin', data=scan2_coin)

        # hf.create_dataset('gmd_coin', data=gmd_coin)
        # hf.create_dataset('xgmd_coin', data=xgmd_coin)
        
        hf.create_dataset('ts_coin', data=ts_coin)
        
        # hf.create_dataset('t280_coin', data=t280_coin)
        # hf.create_dataset('t281_coin', data=t281_coin)
        # hf.create_dataset('t282_coin', data=t282_coin)

print('Done!')
