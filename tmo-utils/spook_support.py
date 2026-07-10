import numpy as np
import h5py
import time
import ast
import matplotlib.pyplot as plt
import scipy.interpolate as spi
import scipy.optimize as spo
import itertools as it
import scipy.special as spspec
from tqdm import tqdm

import sys
import os

sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
        ".."
    )
)

from utils import downbinOM

class HiddenPrints:
    '''
    Run this class as `with HiddenPrints():` to suppress all print outputs
    '''
    def __enter__(self):
        self._original_stdout = sys.stdout
        sys.stdout = open(os.devnull, 'w')

    def __exit__(self, exc_type, exc_val, exc_tb):
        sys.stdout.close()
        sys.stdout = self._original_stdout

def downbin_full(matrix_array, Ntot, axis=0):
    # if len(np.array(axis)) == 0:
    #     return matrix_array, Ntot
    shape_diff = len(matrix_array.shape) - len(Ntot.shape)
    diff_tuple = tuple(slice(None) for i in range(len(Ntot.shape))) + tuple(np.newaxis for i in range(shape_diff))
    Ntot_new = Ntot[diff_tuple]
    Ntot_sum = np.sum(Ntot_new,axis=axis)
    return np.sum(matrix_array*Ntot_new, axis=axis)/np.sum(Ntot_new,axis=axis), Ntot_sum.reshape(np.array(Ntot)[np.array(axis)].shape)

