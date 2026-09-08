import numpy as np
import h5py
import matplotlib.pyplot as plt
import argparse
import importlib
import sys
import holoviews as hv
import copy
import os

sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
        ".."
    )
)

from tmo_utils import spook_support as ss
from configs.config_utils import common_config_arguments, find_job_config_location, gen_fname
from tmo_utils.utils import downbinOM

sys.path.append('/sdf/group/lcls/ds/tools/smalldata_tools/pedplot/summaries/')
import panel as pn
from summary_utils import prepareHtmlReport

hv.extension('bokeh')

common_args = {'tools':['crosshair'], 'axiswise':True, 'framewise':True, 'shared_axes': False}

scantab_file = '/sdf/data/lcls/ds/tmo/{}/results/scantab/run{}_scantab.h5'.format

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
gen_cnfg = importlib.import_module("configs.general_config")
job_config = importlib.import_module(job_config_location)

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
    #skip anything that isn't an array
    if data[k].shape[-1] == 1:
        continue

    ax = axes.get(k, np.arange(data[k].shape[-1]))

    dims = data[k].ndim-1
    s = tuple(i for i in np.arange(dims))
    duck = ss.downbin_full(data[k], op_info['Ntot'], axis=s)[0]
    
    if op_info['goose_bool']:
        dims = goose[k].ndim-1
        s = tuple(i for i in np.arange(dims))
        goose_db = ss.downbin_full(goose[k], goose_info['Ntot'], axis=s)[0]
        
        def get_overlay(downbin_factor, **kwargs):
            dbom = downbinOM(ax.shape[0], downbin_factor)
            d = dbom @ duck
            g = dbom @ goose_db
            dmg = d-g
            return hv.NdOverlay({'timed': hv.Curve((ax, d), f'{k}_ax', k), 'mistimed': hv.Curve((ax, g), f'{k}_ax', k), 'diff': hv.Curve((ax, dmg), f'{k}_ax', k)}, kdims = 'laser').opts(**common_args)

        # dimen = hv.Dimension('downbin_factor', values = np.arange(1, 101), default=1)
        # tot = hv.DynamicMap(get_overlay, kdims=[dimen])

        tot = get_overlay(1)

    else:
        def downbin_duck(downbin_factor, **kwargs):
            dbom = downbinOM(ax.shape[0], downbin_factor)
            return hv.Curve((dbom @ ax, dbom @ duck), f'{k}_ax', k).opts(title = 'duck', **common_args)

        # tot = hv.DynamicMap(downbin_duck, kdims=['downbin_factor'])
        # tot.redim.values(downbin_factor=[1, 10, 100])

        tot = downbin_duck(1)
    
    #copy so you don't overwrite reference
    tabs.append((k, copy.deepcopy(tot)))

prepareHtmlReport(tabs, exp, run, f'/1D-Spectra/{run}')

#outer products
tabs = pn.Tabs([])

for k in keys_2d:
    k1, k2 = k.split('t')
    
    ax1, ax2 = axes.get(k1, np.arange(data[k1].shape[-1])), axes.get(k2, np.arange(data[k2].shape[-1]))

    if (data[k1].shape[-1] == 1) and (data[k2].shape[-1] == 1):
        continue
    elif (data[k1].shape[-1] == 1):
        meth = lambda x: hv.Curve((ax2, x.squeeze()), k2, k).opts(**common_args)
    elif (data[k2].shape[-1] == 1):
        meth = lambda x: hv.Curve((ax1, x.squeeze()), k1, k).opts(**common_args)
    else:
        meth = lambda x: hv.Image(x[::-1], bounds = (ax2[0], ax1[0], ax2[-1], ax1[-1]), kdims=[f'x ({k2})', f'y ({k1})']).opts(colorbar=True, cmap='jet', **common_args)
        # meth = lambda x: hv.HeatMap((ax2, ax1, x), kdims=[f'x ({k2})', f'y ({k1})'], vdims=f'z ({k})').opts(cmap='terrain', colorbar=True)


    dims = data[k].ndim-2
    s = tuple(i for i in np.arange(dims))
    duck = ss.downbin_full(data[k], op_info['Ntot'], axis=s)[0]
    tot = meth(duck)
    
    # if op_info['goose_bool']:
    #     dims = goose[k].ndim-1
    #     s = tuple(i for i in np.arange(dims))
    #     goose_db = ss.downbin_full(goose[k], goose_info['Ntot'], axis=s)[0]
        
    #     def get_overlay(downbin_factor, **kwargs):
    #         dbom = downbinOM(ax.shape[0], downbin_factor)
    #         d = dbom @ duck
    #         g = dbom @ goose_db
    #         dmg = d-g
    #         return hv.NdOverlay({'timed': hv.Curve((ax, d), f'{k}_ax', k), 'mistimed': hv.Curve((ax, g), f'{k}_ax', k), 'diff': hv.Curve((ax, dmg), f'{k}_ax', k)}, kdims = 'laser').opts(axiswise=True, framewise=True)

    #     # dimen = hv.Dimension('downbin_factor', values = np.arange(1, 101), default=1)
    #     # tot = hv.DynamicMap(get_overlay, kdims=[dimen])

    #     tot = get_overlay(1)

    # else:
    #     def downbin_duck(downbin_factor, **kwargs):
    #         dbom = downbinOM(ax.shape[0], downbin_factor)
    #         return hv.Curve((dbom @ ax, dbom @ duck), f'{k}_ax', k).opts(title = 'duck', tools = ['hover'], hover_mode = 'vline')

    #     # tot = hv.DynamicMap(downbin_duck, kdims=['downbin_factor'])
    #     # tot.redim.values(downbin_factor=[1, 10, 100])

    #     tot = downbin_dick(1)
    
    #copy so you don't overwrite reference
    tabs.append((k, copy.deepcopy(tot)))

prepareHtmlReport(tabs, exp, run, f'/Outer-Products/{run}')
    