
import h5py

import argparse

# from src.op import oph5_overview
import numpy as np
from matplotlib import pyplot as plt
plt.rcParams["image.cmap"]='jet'

import ast
import os
import sys
from tqdm import tqdm
from matplotlib import colors as mcolor
from scipy.signal import find_peaks


sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
from kborne_utils import get_unique_colors

sys.path.append('/sdf/group/lcls/ds/tools/smalldata_tools/pedplot/summaries/')
import panel as pn
from summary_utils import prepareHtmlReport


import math
def optimal_grid(n, max_cols=None):
    """
    Determine the optimal (rows, cols) grid for `n` subplots.

    Args:
        n (int): The number of subplots.
        max_cols (int, optional): Maximum number of columns. Defaults to None (unlimited).

    Returns:
        tuple: (rows, cols)
    """
    if n <= 0:
        return (0, 0)

    if max_cols is None:
        max_cols = n

    cols = min(max_cols, int(math.ceil(math.sqrt(n))))  # Start with a square-ish layout
    rows = int(math.ceil(n / cols))

    # Refine: Try to make it more square if possible without exceeding n
    while rows > cols and rows * (cols + 1) >= n and cols < max_cols:
        cols += 1
        rows = int(math.ceil(n / cols))

    return (rows, cols)

parser = argparse.ArgumentParser(description='Plotting and publishing for scanned spectrum for the outer-product accumulator for MRCo')
parser.add_argument('-r', '--run', type=int, required=True, help='Run number')
parser.add_argument('-e', '--experiment', type=str, required=True, help='Experiment number')
ARGS = parser.parse_args()

experiment = ARGS.experiment  # CHANGE ME ~ points to certain directories
RES_DIR = f"/sdf/data/lcls/ds/tmo/{experiment}/scratch/op"

runnum,suffix = ARGS.run,""

print(f"File path directory {RES_DIR}/run{runnum}{suffix}.h5")

# oph5_overview(f"{RES_DIR}/run{runnum}{suffix}.h5", indent='')
hsd_slct = np.delete(np.linspace(0,360-360/16,16,dtype=int).tolist(),3)

with h5py.File(f"{RES_DIR}/run{runnum}{suffix}.h5") as fh:
    print('Keys in *.h5 file : ')
    for key in fh:
        print(f'\t {key}')

    BINEDGES = fh['BINEDGES'][()]

    N_tot = fh['Ntot'][()]
    
    I = fh['I'][()]
    J = fh['J'][()]

    MBESROI = fh["MBEScfg"].attrs.get("roi", np.array([0,59400]))
    tof_bins = np.arange(*MBESROI)*(168.353*10**-6)


    decoded_string = BINEDGES.decode('utf-8')
    list_values = ast.literal_eval(decoded_string)
    delay_edges = np.array(list_values[0][1:],dtype = float)
    delays = 0.5*(delay_edges[:-1]+delay_edges[1:])
    
    map_ = np.zeros((len(hsd_slct),len(tof_bins),len(delays)))
    map_goose_ = np.zeros((len(hsd_slct),len(tof_bins)))

    for index,port_letter in enumerate(['K','L','M','O','P','Q','R','S','T','U','V','W','X','Y','Z']):
        port_tof_spectrum = fh[port_letter]
        map_[index,:,:] = port_tof_spectrum[1:].T/J[1:].T
        map_goose_[index] = port_tof_spectrum[0]/J[0]


map_roll_ = np.zeros_like(map_)
map_goose_roll_ = np.zeros_like(map_goose_)
for i,(port_,spectra_int) in enumerate(zip(hsd_slct,map_.sum(2))):
    
    pks = find_peaks(spectra_int/np.max(spectra_int),prominence=0.05)[0]
    map_goose_roll_[i] = np.roll(map_goose_[i],-pks[0])
    for j,spectra_ij in enumerate(map_[i].T):
        map_roll_[i,:,j] = np.roll(spectra_ij,-pks[0])
        # spectra_roll[i] = np.roll(spectra_[i])


tabs = pn.Tabs()

p,ttl = plt.figure(),'Average Hit Rate'
plt.plot(hsd_slct,map_goose_.sum(1)*J[0])
plt.xlabel('Port Angle / degree')
plt.ylabel('Hits / shot')
plt.title(f'{ttl} \n Run {runnum}')
tabs.append((ttl,p))

p,ttl = plt.figure(),'Events per bin'
plt.plot(delays,N_tot[1:])
plt.xlabel('Scan bin')
plt.ylabel('Number of shots')
plt.title(f'{ttl} \n Run {runnum}')
tabs.append((ttl,p))

p,ttl = plt.figure(), 'Average GMD per bin' 
plt.plot(delays,I[1:])
plt.xlabel('Scan bin')
plt.ylabel('GMD / uJ')
plt.title(f'{ttl} \n Run {runnum}')
tabs.append((ttl,p))

p,ttl = plt.figure(),'Average XGMD per bin'
plt.plot(delays,J[1:])
plt.xlabel('Scan bin')
plt.ylabel('XGMD / uJ')
plt.title(f'{ttl} \n Run {runnum}')
tabs.append((ttl,p))