def load_op(exp, run, keys, evrs, folds = False, tab=False, op_suffix = None, combine = False):
    tic = time.time()

    print('*----------------------------------------------------*')
    print("  Starting John's Outer Product Accumulator Loader")
    print('*----------------------------------------------------*\n')

    if combine:
        runs = run
    else:
        runs = [run]

    datas = {}
    axess = {}
    op_infos = {}

    data_export = {}
    axes_export = {}
    op_info_export = {}

    op_dir = f'/sdf/data/lcls/ds/tmo/{exp}/scratch/op'

    for iter_num, run in enumerate(runs):
        data = {}
        axes = {}
        op_info = {}
        op_info['bin_bool'] = False

        if isinstance(op_suffix, str):
            op_h5 = f'{op_dir}/run{run}_{op_suffix}.h5'
        else:
            op_h5 = f'{op_dir}/run{run}.h5'

        with h5py.File(op_h5) as hf:
            if iter_num == 0:
                print('Keys in *.h5 file(s):')
                print('-----------------')
                print('matrices')
                for key in hf['matrices'].keys():
                    print(f'\t{key}')
                print('axes')
                for key in hf['axes'].keys():
                    print(f'\t{key}')
                print('info')
                for key in hf['info'].keys():
                    print(f'\t{key}')
                print("")
                if tab:
                    print('tab')
                    for key in hf['tab'].keys():
                        print(f'\t{key}')
                    print("")

            for key in hf['axes'].keys():
                axes.update({key: hf['axes'][key][...]})

            for key in hf['info'].keys():
                if key == 'bintypes':
                    op_info['bintypes'] = ast.literal_eval(hf['info']['bintypes'][()].decode('utf-8'))
                    op_info['bin_bool'] = True
                elif key == 'binedges':
                    op_info['binedges'] = [np.array(i) for i in ast.literal_eval(hf['info']['binedges'][()].decode('utf-8'))]
                    op_info['bincents'] = [(i[1:] + i[:-1])/2 for i in op_info['binedges']]
                else:
                    op_info.update({key: hf['info'][key][...]})

            for key in keys:
                data[key] = hf['matrices'][key][...]
                if folds:
                    data[f'{key}_folds'] = hf['matrices'][f'{key}_folds'][...]

            if tab:
                op_info['tab'] = True
                op_info['timestamps_tab'] = hf['tab']['timestamp'][...]
                op_info['binidxs_tab'] = hf['tab']['binidx'][...]
                key_unq = np.unique(np.concatenate([i.split('t') for i in keys]))
                for key in key_unq:
                    data[f'{key}_tab'] = hf['tab'][key][...]
            else:
                op_info['tab'] = False

            print('*---------------*')
            print(f'     Run {run}')
            print('*---------------*\n')

            if op_info['bin_bool']:
                print('Binning detected:')
                print('-----------------')
                print(f'{len(op_info["bintypes"])} bin(s) detected of type {op_info["bintypes"]}')
                for bint in range(len(op_info["bintypes"])):
                    print(f'\t{op_info["bintypes"][bint]} edges ({len(op_info["binedges"][bint])-1} bins): {op_info["binedges"][bint]}')
                print(f'\tTotal shots in each of {op_info["Ntot"].flatten().shape[0]} op bins: {op_info["Ntot"]}\n')
            else:
                print('No binning detected...\n')
            if folds:
                print('Folds detected:')
                print('-----------------')
                print(f'Total shots in each of {op_info["Ntot_folds"].flatten().shape[0]} folds: {op_info["Ntot_folds"]}\n')     
            if tab:
                print('Tabulated data detected:')
                print('-----------------')
                print(f'{data[str(key)+"_tab"].shape[0]} shots in tab data\n')

            print('Shot Statistics:')
            print('-----------------')
            print(f'Total shots in run {run}: {np.sum(op_info["Ntot"])/1e6} million\n')

            if combine:
                datas[run] = data
                axess[run] = axes
                op_infos[run] = op_info
            else:
                data_export = data
                axes_export = axes
                op_info_export = op_info
        
    if combine:
        print('*---------------------*')
        print(f'Combining {len(runs)} Runs...')
        print('*---------------------*\n')
        for key in datas[runs[0]].keys():
            if 'tab' in key:
                data_export[key] = np.vstack([datas[run][key] for run in runs])
            elif 'folds' in key:
                data_key_temp = np.array([datas[run][key] for run in runs])
                Ntot_folds_key_temp = np.array([op_infos[run]['Ntot_folds'] for run in runs])
                data_export[key], op_info_export['Ntot_folds'] = downbin_full(data_key_temp, Ntot_folds_key_temp)
            else:
                data_key_temp = np.array([datas[run][key] for run in runs])
                Ntot_key_temp = np.array([op_infos[run]['Ntot'] for run in runs])
                data_export[key], op_info_export['Ntot'] = downbin_full(data_key_temp, Ntot_key_temp, axis=0)

        for key in op_infos[runs[0]].keys():
            if ('timestamp' in key) or ('binidxs' in key):
                op_info_export[key] = np.concatenate([op_infos[run][key] for run in runs])
            elif 'Ntot' not in key:
                op_info_export[key] = op_infos[runs[0]][key]

        axes_export = axess[runs[0]]
    
    if op_info_export['bin_bool']:
        op_info_export['num_bins'] = len(op_info_export['bintypes'])

    goose_export = {}
    goose_info_export = op_info_export.copy()

    if (evrs <= 0) or ('evr_281' not in op_info_export.get('bintypes', [])):
        op_info_export['goose_bool'] = False
    else:
        print(f'Processing goose')
        op_info_export['goose_bool'] = True
        goose_info_export['goose_bool'] = True
        if evrs == 1:
            print('\tMaking a single goose background')
        else:
            print('\tMaking a goose background for each bin')
        goose_bin_ind = op_info_export['bintypes'].index('evr_281')

        if op_info['tab']:
            duck_msk = np.array([True if i[goose_bin_ind] == 0 else False for i in op_info_export['binidxs_tab']])
            goose_msk = ~duck_msk

        for key in data_export:
            if 'tab' in key:
                goose_export[key] = data_export[key][goose_msk]
                data_export[key] = data_export[key][duck_msk]
                continue
            elif 'folds' in key:
                duck_Ntot = np.take(op_info_export['Ntot_folds'], 0, goose_bin_ind)
                goose_Ntot = np.take(op_info_export['Ntot_folds'], 1, goose_bin_ind)
            else:
                duck_Ntot = np.take(op_info_export['Ntot'], 0, goose_bin_ind)
                goose_Ntot = np.take(op_info_export['Ntot'], 1, goose_bin_ind)

            duck_m = np.take(data_export[key], 0, goose_bin_ind)
            goose_m = np.take(data_export[key], 1, goose_bin_ind)

            if (evrs == 1) and (len(op_info_export['bintypes']) != 1):
                goose_m, goose_Ntot = downbin_full(goose_m, goose_Ntot, axis=tuple(i for i in range(len(op_info_export['bintypes'])-1)))
                goose_m = np.expand_dims(goose_m, 0)

            if (len(op_info_export['bintypes']) == 1):
                duck_m = np.expand_dims(duck_m, 0)
                goose_m = np.expand_dims(goose_m, 0)

            data_export[key] = duck_m
            goose_export[key] = goose_m

        it = ['Ntot']
        if folds:
            it += ['Ntot_folds']

        btl = len(op_info_export['bintypes']) == 1

        if op_info['tab']:
            goose_info_export['timestamps_tab'] = goose_info_export['timestamps_tab'][goose_msk]
            op_info_export['timestamps_tab'] = op_info_export['timestamps_tab'][duck_msk]

            op_info_export['binidxs_tab'] = np.delete(op_info_export['binidxs_tab'][duck_msk], [goose_bin_ind], axis=1)

            if evrs == 1:
                goose_info_export['binidxs_tab'] = np.zeros((sum(goose_msk), 1), dtype=int)
            else:
                goose_info_export['binidxs_tab'] = np.delete(goose_info_export['binidxs_tab'][goose_msk], [goose_bin_ind], axis=1)

        for key in it:
            op_info_export[key] = np.take(op_info_export[key], 0, goose_bin_ind)
            if evrs == 1:
                goose_info_export[key] = np.take(goose_info_export[key], 1, goose_bin_ind)
                goose_info_export[key] = np.expand_dims(goose_info_export[key], 0)
                
                if 'tab' in key:
                    continue
                elif 'folds' in key:
                    axs = len(goose_info_export[key].shape)-1
                    goose_info_export[key] = np.sum(goose_info_export[key], axis=tuple(a for a in range(axs)))   
                else:
                    goose_info_export[key] = np.sum(goose_info_export[key])   

                goose_info_export[key] = np.expand_dims(goose_info_export[key], 0)
                
            else:
                goose_info_export[key] = np.take(goose_info_export[key], 1, goose_bin_ind)
                if btl:
                    goose_info_export[key] = np.expand_dims(goose_info_export[key], 0)

            if btl:
                op_info_export[key] = np.expand_dims(op_info_export[key], 0)

        if (evrs == 1) or btl:
            del goose_info_export['bintypes'], goose_info_export['binedges'], goose_info_export['num_bins'], goose_info_export['bincents']
            goose_info_export['bin_bool'] = False
        else:
            if 'evr_281' in goose_info_export['bintypes']:
                for key in ['bintypes', 'binedges', 'bincents']:
                    goose_info_export[key].pop(goose_bin_ind)     

        if btl:
            del op_info_export['bintypes'], op_info_export['binedges'], op_info_export['num_bins'], op_info_export['bincents']
            op_info_export['bin_bool'] = False
        else:
            if 'evr_281' in op_info_export['bintypes']:
                for key in ['bintypes', 'binedges', 'bincents']:
                    op_info_export[key].pop(goose_bin_ind)   

        if op_info_export['bin_bool']:
            op_info_export['num_bins'] = len(op_info_export['bintypes'])

        if goose_info_export['bin_bool']:
            goose_info_export['num_bins'] = len(goose_info_export['bintypes'])           

        print(f'\tDuck/Goose Ratio: {np.sum(op_info_export["Ntot"])/np.sum(goose_info_export["Ntot"]):.2f}\n')

    print('*------------------------------*')
    print(f'Loading Complete in {time.time()-tic:.2f} s')
    print('*------------------------------*')
    
    return data_export, op_info_export, goose_export, goose_info_export, axes_export

