

import matplotlib.pyplot as plt
import numpy as np
import sys, h5py
from matplotlib import colors
plt.style.use('dark_background')



import dask.array as da
import os
import time
sys.path.append('/sdf/data/lcls/ds/tmo/tmo101347725/results/arp/lib')
# from utils import hist_plot2d_dask


sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'tmo_utils'))
from tmo_ana_tools import hit_list_slicer
from utils import atomic_mass,get_m_q
from scipy.ndimage import gaussian_filter as gf
from utils import downbinOM





exp = 'tmo101347725'
run = 344
ttl = ''

print('Run',run)

#scan tab
#######################

scan_tab_file = f'/sdf/data/lcls/ds/tmo/{exp}/results/scantab/run{run}_scantab.h5'
if os.path.exists(scan_tab_file):
    # print('reading scan tab')
    with h5py.File(scan_tab_file) as hf:
        print('keys in scan tab:')
        for keys in hf:
            print('\t'+keys)
        tab = np.array(hf['tab'])
        # print(tab)
        if np.shape(tab)[1]>1: 
            bins = np.unique(tab[:,1])
            edges = np.concatenate([[-np.inf],0.5*(bins[1:]+bins[:-1]),[np.inf]])
        else:
            bins = np.array([0])
            edges = np.concatenate([[-np.inf],[np.inf]])






#data building
#######################

dat = h5py.File('/sdf/data/lcls/ds/tmo/'+exp+'/scratch/arp/h5/run'+str(run)+'.h5')

for key in dat:
    print(key)

det_id = 'l'

for key in dat['x']:
    print(key)

data_tp   = 'ragged'
x_da = np.array(dat[data_tp]['var_hit_'+det_id]['x'][:])
y_da = np.array(dat[data_tp]['var_hit_'+det_id]['y'][:])
t_da = np.array(dat[data_tp]['var_hit_'+det_id]['t'][:])
da_len = np.array(dat[data_tp]['var_hit_l_len'])
strt_indx = np.append(0,np.cumsum(da_len))

scan_var = np.array(dat['x']['scan:var1'][:])
if np.any(np.isnan(scan_var)):
    print('no scan in this run ~ preallocating')
    scan_var = np.zeros(len(scan_var),dtype=float)

xgmd_energy = np.array(dat['x']['bld:xgmd'][:])
gmd_energy = np.array(dat['x']['bld:gmd'][:])


evr_280 = np.array(dat['x']['timing:280'][:],dtype=bool)
evr_281 = np.array(dat['x']['timing:281'][:],dtype=bool)
evr_282 = np.array(dat['x']['timing:282'][:],dtype=bool)
dest = np.array(dat['x']['timing:dest'][:])


xgmd_nan_flag = np.where(np.isnan(xgmd_energy))



xgmd_energy[xgmd_nan_flag] = 0




#### datab binning
print('data binning')

xedges = np.arange(-60,60,0.5)
xbins = 0.5*(xedges[:-1]+xedges[1:])

yedges = np.arange(-61,61,0.5)
ybins = 0.5*(yedges[:-1]+yedges[1:])

tedges = np.arange(0,20_000,5)
tbins = 0.5*(tedges[:-1]+tedges[1:])


tic = time.time()
map_ = np.zeros((len(bins),len(xbins),len(ybins),len(tbins)))
xgmd_ = np.zeros(len(bins))

flag_bkg = np.where(evr_281&evr_282)[0]

x_rag_bkg = hit_list_slicer(x_da, da_len, strt_indx,flag_bkg)
y_rag_bkg = hit_list_slicer(y_da, da_len, strt_indx,flag_bkg)
t_rag_bkg = hit_list_slicer(t_da, da_len, strt_indx,flag_bkg)



map_bkg_ = np.histogramdd([x_rag_bkg,y_rag_bkg,t_rag_bkg],[xedges,yedges,tedges])[0]/np.sum(xgmd_energy[flag_bkg])
xgmd_bkg_ =np.sum(xgmd_energy[flag_bkg]) 
print(f'background shots = {len(flag_bkg)} : xgmd = {np.mean(1000*np.mean(xgmd_energy[flag_bkg]))} +/- {np.round(np.std(1000*xgmd_energy[flag_bkg]))} : total counts {np.sum(xgmd_energy[flag_bkg])*np.sum(map_bkg_)}')

