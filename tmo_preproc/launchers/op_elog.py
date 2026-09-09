import numpy as np
import h5py
import matplotlib.pyplot as plt
import argparse
import importlib
import sys
import copy
import os

import tmo_utils.spook_support as ss
from tmo_preproc.configs.config_utils import common_config_arguments, find_job_config_location, gen_fname, load_job_config
from tmo_utils.utils import downbinOM

sys.path.append('/sdf/group/lcls/ds/tools/smalldata_tools/pedplot/summaries/')
import panel as pn
from summary_utils import prepareHtmlReport

scantab_file = '/sdf/data/lcls/ds/tmo/{}/results/scantab/run{}_scantab.h5'.format

plot_size_3fig = (10,3)

#Argument Parsing
parser = argparse.ArgumentParser(description="Outer Product Accumulator Application")
parser = common_config_arguments(parser)
parser.add_argument(
    "-l",
    "--live_mode",
    type=bool,
    help="Run in live mode reading from the ffb servers",
    default=False,
)
ARGS = parser.parse_args()

#Config setup
job_config_location = find_job_config_location('op',ARGS.config)
gen_cnfg = importlib.import_module("tmo_preproc.configs.general_config")
job_config = load_job_config('op', ARGS.config)

#load in what we need to use the load_op function
exp = ARGS.EXPERIMENT
run = ARGS.RUN_NUM
suffix = job_config.v
evrs = 0

if len(run) == 1:
    run = run[0]

#scantab filepath
# scantab_path = scantab_file(ARGS.EXPERIMENT, run)

#check to see if we're binning on goose and build evrs based on that
for b in job_config.bins:
    if b['key'] == 'evr_281':
        evrs = 2

#pull out all of the keys then sort and organize
keys = job_config.opconfig['regnames']
keys_1d = [key for key in keys if len(key) == 1]
keys_2d = [key for key in keys if len(key.split('t')) == 2]

#load in all outer product data
data, op_info, goose, goose_info, axes = ss.load_op(exp, run, keys, evrs, op_suffix=suffix)

#1d spectra plots
tabs = pn.Tabs([])
for k in keys_1d:
    fig = plt.figure()

    #skip anything that isn't an array
    if data[k].shape[-1] == 1:
        continue

    ax = axes.get(k, np.arange(data[k].shape[-1]))

    dims = data[k].ndim-1
    s = tuple(i for i in np.arange(dims))
    duck = ss.downbin_full(data[k], op_info['Ntot'], axis=s)[0]

    if op_info['goose_bool']:
        plt.subplot(1,2,1)
        plt.plot(ax, duck, label='Timed')

        dims = goose[k].ndim-1
        s = tuple(i for i in np.arange(dims))
        goose_db = ss.downbin_full(goose[k], goose_info['Ntot'], axis=s)[0]

        plt.plot(ax, goose_db, label='Mistimed')
        plt.legend()
        plt.xlabel(k)
        plt.title('Spectra')

        plt.subplot(1,2,2)
        plt.plot(ax, duck-goose_db, label='Diff')
        plt.title('Timed - Mistimed')
        plt.xlabel(k)

    else:
        plt.plot(ax, duck)
        plt.xlabel(k)

    #copy so you don't overwrite reference
    tabs.append((k, copy.deepcopy(fig)))
    plt.close(fig)

prepareHtmlReport(tabs, exp, run, f'/1D-Spectra/{run}')

#outer products
def prep_plot(args):
    for key, val in args.items():
        exec(f'plt.{key}({val})')

tabs = pn.Tabs([])