def calc_resid(a1, a2):
    '''
    Calculates the residual between an interpolated spectrum and a linear fit of alpha and beta
    '''
    alpha, beta = a1
    spec1, spec2 = a2
    return np.sum(np.abs(alpha*(spec1 - beta) - spec2)**2)

def min_interp(inds, spec_iter, interp):
    '''
    Minimizer function for fit residuals
    '''
    return spo.minimize(calc_resid, x0=[1,20], args = ([spec_iter, interp[inds]]), method='Nelder-Mead')['x']

def fzp_corr_v3(axis, spec, l=8):
    '''
    Applies the FZP interpolation correction and outputs the correction arrays. Correction applied as gains*(spec-bgs)

    Inputs
        axis (np.array): axis of spectrum to correct (usually FZP axis in px)
        spec (np.array): spectrum to correct (average FZP spectrum)
        l (int, optional): period to correct over (default is 8)

    Returns
        gains (np.array): spectrum length vector of gains to multiply background corrected spectrum
        bgs (np.array): spectrum length vector of backgrounds to subtract before gain correction
        corr_spec (np.array): input spec after correction
    '''
    gains = np.zeros(spec.shape[0])
    bgs = np.zeros(spec.shape[0])

    for i in range(l):
        offset = i
        inds = np.arange(l+offset,spec.shape[0]-(l+1)+offset,l)
        fzpaxis_iter = axis[inds]
        msk_left = fzpaxis_iter <= 1024
        msk_right = fzpaxis_iter > 1024
        A_iter = spec[inds]
        if i == 0:
            f = spi.interp1d(fzpaxis_iter, A_iter, kind='quadratic', fill_value='extrapolate')
            inter = f(axis)
        gains[inds[msk_left]], bgs[inds[msk_left]] = min_interp(inds[msk_left], A_iter[msk_left], inter)
        gains[inds[msk_right]], bgs[inds[msk_right]] = min_interp(inds[msk_right], A_iter[msk_right], inter)

    corr_spec = gains*(spec - bgs)
    
    return gains, bgs, corr_spec

def peak_broadener(arr, start, threshold):
    '''
    Scans left and right on an array from a given start point until the value of the array goes below the threshold value of the starting point and returns indices

    Inputs
        arr (np.array): array to iterate over
        start (int): location to start looking (usually a peak maximum)
        threshold (float): fraction of starting value to terminate scan

    Returns
        inds (np.array): array of indicies that satisfy the criteria
    '''
    inds = []
    val = arr[start]
    iter_ind = start
    
    while (val >= arr[start] * threshold):
        inds.append(iter_ind)
        iter_ind += 1
        if iter_ind == len(arr):
            break
        val = arr[iter_ind]
    
    val = arr[start]
    iter_ind = start
    
    while val >= arr[start] * threshold:
        inds.append(iter_ind)
        iter_ind -= 1
        if iter_ind < 0:
            break
        val = arr[iter_ind]
    
    inds = np.unique(inds)
    return inds