for i in range(len(edges)-1):

    flag = np.where((edges[i]<=scan_var) & (scan_var<edges[i+1]) & evr_280 & evr_282)[0]
    x_rag_ = hit_list_slicer(x_da, da_len, strt_indx,flag)
    y_rag_ = hit_list_slicer(y_da, da_len, strt_indx,flag)
    t_rag_ = hit_list_slicer(t_da, da_len, strt_indx,flag)



    if np.sum(flag)>0:
    
        spectra_ = np.histogramdd([x_rag_,y_rag_,t_rag_],[xedges,yedges,tedges])[0]/np.sum(xgmd_energy[flag])
        map_[i] = spectra_
        xgmd_[i] = np.sum(xgmd_energy[flag])
        print(f'between {edges[i]} - {edges[i+1]} shots : {len(flag)} :  xgmd = {np.round(np.mean(1000*xgmd_energy[flag]))} +/- {np.round(np.std(1000*xgmd_energy[flag]))} : total counts {np.sum(xgmd_energy[flag])*np.sum(spectra_)} ')

    else:
        map_[i] = np.zeros((len(xbins),len(ybins),len(tbins)))

print(f'Time to build the data : {int(time.time()-tic)}')


# print(f'saving data {}')
np.savez(f'/sdf/scratch/lcls/ds/tmo/tmo101347725/scratch/kborne/run_{run}.npz',xbins=xbins,ybins=ybins,tbins=tbins,map_=map_,map_bkg_=map_bkg_,bins=bins,xgmd_ = xgmd_,xgmd_bkg_=xgmd_bkg_)


# run_loaded = 343
# xbins,ybins,tbins,map_,map_bkg,bins,xgmd,xgmd_bkg = np.load(f'/sdf/scratch/lcls/ds/tmo/tmo101347725/scratch/kborne/run_{run_loaded}.npz').values()


trng = [4040,4180]
tindx = slice(*[np.searchsorted(tbins,q) for q in trng])


plt.figure()
plt.subplot(2,2,1)
plt.pcolormesh(ybins,xbins,map_[:,:,:,tindx].sum(axis=(0,3)),norm=colors.LogNorm())
plt.xlabel('y / mm')
plt.ylabel('x / mm')
plt.axis('square')
plt.title('timed')
plt.colorbar()

plt.subplot(2,2,2)
plt.pcolormesh(ybins,xbins,map_bkg_[:,:,tindx].sum(axis=(2)),norm=colors.LogNorm())
plt.xlabel('y / mm')
plt.ylabel('x / mm')
plt.axis('square')
plt.title('mistimed')
plt.colorbar()

x_db = downbinOM(len(xbins),5)
y_db = downbinOM(len(ybins),5)

plt.subplot(2,2,3)
diff_xy = map_[:,:,:,tindx].sum(axis=(0,3))-map_bkg_[:,:,tindx].sum(axis=(2))
plt.pcolormesh(ybins@y_db.T,xbins@x_db.T,
               gf(x_db@diff_xy@y_db.T,sigma=1),
               cmap = 'seismic',norm=colors.CenteredNorm()
              )
plt.xlabel('y / mm')
plt.ylabel('x / mm')
plt.axis('square')
plt.title('difference')
plt.colorbar()

yrng = [-50,50]
y_indx = slice(*[np.searchsorted(ybins@y_db.T,q) for q in yrng])
xrng = [-50,50]
x_indx = slice(*[np.searchsorted(xbins@x_db.T,q) for q in yrng])

plt.subplot(2,2,4)
diff_xy = map_[:,:,:,tindx].sum(axis=(0,3))-map_bkg_[:,:,tindx].sum(axis=(2))
plt.plot(ybins@y_db.T,1000*np.sum((x_db@diff_xy@y_db.T)[x_indx,:],axis=0))
plt.plot(xbins@x_db.T,1000*np.sum((x_db@diff_xy@y_db.T)[:,y_indx],axis=1))
plt.ylim([-0.01,0.1])

plt.suptitle(f'runs {run} \n \n with jet \n tof range = {trng}')
plt.tight_layout()

plt.savefig(f'/sdf/data/lcls/ds/tmo/tmo101347725/results/figs/delay_scan_{run}_{trng}.png')
print(f'run : {run} signal height {10**6*np.sum((x_db@diff_xy@y_db.T)[:,y_indx])}')
