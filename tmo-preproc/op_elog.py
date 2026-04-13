#!/usr/bin/env python
# coding: utf-8

# In[29]:


import sys
import argparse
import importlib
import h5py
import os
import ast


import psana as ps
import numpy as np
import pandas as pd

from scipy.signal import find_peaks

import matplotlib.pyplot as plt 
from matplotlib import colors
plt.style.use('bmh')

gen_cnfg = importlib.import_module('configs.general_config')

key2angle = {'K':0, 'L':22, 'M':45, 'N':67, 'O':90, 'P':112, 'Q':135, 'R':157, 'S':180, 'T':202, 'U':225, 'V':247, 'W': 270, 'X':292, 'Y': 315, 'Z':337}

def gen_cnfg_name(args):
    out = f'configs.op_{gen_cnfg.endstation}_config'
    if len(args.config) > 0:
        out = out + f'_{args.config}'
    return out

def get_scantab_fpath():
    scantabFpaths = []
    for runs in ARGS.run:
        if not os.path.exists(f"{DROOT_DIR}/results/scantab/run{runs}_scantab.h5"):
            return "missing_scantab"
        scantabFpaths.append(f"{DROOT_DIR}/results/scantab/run{runs}_scantab.h5")
    return scantabFpaths

def gen_fname(args, cnfg):
    out = f"run{args.run[0 if len(args.run) == 1 else slice(None)]}"
    if len(cnfg.suffix) > 0:
        out = out + f"_{cnfg.suffix}"
    if args.preview:
        out = out + f"_preview"
    return out

def cnfg2rej_roi(fh):
    cnfg_file = fh['cnfg'][()].decode('utf-8')
    for line in cnfg_file.split('\n'):
        if 'FZP_reject_roi = ' in line:
            return line
    return 'Error'

def cnfg2bintype(fh):
    cnfg_file = fh['cnfg'][()].decode('utf-8')
    for line in cnfg_file.split('\n'):
        if 'bin_type = ' in line:
            split_type_line = line.split('\'' or '\"')
    msk = ('bin_type' not in split_type_line) and (len(split_type_line)!=0)
    bin_type = split_type_line[msk]

    return bin_type

sys.path.append('/sdf/group/lcls/ds/tools/smalldata_tools/pedplot/summaries/')
import panel as pn
from summary_utils import prepareHtmlReport

parser = argparse.ArgumentParser(description=f'FZPx{gen_cnfg.endstation.upper()} OuterProduct Application')
parser.add_argument('-r', '--run', nargs='+', action='extend', type=int, required=True, help='Run number')
parser.add_argument("--preview", help='To preview the scan tab and FZP ROI', action='store_true')
parser.add_argument('-c', '--config', type=str, help=f'Suffix for the config file to be read e.g., ops_{gen_cnfg.endstation}FZP_config_suffix.py', default='')
parser.add_argument('-b', '--bypass', type=bool, help='Still prints out memory calculations, but always proceeds to op accum', default=False)
# parser.add_argument('-bintype', '--bintype', help="Binning criteria, current options are 'gmd' and 'xgmd'.", default=None, choices=["gmd", "xgmd"])
ARGS = parser.parse_args()

# In[37]:
cnfg_path = gen_cnfg_name(ARGS)
cnfg = importlib.import_module(cnfg_path)

run = ARGS.run
exp= gen_cnfg.EXPNAME
DROOT_DIR = f"/sdf/data/lcls/ds/tmo/{exp}"
SCANTABS = get_scantab_fpath()
OUT_DIR = f"{DROOT_DIR}/scratch/op"
outH5Fname = f"{OUT_DIR}/{gen_fname(ARGS, cnfg)}.h5"

data = {}
op_info = {}

gmd = False
if SCANTABS != 'missing_scantab':
    for scantab in SCANTABS:
        with h5py.File(scantab) as hf:
            for i, key in enumerate(hf.keys()):
                if (key == 'gmd_mj') or (key == 'xgmd_mj'):
                    op_info[f'{key}_{i}'] = hf[key][...]
                    gmd = True