def fzp_processing(axes, data, fzpcorrection, fzp_correction_range, cut_zeros_range=None, trim_range=None, cc_q=True, plot=True):
    data = data.copy()
    
    if cc_q:
        gains, bgs, corr_spec = fzp_corr_v3(axes['A'], np.nanmean(data['A'], 0))

        for key in data.keys():
            if 'AtA' in key:
                if 'folds' in key:
                    suff = '_folds'
                else:
                    suff = ''
                AtA = data[key]
                betatA = np.apply_along_axis(lambda x: x*bgs, -2, np.expand_dims(data['A'+suff], -2))
                Atb = np.apply_along_axis(lambda x: x*bgs, -1, np.expand_dims(data['A'+suff], -1))
                corr = AtA - betatA - Atb
                corr = np.apply_along_axis(lambda x: x + bgs, -2, corr)
                corr = np.apply_along_axis(lambda x: x + bgs, -1, corr)
                corr = np.apply_along_axis(lambda x: x * gains, -2, corr)
                corr = np.apply_along_axis(lambda x: x * gains, -1, corr)
                data[key] = np.copy(corr)
            elif ('A' in key) and ('t' in key):
                if '_tab' in key:
                    continue
                elif '_folds' in key:
                    keyt = key[:-6]
                    suff = '_folds'
                else:
                    keyt = key
                    suff = ''
                key_split = keyt.split('t')
                A_ind = key_split.index('A')
                other_key = key_split[1-A_ind]+suff
                betatb = np.apply_along_axis(lambda x: x*bgs, A_ind-2, np.expand_dims(data[other_key], A_ind-2))
                data[key] = np.apply_along_axis(lambda x: x * gains, A_ind-2, data[key] - betatb)

        data['A'] = np.apply_along_axis(lambda x: x*gains, -1, np.apply_along_axis(lambda x: x-bgs, -1, data['A']))
        
        if 'A_tab' in data:
            data['A_tab'] = np.apply_along_axis(lambda x: x*gains, -1, np.apply_along_axis(lambda x: x-bgs, -1, data['A_tab']))
    else:
        gains, bgs = None, None
        
    avg_spec = np.nanmean(data['A'], axis=0)

    if isinstance(cut_zeros_range, type(None)):
        inds = peak_broadener(avg_spec, np.argmax(avg_spec), np.exp(-5))
        cut_zeros_range = (axes['A'][np.min(inds)], axes['A'][np.max(inds)])
    if isinstance(trim_range, type(None)):
        inds = peak_broadener(avg_spec, np.argmax(avg_spec), np.exp(-1))
        trim_range = (axes['A'][np.min(inds)], axes['A'][np.max(inds)])

    correction_slice = slice(fzp_correction_range[0]-axes['A'][0], fzp_correction_range[1]-axes['A'][0], None)
    cut_zeros_slice = slice(cut_zeros_range[0]-fzp_correction_range[0], cut_zeros_range[1]-fzp_correction_range[0], None)
    trim_slice = slice(trim_range[0]-cut_zeros_range[0], trim_range[1]-cut_zeros_range[0], None)

    if plot:
        if isinstance(fzpcorrection, np.ndarray):
            plt.plot(axes['A'][correction_slice], np.nansum(data['A'][:,correction_slice] * fzpcorrection.T,0))
            plt.ylabel('xGMD (uJ)')
        else:
            plt.plot(axes['A'][correction_slice], np.nansum(data['A'][:,correction_slice],0))
            plt.ylabel('FZP Intensity')
        plt.axvline(cut_zeros_range[0], c='k', ls='--')
        plt.axvline(cut_zeros_range[1], c='k', ls='--')
        plt.axvline(trim_range[0], c='r', ls='--')
        plt.axvline(trim_range[1], c='r', ls='--')
        plt.xlabel('FZP (px)')

    return data, correction_slice, cut_zeros_slice, trim_slice, gains, bgs


