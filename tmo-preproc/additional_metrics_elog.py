#!/usr/bin/env python
# coding: utf-8

# In[29]:


import sys
import argparse
import importlib
import h5py
import pandas as pd


import psana as ps
import numpy as np

from scipy.signal import find_peaks

import matplotlib.pyplot as plt 
from matplotlib import colors
plt.style.use('bmh')


gen_cnfg = importlib.import_module('configs.general_config')

sys.path.append('/sdf/group/lcls/ds/tools/smalldata_tools/pedplot/summaries/')
import panel as pn
from summary_utils import prepareHtmlReport

parser = argparse.ArgumentParser(description='Preprocessing Tabulation Application')
parser.add_argument('-r', '--run', type=int, required=True, help='Run number')
parser.add_argument('-w', '--save_waveform', action='store_true', help="Flag to save full waveforms.", default=False)
parser.add_argument('-c', '--config', type=str, help='Suffix for the config file to be read e.g., preproc_tab_config_suffix.py', default='')

# In[37]:

ARGS = parser.parse_args()

run = ARGS.run
exp= gen_cnfg.EXPNAME

data = {}
with h5py.File(f'/sdf/scratch/lcls/ds/tmo/{exp}/scratch/additional_metrics/run{run}.h5') as fh:
    for key in fh.keys():
        if key != 'gen_cnfg':
            data[key] = fh[key][...]


if gen_cnfg.xleap:
    p1 = plt.figure()

    plt.bar(data['mean_edges'][:-1], data['means'], width=np.diff(data['mean_edges']),  color='k', align='edge')
    plt.xlabel('FZP (px)')
    plt.ylabel('Counts')
    plt.title('Means')

    p2 = plt.figure()

    plt.bar(data['stdev_edges'][:-1], data['stdevs'], width=np.diff(data['stdev_edges']),  color='k', align='edge')
    plt.xlabel('Standard Deviation (px)')
    plt.ylabel('Counts')
    plt.yscale('log')
    plt.title('Standard Deviation')

    p3 = plt.figure()
   
    plt.bar(data['r2s_edges'][:-1], data['r2s'], width=np.diff(data['r2s_edges']), color='k', align='edge')
    plt.xlabel(r'$R^2$')
    plt.ylabel('Counts')
    plt.yscale('log')
    plt.title(rf'$R^2$s')

    r2_cents = (data['r2s_edges'][1:]+data['r2s_edges'][:-1])/2
    total_counts = np.sum(data['r2s'])
    counts_df = pd.DataFrame([i for i in zip(r2_cents, data['r2s'], data['r2s']/total_counts*100)], columns = ['R2 Bin Center', 'Counts', 'Percentage of Total Counts'])

    tabs = pn.Tabs(('Mean',p1),('Standard Deviaton',p2),('R2',p3), ('R2 Table', counts_df[::-1]))

    prepareHtmlReport(tabs,exp,run,f"/XLEAP-Metrics/{run}")

if gen_cnfg.laser:
    p1 = plt.figure()

    max_ind = np.argmax(data['laser_intensity_0'])
    laser_cents = (data['laser_edges_0'][1:]+data['laser_edges_0'][:-1])/2
    plt.bar(data['laser_edges_0'][:-1], data['laser_intensity_0'], width=np.diff(data['laser_edges_0']), color='k', align='edge')
    plt.axvline(laser_cents[max_ind], ls='--', color='white', lw=2, label=laser_cents[max_ind])
    plt.xlabel('Laser Intensity')
    plt.ylabel('Counts')
    plt.title(f'Laser Intensity Channel 0\nMax - Min wav8 Waveform')
    plt.legend()

    p2 = plt.figure()
    max_ind = np.argmax(data['laser_intensity_2'])
    laser_cents = (data['laser_edges_2'][1:]+data['laser_edges_2'][:-1])/2 
    plt.bar(data['laser_edges_2'][:-1], data['laser_intensity_2'], width=np.diff(data['laser_edges_2']), color='k', align='edge')
    plt.axvline(laser_cents[max_ind], ls='--', color='white', lw=2, label=laser_cents[max_ind])
    plt.xlabel('Laser Intensity')
    plt.ylabel('Counts')
    plt.title(f'Laser Intensity Channel 2\nMax - Min wav8 Waveform')
    plt.legend()

    tabs = pn.Tabs(('Channel 0', p1), ('Channel 2', p2))

    prepareHtmlReport(tabs,exp,run,f"/Laser-Intensity/{run}")