for k in keys_2d:
    if op_info['goose_bool']:
        fig = plt.figure(figsize=plot_size_3fig)
    else:
        fig = plt.figure()

    k1, k2 = k.split('t')
    
    ax1, ax2 = axes.get(k1, np.arange(data[k1].shape[-1])), axes.get(k2, np.arange(data[k2].shape[-1]))

    if (data[k1].shape[-1] == 1) and (data[k2].shape[-1] == 1):
        continue
    elif (data[k1].shape[-1] == 1):
        meth = lambda x: plt.plot(ax2, x.squeeze())
        pt = lambda x: prep_plot({'xlabel': 'k2', 'ylabel': 'k'})
        meth_diff = meth
        pt_diff = lambda x, y: prep_plot({'xlabel': 'k2'})
    elif (data[k2].shape[-1] == 1):
        meth = lambda x: plt.plot(ax1, x.squeeze())
        pt = lambda x: prep_plot({'xlabel': 'k1', 'ylabel': 'k'})
        meth_diff = meth
        pt_diff = lambda x, y: prep_plot({'xlabel': 'k2'})
    else:
        meth = lambda x: plt.pcolormesh(ax2, ax1, x, cmap='terrain_r')
        pt = lambda x: prep_plot({'xlabel': 'k2', 'ylabel': 'k1', 'colorbar': f'label = k'})
        meth_diff = lambda x: plt.pcolormesh(ax2, ax1, x, cmap='seismic')
        pt_diff = lambda x, y: prep_plot({'xlabel': 'k2', 'ylabel': 'k1', 'colorbar': f'label = "Diff"', 'clim':f'[-np.max(np.abs({x}-{y})), np.max(np.abs({x}-{y}))]'})


    dims = data[k].ndim-2
    s = tuple(i for i in np.arange(dims))
    duck = ss.downbin_full(data[k], op_info['Ntot'], axis=s)[0]
    
    if op_info['goose_bool']:
        dims = goose[k].ndim-2
        s = tuple(i for i in np.arange(dims))
        goose_db = ss.downbin_full(goose[k], goose_info['Ntot'], axis=s)[0]
        
        plt.subplot(1,3,1)
        meth(duck)
        pt(None)
        plt.title('Timed')

        plt.subplot(1,3,2)
        meth(goose_db)
        pt(None)
        plt.title('Mistimed')

        plt.subplot(1,3,3)
        meth_diff(duck-goose_db)
        pt_diff('duck', 'goose_db')
        plt.title('Timed - Mistimed')

        plt.tight_layout()

    else:
        meth(duck)
        pt(None)
    
    #copy so you don't overwrite reference
    tabs.append((k, copy.deepcopy(fig)))
    plt.close(fig)

prepareHtmlReport(tabs, exp, run, f'/Outer-Products/{run}')

#1D Bins
if op_info['bin_bool']:
    for j, (bin, cents) in enumerate(zip(op_info['bintypes'], op_info['bincents'])):
        tabs = pn.Tabs([])

        for k in keys_1d:
            if op_info['goose_bool']:
                fig = plt.figure(figsize=plot_size_3fig)
            else:
                fig = plt.figure()

            #skip anything that isn't an array
            if data[k].shape[-1] == 1:
                continue

            ax = axes.get(k, np.arange(data[k].shape[-1]))

            dims = data[k].ndim-1
            if dims > 1:
                s = tuple(i for i in np.arange(dims) if i != j)
                duck = ss.downbin_full(data[k], op_info['Ntot'], axis=s)[0]
            else:
                duck = data[k]

            if op_info['goose_bool']:
                plt.subplot(1,3,1)
                plt.pcolormesh(ax, cents, duck, cmap='jet')
                plt.xlabel(k)
                plt.ylabel(bin)
                plt.colorbar()
                plt.title('Timed')

                dims = goose[k].ndim-1
                if dims > 1:
                    s = tuple(i for i in np.arange(dims) if i != j)
                    goose_db = ss.downbin_full(goose[k], goose_info['Ntot'], axis=s)[0]
                else:
                    goose_db = goose[k]

                plt.subplot(1,3,2)
                plt.pcolormesh(ax, cents, goose_db, cmap='jet')
                plt.xlabel(k)
                plt.ylabel(bin)
                plt.colorbar()
                plt.title('Mistimed')

                plt.subplot(1,3,3)
                d = duck - goose_db
                plt.pcolormesh(ax, cents, d, cmap='seismic')
                plt.xlabel(k)
                plt.ylabel(bin)
                plt.colorbar()
                plt.clim([-np.max(np.abs(d)), np.max(np.abs(d))])
                plt.title('Timed - Mistimed')

                plt.tight_layout()

            else:
                plt.pcolormesh(ax, cents, duck, cmap='jet')
                plt.xlabel(k)
                plt.ylabel(bin)
                plt.colorbar()

            #copy so you don't overwrite reference
            tabs.append((k, copy.deepcopy(fig)))
            plt.close(fig)

        prepareHtmlReport(tabs, exp, run, f'/1D-Binned/{run}/{bin}')
    