def spook_processing(data, op_info, axes, correction_slice, trim_range, tof_keys, ToFdownbin = None, fzpdownbin = None, meansub=True, fzpcorrection=None, alpha=None, cut_zeros_slice=None, b_mask=None, sum_not_mean=False):
    print(f'Starting Spook Processing...')
    data_processed = {}
    axes_processed = {}

    if meansub:
        db_avg = {}

    for key in data.keys():
        print(f'\nStarting processing of {key}')
        if '_folds' in key:
            keyt = key[:-6]
            fold_bool = True
        elif '_tab' in key:
            keyt = key[:-4]
            if meansub:
                print(f'WARNING!!!!! DO NOT DO CROSS VALIDATION WITH MEANSUB')
        else:
            keyt = key
            fold_bool = False
        key_split = np.array(keyt.split('t'))
        key_dim = len(key_split)

        matrix = data[key]
        
        if 'A' in key_split:
            temp_inds = np.where(key_split == 'A')[0]
            neg_inds = temp_inds - key_dim

            #Trim to correction_slice
            print(f'\tCutting A to correction_slice')
            for i in neg_inds:
                matrix = np.apply_along_axis(lambda x: x[correction_slice], i, matrix)
            axes_processed['A'] = axes['A'][correction_slice]

            #FZP correction
            if isinstance(fzpcorrection, np.ndarray):
                print(f'\tApplying FZP Gain Correction')
                for i in neg_inds:
                    matrix = np.apply_along_axis(lambda x: x*fzpcorrection, i, matrix)

            #Cut Zeros Slice
            if isinstance(cut_zeros_slice, slice):
                print(f'\tCutting Zeros')
                for i in neg_inds:
                    matrix = np.apply_along_axis(lambda x: x[cut_zeros_slice], i, matrix)
                axes_processed['A'] = axes_processed['A'][cut_zeros_slice]

            #FZP Downbinning
            if isinstance(fzpdownbin, int):
                print(f'\tDownbinning FZP')
                aOM = downbinOM(axes_processed['A'].shape[0], fzpdownbin)
                if (0 in temp_inds) and (key_dim != 1):
                    matrix = aOM @ matrix
                elif key_dim == 1:
                    matrix = matrix @ aOM.T
                if (1 in temp_inds) and (key_dim != 1):
                    matrix = matrix @ aOM.T
                axes_processed['A'] = aOM @ axes_processed['A']

            #Output Variables
            trim_inds = np.argwhere((axes_processed['A'] > trim_range[0]) & (axes_processed['A'] < trim_range[1])).squeeze()
            axes_processed['trim_inds'] = trim_inds

        #ToF Downbinning
        dim_red_bools = np.zeros_like(key_split, dtype=bool)
        shape = np.zeros_like(key_split, dtype=int)
        for i, key_split_individual in enumerate(key_split):
            if key_split_individual in tof_keys:
                dim_red_bools[i] = True
                shape[i] = axes[key_split_individual].shape[0]
            else:
                dim_red_bools[i] = False

        if isinstance(ToFdownbin, int) and (True in dim_red_bools):
            print(f'\tPerforming Corrections on eToF')
            if key_dim == 1:
                matrix = matrix @ downbinOM(shape[0], ToFdownbin).T
                axes_processed[key_split[0]] = axes[key_split[0]] @ downbinOM(shape[0], ToFdownbin).T
            else:
                temp_inds = np.where(dim_red_bools == True)[0]
                if 0 in temp_inds:
                    matrix = downbinOM(shape[0], ToFdownbin) @ matrix
                    axes_processed[key_split[0]] = axes[key_split[0]] @ downbinOM(shape[0], ToFdownbin).T
                if 1 in temp_inds:
                    matrix = matrix @ downbinOM(shape[1], ToFdownbin).T
                    axes_processed[key_split[1]] = axes[key_split[1]] @ downbinOM(shape[1], ToFdownbin).T

        #Mean Subtraction
        if (meansub) and (key_dim != 1):
            print(f'\tPerforming mean subtraction')
            if fold_bool:
                key1 = f'{key_split[0]}_folds'
                key2 = f'{key_split[1]}_folds'
            else:
                key1 = key_split[0]
                key2 = key_split[1]

            uncorr = np.expand_dims(db_avg[key1], -1) * np.expand_dims(db_avg[key2], -2)
            matrix = matrix - uncorr
        elif (meansub) and (key_dim == 1):
            db_avg[key] = matrix

        #Dimension Reduction
        if isinstance(b_mask, dict) and (True in dim_red_bools):
            print(f'\tPerforming dimension reduction')
            if isinstance(ToFdownbin, int):
                raise AssertionError(f'You cannot both downbin and mask... Turn one off')
            temp_inds = np.where(dim_red_bools == True)[0]
            neg_inds = temp_inds - key_dim

            if -2 in neg_inds:
                roid = np.apply_along_axis(lambda x: x[b_mask[key_split[0]]], -2, matrix)
                if sum_not_mean:
                    matrix = np.sum(roid, axis=-2)
                else:
                    matrix = np.mean(roid, axis=-2)
            if -1 in neg_inds:
                roid = np.apply_along_axis(lambda x: x[b_mask[key_split[-1]]], -1, matrix)
                if sum_not_mean:
                    matrix = np.sum(roid, axis=-1)
                else:
                    matrix = np.mean(roid, axis=-1)

        #save
        data_processed[key] = matrix

    #Third Harmonic Correction
    if (alpha is not None) and isinstance(b_mask, dict):
        print(f'\nPerforming third harmonic correction')
        for key in tof_keys:
            if f'At{key}' in data_processed.keys():
                print(f'\tStarting At{key}')
                data_processed[f'At{key}'] = data_processed[f'At{key}'] - alpha*data_processed['ItA'][..., None]
                if f'At{key}_folds' in data_processed:
                    print(f'\tStarting At{key}_folds')
                    data_processed[f'At{key}_folds'] = data_processed[f'At{key}_folds'] - alpha*data_processed['ItA_folds'][..., None]
            if f'{key}t{key}' in data_processed.keys():
                print(f'\tStarting {key}t{key}')
                data_processed[f'{key}t{key}'] = data_processed[f'{key}t{key}'] - 2 * alpha * data_processed[f'It{key}'][..., None] + alpha**2 * data_processed[f'ItI'][..., None, None]
                if f'{key}t{key}_folds' in data_processed.keys():
                    data_processed[f'{key}t{key}_folds'] = data_processed[f'{key}t{key}_folds'] - 2 * alpha * data_processed[f'It{key}_folds'][..., None] + alpha**2 * data_processed[f'ItI_folds'][..., None, None]

    return data_processed, axes_processed