#########################

p,ttl = plt.figure(),'Rolled spectrum'
plt.subplot(3,1,1)
plt.pcolormesh(tof_bins,hsd_slct,map_goose_)
plt.title('Unrolled')
plt.xlim([0.25,0.75])

plt.subplot(3,1,2)
plt.pcolormesh(tof_bins,hsd_slct,map_goose_roll_)
plt.xlim([0,0.5])

plt.title('Rolled')


plt.subplot(3,1,3)
for port_spectra,port_name,color in zip(map_goose_roll_,hsd_slct,get_unique_colors('jet',len(hsd_slct))):
    plt.plot(tof_bins,port_spectra,color = color,alpha=0.25,label=port_name)
plt.plot(tof_bins,map_goose_roll_.mean(0),color = 'k',label = 'Average')
plt.xlim(0,0.5)
plt.suptitle(f'{ttl} \n Run {runnum}')

plt.tight_layout()

tabs.append((ttl,p))

########################

tof_slice = slice(*[np.searchsorted(tof_bins,q) for q in [0.1,0.25]])

optimal_row_col = optimal_grid(len(delays)+1)

p,ttl = plt.figure(figsize=(20,20)),'Spectrum per delay bin'
for index,delay in enumerate(delays):
    plt.subplot(*optimal_row_col,index+1)
    plt.pcolormesh(tof_bins[tof_slice],hsd_slct,
                   map_roll_[:,tof_slice,index],
                   vmin = 0,vmax = np.max(map_roll_[:,tof_slice,:])
                  )
    plt.title(np.round(delay*10**12,4))

plt.subplot(*optimal_row_col,index+2)
plt.pcolormesh(tof_bins[tof_slice],hsd_slct,
               map_goose_roll_[:,tof_slice],
               vmin = 0,vmax = np.max(map_roll_[:,tof_slice,:])
              )
plt.title('Goose')
plt.colorbar()

plt.suptitle(f'{ttl} \n Run {runnum}')


plt.tight_layout()
tabs.append((ttl,p))


##########################

min_difference_value = np.min(map_roll_[:,tof_slice,:].T-map_goose_roll_[:,tof_slice].T)
max_difference_value = np.max(map_roll_[:,tof_slice,:].T-map_goose_roll_[:,tof_slice].T)

optimal_row_col = optimal_grid(len(delays)+1)

fig,ttl = plt.figure(figsize=tuple(np.array(optimal_row_col)*2.5)),'Signal - Background spectraum per scan bin'
for index,delay in enumerate(delays):
    plt.subplot(*optimal_row_col,index+1)
    plt.pcolormesh(tof_bins[tof_slice],hsd_slct,
                   map_roll_[:,tof_slice,index]-map_goose_roll_[:,tof_slice],
                   cmap = 'seismic',
                   norm = mcolor.TwoSlopeNorm(vmin = min_difference_value,vmax =max_difference_value,vcenter=0),
                  )
    plt.title(np.round(delay*10**12,4))




plt.suptitle(f'{ttl} \n Run {runnum}')

plt.tight_layout()

tabs.append((ttl,fig))




##########################


optimal_row_col = optimal_grid(len(delays)+1)

diff_spec = map_roll_[:,tof_slice,:].mean(0).T-map_goose_roll_[:,tof_slice].mean(0)
diff_min = diff_spec.min()
diff_max = diff_spec.max()

p,ttl = plt.figure(figsize=(20,20)), 'Signal - Background over all Ports per scan bin'
for index,delay in enumerate(delays):
    
    spec_i = map_roll_[:,tof_slice,index].mean(0)
    spec_bkg_i = map_goose_roll_[:,tof_slice].mean(0)

    spec_i_max = np.max(spec_bkg_i)
    
    
    ax = plt.subplot(*optimal_row_col,index+1)
    ax.plot(tof_bins[tof_slice],spec_i/spec_i_max)
    ax.plot(tof_bins[tof_slice],spec_bkg_i/spec_i_max)
    ax2 = ax.twinx()
    ax2.plot(tof_bins[tof_slice],diff_spec[index],color = 'k')
    ax2.set_ylim([diff_min,diff_max])
    plt.title(np.round(delay*10**12,4))


plt.suptitle(f'{ttl} \n Run {runnum}')
plt.tight_layout()
tabs.append((ttl,p))


##########################

p,ttl = plt.figure(),ttl
plt.pcolormesh(tof_bins[tof_slice],delays,diff_spec,
              cmap = 'seismic',
            norm = mcolor.TwoSlopeNorm(vmin = min_difference_value,vmax =max_difference_value,vcenter=0))
plt.colorbar()
plt.xlabel('ToF / us')
plt.ylabel('Scan bin')
plt.suptitle(f'{ttl} \n Run {runnum}')

tabs.append((ttl,p))


###########################


prepareHtmlReport(tabs,experiment,runnum,f'OP/scan_Run{runnum:04d}')
