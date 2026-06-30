import h5py
import numpy as np
import matplotlib.pyplot as plt


base_path = '/sdf/data/lcls/ds/tmo/tmol1034324/results/scantab'
for run in [117]:    # run = 397
    try:
        with h5py.File(f'{base_path}/run{run}_scantab.h5') as hf:
            for keys in hf:
                print(keys)
            gmd_mj = np.array(hf['gmd_mj'])
            # names = list(hf['names'])
            # print(f'{run} : {names}')
    except:
        print(f'{run} is bad')
    # tab = np.array(hf['tab']).T
    # for t in tab:
    #     print(t)
    
plt.figure()
plt.hist(gmd_mj,np.quantile(gmd_mj,np.linspace(0,1,12)))
plt.savefig('gmd_mj_hist.png')