def prep_jackknife(keys, data, op_info):
    del1_matrices = []

    print('Modifying matrices for jack-knife correction')
    for i, key in enumerate(keys):
        print(f'Starting matrix {i+1}: {key}')
        n_bins = op_info.get('num_bins', 1)
        dim = len(data[key].shape) - n_bins
        full_m = np.expand_dims(data[key], -dim-1)
        fold_m = np.copy(data[f'{key}_folds'])
        full_Ntot = np.expand_dims(op_info['Ntot'], tuple(-(i+1) for i in range(dim+1)))
        fold_Ntot = np.expand_dims(op_info['Ntot_folds'], tuple(-(i+1) for i in range(dim)))

        new_m = (full_Ntot * full_m - fold_Ntot * fold_m)/(full_Ntot - fold_Ntot)
        del1_matrices.append(new_m)

    return del1_matrices

def spook_jackknife_routine(solver, lsmooth, lsparse, keys, data, op_info, sigma=1):
    keys_proc = [f'AtA'] + [f'At{i}' for i in keys]
    
    if 'AtA_folds' not in data:
        print('No folds found, skipping jackknife analysis')
        return None, None, None, None

    del1_matrices = prep_jackknife(keys_proc, data, op_info)
    AtA = del1_matrices[0]
    Atkeys = del1_matrices[1:]

    n_bins = op_info.get('num_bins', 1)
    bins_shape = AtA.shape[:-3]
    folds_num = AtA.shape[-3]
    dim_AtM = len(del1_matrices[1].shape) - n_bins - 1
    if dim_AtM == 1:
        dim_spook = (AtA.shape[-1], )
    else:
        dim_spook = (AtA.shape[-1], Atkeys[0].shape[-1])

    out_means, out_errs, out_mnt, out_pnt = [], [], [], []

    for AtM in Atkeys:
        means = np.zeros(bins_shape+dim_spook)
        errs = np.zeros_like(means)
        mnt = np.zeros_like(means)
        pnt = np.zeros_like(means)
        for i in it.product(*[np.arange(j) for j in bins_shape]):
            inds = np.array(i)

            X0_holder = np.zeros((folds_num, )+dim_spook)

            for j in range(folds_num):
                ind = tuple(np.append(inds, j))
                spook = solver(AtM[ind], AtA[ind], 'contracted', lsmooth=lsmooth, lsparse=lsparse)
                X0_holder[j] = spook.getXopt().squeeze()

            m = np.mean(X0_holder, axis=0)
            sig = np.sqrt((folds_num - 1)/folds_num * np.sum((X0_holder - m[None, ...])**2, axis=0))
            means[inds] = np.copy(m)
            errs[inds] = np.copy(sig)
            mnt[inds] = m - sigma*sig
            pnt[inds] = m + sigma*sig

        out_means.append(means)
        out_errs.append(errs)
        out_mnt.append(mnt)
        out_pnt.append(pnt)

    return out_means, out_errs, out_mnt, out_pnt

def contract_tab(mats, data, op_info):
    bins_shape = data['AtA'].shape[:-2]

    out = []
    Ns = []

    for mat in mats:
        keys = mat.split('t')
        new_mat = np.zeros(data[mat].shape)
        Ntots = np.zeros(bins_shape)

        for i in it.product(*[np.arange(i) for i in bins_shape]):
            inds = tuple(i)
            aw = np.argwhere(op_info['binidxs_tab'] == np.array(inds))
            mask = np.sum(aw, axis=tuple((np.arange(len(aw.shape), dtype=int)[1:])))
            
            new_mat[inds] = data[f'{keys[0]}_tab'][mask].T @ data[f'{keys[1]}_tab'][mask]
            Ntots[inds] = mask.shape[0]
        
        out.append(new_mat)
        Ns.append(Ntots)

    tab = [data[f'{keys[0]}_tab'], data[f'{keys[1]}_tab']]

    return out, tab, Ntots