mbes_tof_list = ['B','D','F']
mrco_tof_list = ['K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'S', 'T', 'U', 'V', 'W', 'X', 'Y', 'Z']
dream_tof_list = ['L','S']

possible_averages = ['A'] + mbes_tof_list + mrco_tof_list + dream_tof_list
cnfgs = ['FZPcfg','MBEScfg']
mbes_tofs = False
mrco_tofs = False
dream_tofs = False
rej_diag = False

with h5py.File(outH5Fname) as fh:
    for key in fh.keys():
        if key in possible_averages:
            data[key] = fh[key][...]
            if key in mbes_tof_list:
                mbes_tofs = True
            if key in mrco_tof_list:
                mrco_tofs = True
            if key in dream_tof_list:
                dream_tofs = True
        elif key == 'FZPcfg':
            op_info['FZPROI0'] = fh['FZPcfg'].attrs['roi'][0]
        elif key == 'MBEScfg':
            op_info['MBESROI'] = fh['MBEScfg'].attrs.get('roi', np.array([0,59400]))
        elif key[0:3] == 'rej':
            op_info[key] = fh[key][...]
            rej_diag = True
        elif key == 'Ntot':
            op_info[key] = fh[key][...]
        elif (key == 'I') or (key == 'J'):
            data[key] = fh[key][...]

        rej_roi = cnfg2rej_roi(fh)
    try:
        # op_info['bin_types'] = ast.literal_eval(fh.attrs['bin_types'][()].decode('utf-8'))
        op_info['bin_types'] = np.array(ast.literal_eval(fh.attrs['bin_types']))
    except:
        op_info['bin_types'] = None

if gmd:
    p1 = plt.figure()

    gmd_mj = []
    xgmd_mj = []

    for key in op_info.keys():
        if 'xgmd_mj' in key:
            xgmd_mj = np.concatenate([xgmd_mj, op_info[key]])
        elif 'gmd_mj' in key:
            gmd_mj = np.concatenate([gmd_mj, op_info[key]])


    plt.hist(gmd_mj*1000, np.arange(1,35), histtype='step', label='GMD')
    plt.hist(xgmd_mj*1000, np.arange(1,35), histtype='step', label='xGMD')
    plt.legend()
    plt.xlabel('Pulse Energy in uJ')
    plt.ylabel('Scantab Counts')
    plt.title(f'Pulse Energy Distribution')

    tabs = pn.Tabs(p1)

    prepareHtmlReport(tabs,exp,run[0],f"/Pulse-Energy/{run}")

if ('A' in data.keys()):
    p1 = plt.figure()

    binfold_shape = len(data['A'].shape[:-1])
    sum_over = tuple(range(binfold_shape))
    fzpaxis = np.arange(op_info['FZPROI0'],op_info['FZPROI0']+data['A'].shape[-1])
    plt.plot(fzpaxis, np.nanmean(data['A'], axis=sum_over))
    plt.xlabel('FZP (px)')
    plt.title(f'Mean FZP Spectrum\n{rej_roi}')
    if '(' in rej_roi:
        L = rej_roi.index('(')
        R = rej_roi.index(')')
        rej_roi_tuple = ast.literal_eval(rej_roi[L:R+1])
        plt.axvline(rej_roi_tuple[0], ls='--')
        plt.axvline(rej_roi_tuple[1], ls='--')

    tabs = pn.Tabs(p1)

    prepareHtmlReport(tabs,exp,run[0],f"/Mean-FZP-Spectrum/{run}")

if (gen_cnfg.endstation == 'mbes') and mbes_tofs:
    p1 = plt.figure()

    tof_axis = np.arange(*op_info['MBESROI'])*(168.353e-6)

    for key in data.keys():
        if (key == 'B'):
            binfold_shape = len(data[key].shape[:-1])
            sum_over = tuple(range(binfold_shape))
            plt.plot(tof_axis, np.nanmean(data[key], axis=sum_over), label='Inner')
        elif (key == 'D'):
            binfold_shape = len(data[key].shape[:-1])
            sum_over = tuple(range(binfold_shape))
            plt.plot(tof_axis, np.nanmean(data[key], axis=sum_over), label='Outer')

    plt.xlabel('Time of Flight (us)')
    plt.title('Electron Time of Flight Spectra')
    plt.legend()

    tabs = pn.Tabs(p1)

    prepareHtmlReport(tabs,exp,run[0],f"/Mean-EToF-Spectrum/{run}")

if (gen_cnfg.endstation == 'mrco') and mrco_tofs:
    cmap = plt.get_cmap('rainbow')

    p1 = plt.figure()

    tof_axis = np.arange(*op_info['MBESROI'])*(168.353e-6)
    angle_axis = np.array([key2angle[i] for i in mrco_tof_list])

    # tof_2d_angle = np.zeros((len(mrco_tof_list), data[mrco_tof_list[0]].shape[-1]))

    ind_offsets = np.zeros(len(mrco_tof_list), dtype = 'int')

    for key in data.keys():
        for i, key in enumerate(mrco_tof_list):
            binfold_shape = len(data[key].shape[:-1])
            sum_over = tuple(range(binfold_shape))
            light_ind = find_peaks(data[key],height = 0.2*np.max(data[key]), distance=int(100/op_info['MBESROI'][2]))[0][0]
            ind_offsets[i] = light_ind
            # tof_2d_angle[i] = np.nanmean(data[key], axis=sum_over)


    tof_2d_angle = np.zeros((len(mrco_tof_list), data[mrco_tof_list[0]].shape[0]-np.max(ind_offsets)))
    eff_tof = np.arange(0, tof_2d_angle.shape[1])*op_info['MBESROI'][2]*(168.353e-6)
    angles = np.array([key2angle[i] for i in mrco_tof_list])
    slices = []

    t0s = pd.DataFrame([i for i in zip(angles, mrco_tof_list, tof_axis[ind_offsets])], columns = ['Angle', 'Keymap', 't0 (us)'])

    for key in data.keys():
        for i, key in enumerate(mrco_tof_list):
            binfold_shape = len(data[key].shape[:-1])
            sum_over = tuple(range(binfold_shape))
            trim = np.max(ind_offsets)-ind_offsets[i]
            slice_temp = slice(ind_offsets[i],data[mrco_tof_list[0]].shape[0]-trim)
            slices.append(slice_temp)
            tof_2d_angle[i] = np.nanmean(data[key][slice_temp], axis=sum_over)

    plt.pcolormesh(eff_tof, angle_axis, tof_2d_angle, cmap='jet')
    plt.ylabel(r'Angle ($^o$)')


    # for key in data.keys():
    #     if key in mrco_tof_list:
    #         color = cmap(key2angle[key]/360)
    #         binfold_shape = len(data[key].shape[:-1])
    #         sum_over = tuple(range(binfold_shape))
    #         plt.plot(tof_axis, np.nanmean(data[key], axis=sum_over), color=color, label=key2angle[key])

    plt.xlabel('Time of Flight (us - $t_0$)')
    if gen_cnfg.hitfind:
        plt.title('Angle Resolved Electron Time of Flight Spectra')
    else:
        plt.title('Angle Resolved Electron Time of Flight Waveforms')
    # plt.legend(loc='center left', bbox_to_anchor=(1, 0.5))

    # plt.tight_layout()

    plt.colorbar()

    tabs = pn.Tabs(('Spectra',p1),('Time 0s', t0s))

    prepareHtmlReport(tabs,exp,run[0],f"/Mean-EToF-Spectrum/{run}")

if (gen_cnfg.endstation == 'mbes') and mbes_tofs and ('gmd' in op_info['bin_types']):

    p1 = plt.figure(figsize=(5,7))

    tofs = [i for i in data.keys() if i in mbes_tof_list]
    ind = np.where(op_info['bin_types'] == 'gmd')[0]
    binfold_shape = len(data[tofs[0]].shape[:-2])
    sum_over = tuple([i for i in range(len(data[tofs[0]].shape)) if (i!=len(data[tofs[0]].shape)-1) and (i!=ind)])
    Ntot_temp = np.nanmean(op_info['Ntot'], axis=sum_over)
    tof_temp = np.zeros(data[tofs[0]].shape)
    for tof in tofs:
        tof_temp += np.array([Ntot_temp[i]*data[tof][i] for i in range(data[tof].shape[0])])

    plt.subplot(2,1,1)
    plt.pcolormesh(tof_axis, data['I']*1000, tof_temp, cmap='jet')
    plt.xlabel('Time of Flight (us)')
    plt.ylabel('GMD (uJ)')
    plt.colorbar(label='Counts')
    plt.title('Counts against Pulse Energy')

    plt.subplot(2,1,2)
    plt.plot((data['I']*1000).flatten(), np.sum(tof_temp,axis=1))
    plt.xlabel('Pulse Energy (uJ)')
    plt.ylabel('Counts')
    plt.title('Sum Over All Peaks')

    plt.suptitle('Saturation Check')
    plt.tight_layout()

    tabs = pn.Tabs(p1)

    prepareHtmlReport(tabs,exp,run[0],f"/Saturation-Check/{run}")

if (gen_cnfg.endstation == 'mrco') and mrco_tofs and ('gmd' in op_info['bin_types']):

    p1 = plt.figure(figsize=(5,7))

    tofs = [i for i in data.keys() if i in mrco_tof_list]
    ind = np.where(op_info['bin_types'] == 'gmd')[0]
    binfold_shape = len(data[tofs[0]].shape[:-2])
    sum_over = tuple([i for i in range(len(data[tofs[0]].shape)) if (i!=len(data[tofs[0]].shape)-1) and (i!=ind)])
    Ntot_temp = np.nanmean(op_info['Ntot'], axis=sum_over)
    tof_temp = np.zeros(data[tofs[0]].shape)
    for tof in tofs:
        tof_temp += np.array([Ntot_temp[i]*data[tof][i] for i in range(data[tof].shape[0])])

    plt.subplot(2,1,1)
    plt.pcolormesh(tof_axis, data['I']*1000, tof_temp, cmap='jet')
    plt.xlabel('Time of Flight (us)')
    plt.ylabel('GMD (uJ)')
    plt.colorbar(label='Counts')
    plt.title('Counts against Pulse Energy')

    plt.subplot(2,1,2)
    plt.plot((data['I']*1000).flatten(), np.sum(tof_temp,axis=1))
    plt.xlabel('Pulse Energy (uJ)')
    plt.ylabel('Counts')
    plt.title('Sum Over All Peaks')

    plt.suptitle('Saturation Check')
    plt.tight_layout()

    tabs = pn.Tabs(p1)

    prepareHtmlReport(tabs,exp,run[0],f"/Saturation-Check/{run}")

if (gen_cnfg.endstation == 'mrco') and mrco_tofs and ('gmd' in op_info['bin_types']):

    p1 = plt.figure(figsize=(5,7))

    tofs = [i for i in data.keys() if i in mrco_tof_list]
    ind = np.where(op_info['bin_types'] == 'gmd')[0]
    binfold_shape = len(data[tofs[0]].shape[:-2])
    sum_over = tuple([i for i in range(len(data[tofs[0]].shape)) if (i!=len(data[tofs[0]].shape)-1) and (i!=ind)])
    Ntot_temp = np.nanmean(op_info['Ntot'], axis=sum_over)
    tof_temp = np.zeros(data[tofs[0]].shape)
    for tof in tofs:
        tof_temp += np.array([Ntot_temp[i]*data[tof][i] for i in range(data[tof].shape[0])])

    plt.subplot(2,1,1)
    plt.pcolormesh(tof_axis, data['I']*1000, tof_temp, cmap='jet')
    plt.xlabel('Time of Flight (us)')
    plt.ylabel('GMD (uJ)')
    plt.colorbar(label='Counts')
    plt.title('Counts against Pulse Energy')

    plt.subplot(2,1,2)
    plt.plot((data['I']*1000).flatten(), np.sum(tof_temp,axis=1))
    plt.xlabel('Pulse Energy (uJ)')
    plt.ylabel('Counts')
    plt.title('Sum Over All Peaks')

    plt.suptitle('Saturation Check')
    plt.tight_layout()

    tabs = pn.Tabs(p1)

    prepareHtmlReport(tabs,exp,run[0],f"/Saturation-Check/{run}")


if rej_diag:
    p1 = plt.figure()

    xs = []
    ys = []

    for key in op_info.keys():
        if (key[0:3] == 'rej') and (key != 'rej_fzproi'):
            xs.append(key[4:])
            ys.append(op_info[key][0])

    ax = plt.barh(xs, ys)
    plt.bar_label(ax, ys)
    plt.xscale('log')
    plt.xlabel('Counts')
    plt.title('Bad Shots')

    tabs = pn.Tabs(p1)

    prepareHtmlReport(tabs,exp,run[0],f"/Bad_Shots/{run}")




