import h5py
import numpy as np
import time
from concurrent.futures import ThreadPoolExecutor, as_completed  # or use ProcessPoolExecutor for CPU-bound tasks
import pickle
from pathlib import Path

ports = np.sort([0, 112, 135, 157, 180, 202, 22, 225, 247, 270, 292, 315, 337, 45, 67, 90])

run = 11
file_i = f'/sdf/data/lcls/ds/tmo/tmol1045823/scratch/preproc/v1/run{run}_v1.h5'  # Change as needed


def load_port_data(port, hf):
    """Function to load data for a specific port and calculate counts."""
    print(f'Loading port {port}')
    pks_i = np.array(hf[f'pks_{port}'][:,0:20])
    print(f'\t peaks pulled for port {port}')
    # Load scan variable
    scan_var1 = np.array(hf['tmo_laser_ejx_qwp_2'])
    nom_pos = np.arange(0,360,2)
    scan_digitize = np.digitize(scan_var1,nom_pos)-1

    print(f'\t \t scan variable pulled {port}')
    yield_dict = {}
    for v,val in enumerate(nom_pos):
        # index = np.isclose(np.round(scan_var1),val,atol = 0.1)
        index = scan_digitize == v+1
        print(f'port {port} :  {v} scan position {val} shots {np.sum(index)}')
        yield_dict[val] = np.sum(pks_i[index]>0)/np.sum(index)            
    
    
    return port,yield_dict

# Measure the load time
tic = time.time()
cnts_dict = {}
with h5py.File(file_i, 'r') as hf:
    print(f'Keys in file: {file_i}\n')
    for key in hf:
        print('\t' + key)

    # Use ThreadPoolExecutor to parallelize the loop
    with ThreadPoolExecutor() as executor:
        # Submit tasks for each port to the executor
        futures = {executor.submit(load_port_data, port, hf): port for port in ports}
        for future in as_completed(futures):
            port, cnts = future.result()
            cnts_dict[port] = cnts

dir_str = "/sdf/data/lcls/ds/tmo/tmol1045823/results/kborne/Z_scan_data/"

directory = Path(dir_str)
directory.mkdir(parents=True, exist_ok=True)

print('dumping pickle file')
# Save the dictionary as a pickle file in the specified directory
with open(f'{dir_str}Z_scan_{run}.pkl', 'wb') as pickle_file:
    pickle.dump(cnts_dict, pickle_file)




toc = time.time()
print(f'Load time: {np.round(toc - tic)} seconds')