def hyp_scan_single(solver, AtA_train, AtM_train, A_tab, M_tab, num_params_coarse=10, num_params_fine=10):
    lsps = np.logspace(-10, 6, num_params_coarse)
    lsms = np.logspace(-10, 6, num_params_coarse)

    ax1 = np.zeros(num_params_coarse**2)
    ax2 = np.zeros(num_params_coarse**2)
    plls = np.zeros(num_params_coarse**2)

    ax1[:] = ax2[:] = plls[:] = np.nan
    
    spook = solver(AtM_train, AtA_train, 'contracted', lsmooth=(1,0), lsparse=1.0)

    for i, (sp, sm) in enumerate(it.product(lsps, lsms)):
        ax1[i] = sm
        ax2[i] = sp
        with HiddenPrints():
            X0 = spook.getXopt(lsmooth=(sm, 0), lsparse=sp)
        Ax_val = (A_tab @ X0).squeeze()
        Ax_pos = Ax_val > 0
        Ax_pos = Ax_pos & (M_tab <= 20)

        plls[i] = (np.sum(Ax_val[Ax_pos]) + np.sum(np.log(spspec.factorial(M_tab[Ax_pos]))) - np.sum(np.log(Ax_val[Ax_pos]))*np.sum(M_tab[Ax_pos]))/Ax_pos.shape[0]

    min_arg = np.argmin(plls).squeeze()
    lsp_coarse = ax2[min_arg]
    lsm_coarse = ax1[min_arg]

    out = {'lsp_coarse': ax2, 'lsm_coarse': ax1, 'pll_coarse': plls, 'min_coarse': min_arg}

    sp_ind = np.argwhere(lsp_coarse == lsps).squeeze()
    sm_ind = np.argwhere(lsm_coarse == lsms).squeeze()

    lsps = np.logspace(np.log10(lsps[sp_ind])-1,np.log10(lsps[sp_ind])+1, num_params_fine)
    lsms = np.logspace(np.log10(lsms[sm_ind])-1,np.log10(lsms[sm_ind])+1, num_params_fine)

    ax1 = np.zeros(num_params_fine**2)
    ax2 = np.zeros(num_params_fine**2)
    plls = np.zeros(num_params_fine**2)

    ax1[:] = ax2[:] = plls[:] = np.nan

    for i, (sp, sm) in enumerate(it.product(lsps, lsms)):
        ax1[i] = sm
        ax2[i] = sp
        with HiddenPrints():
            X0 = spook.getXopt(lsmooth=(sm, 0), lsparse=sp)
        Ax_val = (A_tab @ X0).squeeze()
        Ax_pos = Ax_val > 0
        Ax_pos = Ax_pos & (M_tab <= 20)

        plls[i] = (np.sum(Ax_val[Ax_pos]) + np.sum(np.log(spspec.factorial(M_tab[Ax_pos]))) - np.sum(np.log(Ax_val[Ax_pos]))*np.sum(M_tab[Ax_pos]))/Ax_pos.shape[0]

    min_arg = np.argmin(plls).squeeze()
    lsp_coarse = ax2[min_arg]
    lsm_coarse = ax1[min_arg]

    out.update({'lsp_fine': ax2, 'lsm_fine': ax1, 'pll_fine': plls, 'min_fine': min_arg})

    return lsm_coarse, lsp_coarse, out

def tv_routine(solver, key, data, op_info):
    print(f'Starting Train and Validate Routine')
    print('\tPreparing Matrices')
    n_bins = op_info.get('num_bins', 1)
    bins_shape = data['AtA'].shape[:-2]
    if len(bins_shape) == 0:
        bins_shape = (1,)

    dim_AtM = len(data[f'At{key}'].shape) - n_bins

    [AtA_val, AtM_val], [A_tab, M_tab], N_val = contract_tab(['AtA', f'At{key}'], data, op_info)
    
    AtA_train = data['AtA'] * op_info['Ntot'][..., None, None] - AtA_val * N_val[..., None, None] / (op_info['Ntot'] - N_val)[..., None, None]
    AtM_train = data[f'At{key}'] * np.expand_dims(op_info['Ntot'], tuple(-(i+1) for i in range(dim_AtM))) - AtM_val * np.expand_dims(N_val, tuple(-(i+1) for i in range(dim_AtM))) / np.expand_dims(op_info['Ntot'] - N_val, tuple(-(i+1) for i in range(dim_AtM)))
    
    lsms = np.zeros(bins_shape)
    lsps = np.zeros(bins_shape)
    output_dict = {'inds': []}

    print('\tStepping into hyperparameter search')

    for i in tqdm(it.product(*[np.arange(i) for i in bins_shape]), total = np.prod(bins_shape)):
        inds = tuple(i)
        aw = np.argwhere(op_info['binidxs_tab'] == np.array(inds))
        mask = np.sum(aw, axis=tuple((np.arange(len(aw.shape), dtype=int)[1:])))

        AtA_train_iter = AtA_train[inds]
        AtM_train_iter = AtM_train[inds]
        A_tab_iter = A_tab[mask]
        M_tab_iter = M_tab[mask]

        lsms[inds], lsps[inds], out = hyp_scan_single(solver, AtA_train_iter, AtM_train_iter, A_tab_iter, M_tab_iter)
        output_dict.update({f'{key}_{inds}': val for key, val in out.items()})
        output_dict['inds'].append(inds)

    print(f'\tsmoothness: {lsms}')
    print(f'\tsparsity: {lsps}')

    return lsms, lsps, output_dict
    
    


