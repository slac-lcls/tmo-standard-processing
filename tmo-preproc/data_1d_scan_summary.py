import argparse
import h5py
import importlib
import os
import sys
import time

import holoviews as hv
import numpy as np
import panel as pn

sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'tmo_utils'))
from tmo_ana_tools import hit_list_slicer


sys.path.append('/sdf/group/lcls/ds/tools/smalldata_tools/pedplot/summaries/')
from summary_utils import prepareHtmlReport

hv.extension('bokeh')

def gen_cnfg_name(args):
    out = f'configs.preproc_tab_config'
    if len(args.config) > 0:
        out = out + f'_{args.config}'
    return out


gen_cnfg = importlib.import_module('configs.general_config')

parser = argparse.ArgumentParser(description='bin the data from the tabulated *.h5 datasets and bin according to the scan-tab (if it exists)')
parser.add_argument('-r', '--run', type=int, required=True, help='Run number')
parser.add_argument('-e', '--experiment', type=str, help=f'Experiment for local variables (usually with the ARP, will bypass any experiment name in the config files = {gen_cnfg.EXPNAME}', default='')
parser.add_argument('-c', '--config', type=str, help='Suffix for the config file to be read e.g., preproc_tab_config_suffix.py', default='')
ARGS = parser.parse_args()

if len(ARGS.experiment)>0:
    EXPERIMENT = ARGS.experiment
    print(f'Getting {EXPERIMENT} from the command line argument, bypassing the config file')
else:
    EXPERIMENT = gen_cnfg.EXPNAME
    print(f'Getting {EXPERIMENT} from the command line argument, bypassing the config file')

RUN_NUM = ARGS.run
cnfg_path = gen_cnfg_name(ARGS)
cnfg = importlib.import_module(cnfg_path)

version = cnfg.data_version

scan_tab_file = f'/sdf/data/lcls/ds/tmo/{EXPERIMENT}/results/scantab/run{RUN_NUM}_scantab.h5'
h5_file = f'/sdf/data/lcls/ds/tmo/{EXPERIMENT}/scratch/preproc/{version}/run{RUN_NUM}_{version}.h5'

pageTitleFormat = "scan_summary_tabulated/RUN{run:04d}_scan_summary_tabulated"
tabs = pn.Tabs([])

print(f'Run {RUN_NUM}')

tic = time.time()
with h5py.File(h5_file) as h5_f:
    for key in h5_f:
        print(key)

    Nbad = np.array(h5_f.get('Nbad'))
    Nfound = np.array(h5_f.get('Nfound'))

    scan_var = np.array(h5_f.get('scan_var_0'))

    tic = time.time()
    


    
    tot_hit_list_0=np.array(h5_f.get('var_hsd_hf_times_0'))
    hit_len_0=np.array(h5_f.get('var_hsd_hf_times_0_len'))
    strt_indx_0 = np.append(0,np.cumsum(hit_len_0))
    
    tot_hit_list_1=np.array(h5_f.get('var_hsd_hf_times_1'))
    hit_len_1=np.array(h5_f.get('var_hsd_hf_times_1_len'))
    strt_indx_1 = np.append(0,np.cumsum(hit_len_1))
    
    xgmd = np.array(h5_f.get('xgmd_energy'))


    print(f'time to read in ragged {time.time()-tic}')
    shots = len(scan_var)
print(f'data loaded: {np.round(1000*(time.time()-tic))} us')

mcp_edges = np.arange(0,4,0.001)
mcp_bins = 0.5*(mcp_edges[1:]+mcp_edges[:-1])

if os.path.exists(scan_tab_file):
    print('reading scan tab')
    with h5py.File(scan_tab_file) as hf:
        for keys in hf:
            print(keys)
        names = hf['names'][...]
        tab = np.array(hf['tab'])
        print(tab)
        scan_bins = np.unique(tab[:,1])
else:
    print('not reading scan tab')
    scan_bins = np.unique(np.round(scan_var,2))

scan_edges = np.concatenate([[-np.inf],0.5*(scan_bins[1:]+scan_bins[:-1]),[np.inf]])


bins = np.unique(tab[:,1])
edges = np.concatenate([[-np.inf],0.5*(bins[1:]+bins[:-1]),[np.inf]])

map_0= np.zeros((len(scan_bins),len(mcp_bins)))
map_1= np.zeros((len(scan_bins),len(mcp_bins)))

events = 0


import pandas as pd

bin_stats = pd.DataFrame(columns = ['start','end','events'])

for i in range(len(scan_edges)-1):

    flag = (scan_edges[i]<=scan_var) & (scan_var<scan_edges[i+1])
    
    print(f'{i}: between {scan_edges[i]} and {scan_edges[i+1]}: {np.sum(flag)} events')
    events+=np.sum(flag)


    indx = list(np.where(flag)[0])
    
    ragged_list_0 = hit_list_slicer(tot_hit_list_0*10**6,hit_len_0,strt_indx_0, indx)
    map_0[i] = np.histogram(ragged_list_0,mcp_edges)[0]/np.sum(xgmd[flag])
    
    ragged_list_1 = hit_list_slicer(tot_hit_list_1*10**6,hit_len_1,strt_indx_1, indx)
    map_1[i] = np.histogram(ragged_list_1,mcp_edges)[0]/np.sum(xgmd[flag])
    
    
    bin_stats.loc[i] = [scan_edges[i],scan_edges[i+1],np.sum(flag)]

tabs.append(('Bin Stats',bin_stats))

yield_0 = hv.Curve((scan_bins,map_0.sum(1))).opts(
    ylabel = 'Counts / uJ',xlabel = str(names[1]),
    title = f'inner',
    tools=["hover"], hover_mode="vline")


yield_1 = hv.Curve((scan_bins,map_1.sum(1))).opts(
    ylabel = 'Counts / uJ',xlabel = str(names[1]),
    title = f'outer',
    tools=["hover"], hover_mode="vline")


yield_plt = (yield_0+yield_1).opts(
    shared_axes=False,
    title = f'{EXPERIMENT} : {RUN_NUM} : Yields')


tabs.append(('Yields',yield_plt))



img0 = hv.HeatMap((mcp_bins,scan_bins,map_0),kdims=['eToF / us', str(names[1])], vdims='counts/uJ').opts(
    ylabel = str(names[1]),xlabel = 'eToF / us',
    title = 'inner',
    cmap='terrain',colorbar=True,
    width=500,
    tools=["hover"])

img1 = hv.HeatMap((mcp_bins,scan_bins,map_0),kdims=['eToF / us', str(names[1])], vdims='counts/uJ').opts(
    ylabel = str(names[1]),xlabel = 'eToF / us',
    title = 'outer',
    cmap='terrain',colorbar=True,
    width=500,
    tools=["hover"])

imgs = (img0+img1).opts(
    shared_axes=False,
    title = f'{EXPERIMENT} : {RUN_NUM} : scan spectra')


tabs.append(('Scan Spectrum',imgs))


prepareHtmlReport(tabs, EXPERIMENT, RUN_NUM, pageTitleFormat)
