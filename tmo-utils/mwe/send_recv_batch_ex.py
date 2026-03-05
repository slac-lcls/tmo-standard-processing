import numpy as np
import matplotlib.pyplot as plt
import h5py
import sys
from mpi4py import MPI

# For parallelization

comm = MPI.COMM_WORLD
rank = comm.Get_rank() # which core is script being run on
size = comm.Get_size() # no. of CPUs being used
print('Connected to core {} of {}'.format(rank, size))

val = 15
vals2 = np.zeros(val)

for j in range(val): # For bootstrapping, val would be # bootstrap iterations
    if j%size != rank: continue
    if rank != 0:
        
        ### Perform calculations for non node 0 wrokers, i.e. bootstrapped calculations
    
        calc = j**2 # Typically would be performing spooktroscopy here in a real example
        print('Calculated index {}...'.format(j))
        
        data = [j, calc]
        comm.send(data, dest=0, tag=11)
    else:
        vals2[j] = j**2
        
        print('Condition: {}'.format(int(val/size)*size))
        if j>=int(val/size)*size or val<size: # determines how many nodes will send messages
            cur_size = val%size
        else:
            cur_size = size
        print('j: {}'.format(j))
        print('Current size: {}'.format(cur_size))
        for l in range(cur_size-1): # Wait for messages from nodes in cur_size, not size since number of outer loop iterations may not be even divisible by size
            print('Waiting for node {}...'.format(l+1))
            data = comm.recv(source=(l+1), tag=11) # Get message from active nodes
            print('Recieved message from node {}...'.format(l+1))
            
            ### Accumulate data into node 0 for saving
            
            vals2[data[0]] = data[0]


if rank == 0:
    ### Save data
    
    print('Saving data')
    # write data to H5 file
    hf = h5py.File('/cds/home/i/isele/ex_scripts/ex_output.h5', 'w')
    hf.create_dataset('vals2', data=vals2)
    hf.close()
    print('Data saved successfully')
    
    

