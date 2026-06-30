import numpy as np

import h5py, numpy as np
with h5py.File('mysmallh5.h5', 'r') as f:
    for key in f:
        print(key)
    print(np.argsort(f['timestamp'][...]))
    print(f['slowdata'][...])
    # occ = f['occasional'][:]
    # print(occ)
    # print('padded entries:', np.sum(occ == -99999))   # int padding value