def spook_routine(key, SpookSolver, lsmooth, lsparse, sigma, data, op_info, downbin=False):
    
    n_bins = op_info.get('num_bins', 1)
    bins_shape = data['AtA'].shape[:-2]
    if len(bins_shape) == 0:
        bins_shape = (1,)

    dim_AtM = len(data[f'At{key}'].shape) - n_bins

    if dim_AtM == 1:
        dim_spook = (data['AtA'].shape[-1], )
    else:
        dim_spook = (data['AtA'].shape[-1], data[f'At{key}'].shape[-1])
    
    if 'AtA_folds' in data:
        folds_bool = True
    else:
        folds_bool = False

    data_temp = data.copy()
    op_info_temp = op_info.copy()

    if downbin:
        AtA, op_info_temp['Ntot'] = downbin_full(data['AtA'], op_info['Ntot'], axis=tuple(i for i in range(n_bins)))
        AtM = downbin_full(data[f'At{key}'], op_info['Ntot'], axis=tuple(i for i in range(n_bins)))[0]
        data_temp['AtA'], data_temp[f'At{key}'] = np.expand_dims(AtA, 0), np.expand_dims(AtM, 0)

        if folds_bool:
            AtA_folds, op_info_temp['Ntot_folds'] = downbin_full(data['AtA_folds'], op_info['Ntot_folds'], axis=tuple(i for i in range(n_bins)))
            AtM_folds = downbin_full(data[f'At{key}_folds'], op_info['Ntot_folds'], axis=tuple(i for i in range(n_bins)))[0]
            data_temp['AtA_folds'], data_temp[f'At{key}_folds'] = np.expand_dims(AtA_folds, 0), np.expand_dims(AtM_folds, 0)

        if op_info['tab']:
            op_info_temp['binidxs_tab'] = np.zeros((data_temp['A_tab'].shape[0], 1))

        op_info_temp['bin_bool'] = False
        op_info_temp['num_bins'] = 1
        n_bins = 1
        bins_shape = (1, )

    if op_info['tab'] and ((lsmooth is None) or (lsparse is None)):
        lsms, lsps, output_dict = tv_routine(SpookSolver, key, data_temp, op_info_temp)
    else:
        lsms = np.ones(bins_shape) * lsmooth[0]
        lsps = np.ones(bins_shape) * lsparse
        output_dict = {}

    X0s = np.zeros(bins_shape + dim_spook)

    for i in it.product(*[np.arange(i) for i in bins_shape]):
        inds = tuple(i)

        spook = SpookSolver(data_temp[f'At{key}'][inds], data_temp['AtA'][inds], 'contracted', lsmooth=(lsms[inds], 0), lsparse=lsps[inds])
        X0s[inds] = spook.getXopt().squeeze()

    if folds_bool:
        means, errs, mnts, pnts = [i[0] for i in spook_jackknife_routine(SpookSolver, lsms[inds], lsps[inds], [key],
                                                                                data_temp, op_info_temp, sigma=sigma)]
    else:
        means, errs, mnts, pnts = X0s, np.zeros_like(X0s), X0s, X0s

    return X0s, means, errs, mnts, pnts, output_dict
    
def plot_hyp_scan(scan_dict, norm='linear', ncols=4, scan='fine'):
    if 'inds' not in scan_dict:
        print('No hyperparameter scan to plot')
        return None

    n_plots = len(scan_dict['inds'])

    for i, ind in enumerate(scan_dict['inds']):
        plt.subplot(n_plots//ncols+1, ncols, i+1)
        lsp_fine = scan_dict[f'lsp_{scan}_{ind}']
        lsm_fine = scan_dict[f'lsm_{scan}_{ind}']
        pll = scan_dict[f'pll_{scan}_{ind}']

        plt.scatter(lsp_fine, lsm_fine, c=pll, cmap='jet', norm=norm)
        plt.gca().axes.set_xscale('log')
        plt.gca().axes.set_yscale('log')
        plt.colorbar()

        plt.xlabel('Sparsity')
        plt.ylabel('Smoothness')
        plt.title(f'Bin: {ind}')

    plt.suptitle(f'{scan} hyperparameter search')
    plt.tight_layout()
    plt.show()



        