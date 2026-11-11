###############################################################################################
#                               Spooktroscopy Support Tools                                   #
#          This code is used to make processing spooktroscopy easier in notebooks             #
#                   There's a lot in here so I'm going to try to organize it                  #
###############################################################################################

###############################################################################################
#                                                                                             #
#                                    IMPORT STATEMENTS                                        #
#                                                                                             #
#                           Import packages and helpful functions                             #
#                                                                                             #
###############################################################################################

import numpy as np
import h5py
import time
import ast
import string
import matplotlib.pyplot as plt
import scipy.interpolate as spi
import scipy.optimize as spo
import itertools as it
import scipy.special as spspec
from tqdm import tqdm

import sys
import os

from tmo_utils.utils import downbinOM, downbin_full






















###############################################################################################
#                                                                                             #
#                                      MISCELLANEOUS                                          #
#                                                                                             #
#                     Helpful functions that are of miscellaneous use                         #
#                                                                                             #
###############################################################################################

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
    '''
    Along a specified axis combine all bins weighted by number of shots

    Inputs
        matrix_array (np.ndarray): array to integrate over
        Ntot (np.ndarray): number of shots in each bin
        axis (int | tuple, optional): axis to perform operation over (default is 0)

    Returns
        np.ndarray: new matrix
        np.ndarray: new Ntot
    '''
    # if len(np.array(axis)) == 0:
    #     return matrix_array, Ntot
    shape_diff = len(matrix_array.shape) - len(Ntot.shape)
    diff_tuple = tuple(slice(None) for i in range(len(Ntot.shape))) + tuple(np.newaxis for i in range(shape_diff))
    Ntot_new = Ntot[diff_tuple]
    Ntot_sum = np.nansum(Ntot_new,axis=axis)
    return np.nansum(matrix_array*Ntot_new, axis=axis)/np.nansum(Ntot_new,axis=axis), Ntot_sum#.reshape(np.array(Ntot)[np.array(axis)].shape)

def load_op(exp, run, keys, evrs, folds = False, tab=False, op_suffix = None, combine = False, OUTDIR='hdf5'):
    '''
    Outer product accumulator loader function. This function does a whole bunch of additional processing to load in an outer product accumulator *.h5 file.

    Inputs
        exp (str): experiment number e.g., tmo101269225
        run (int | list[int]): run numbers to load (can pass a list if combine == True)
        keys (list[str]): list of regnames to pull out of outer product file e.g., ['A', 'AtA']
        evrs (int): how to parse goose
            * 0: no goose separation, goose bin (if it exists) is kept as a bin
            * 1: single goose reference, will downbin everything to a single goose reference
            * 2: multiple goose reference, will separate out a goose reference for every bin
        folds (bool, optional): if True, loads in the fold matrices and processes them for every specified key
        tab (bool, optional): if True, loads in all of the tabulated data and processes them for every specified key
        op_suffix (None | str, optional): string suffix for outer product file to load in: run{run}_{suffix}.h5. Passing None pulls run{run}.h5. (default is None)
        combine (bool, optional): if you pass in a list of runs, you can set this flag to True to combine all of the data (default is False)
        OUTDIR (str, optional): 'scratch' or 'hdf5' to point to the correct directory (default is 'hdf5')

    Returns
        data (dict): a dictionary that contains all of the matrices
        op_info (dict): a dictionary that contains information about the number of shots, the binning parameters, &c.
        goose (dict): data equivalent for goose if evrs > 0
        goose_info (dict): op_info equivalent for goose if evrs > 0
        axes (dict): axes for matrices if applicable
    '''
    #this code is a nightmare to upkeep
    #it ends up being really useful I think, but holy moly there are so many edge cases
    #hopefully it's really only adding functionality and not changing it...
    #sorry if this is now your problem - John

    tic = time.time()

    print('*----------------------------------------------------*')
    print("  Starting John's Outer Product Accumulator Loader")
    print('*----------------------------------------------------*\n')

    if combine:
        runs = run
    else:
        runs = [run]

    #dictionaries to keep data during iteration
    datas = {}
    axess = {}
    op_infos = {}

    #final dictionaries after (or not after) combining
    data_export = {}
    axes_export = {}
    op_info_export = {}

    #path to op accum outputs
    if OUTDIR == 'hdf5':
        op_dir = f'/sdf/data/lcls/ds/tmo/{exp}/hdf5/smalldata/op'
    elif OUTDIR == 'scratch':
        op_dir = f'/sdf/data/lcls/ds/tmo/{exp}/scratch/op'
    else:
        raise ValueError(f'{OUTDIR} is not an accepted location')

    #run loop
    for iter_num, run in enumerate(runs):
        #instantiate temporary arrays
        data = {}
        axes = {}
        op_info = {}
        op_info['bin_bool'] = False

        #parse op_suffix variable
        if isinstance(op_suffix, str):
            op_h5 = f'{op_dir}/run{run}_{op_suffix}.h5'
        else:
            op_h5 = f'{op_dir}/run{run}.h5'

        #load in data
        with h5py.File(op_h5) as hf:
            if iter_num == 0:
                #print out all of the keys if this is your first run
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

            #load in all axes
            for key in hf['axes'].keys():
                axes.update({key: hf['axes'][key][...]})

            #parse bin information
            for key in hf['info'].keys():
                if key == 'bintypes':
                    bt = ast.literal_eval(hf['info']['bintypes'][()].decode('utf-8'))
                    if bt == []:
                        continue
                    op_info['bintypes'] = bt
                    op_info['bin_bool'] = True
                elif key == 'binedges':
                    be = [np.array(i) for i in ast.literal_eval(hf['info']['binedges'][()].decode('utf-8'))]
                    if be == []:
                        continue
                    op_info['binedges'] = be
                    op_info['bincents'] = [(i[1:] + i[:-1])/2 for i in be]
                else:
                    op_info.update({key: hf['info'][key][...]})

            #load in matrices
            for key in keys:
                data[key] = hf['matrices'][key][...]
                if folds:
                    data[f'{key}_folds'] = hf['matrices'][f'{key}_folds'][...]

            #load in tabulate data
            if tab:
                op_info['tab'] = True
                op_info['timestamps_tab'] = hf['tab']['timestamp'][...]
                op_info['binidxs_tab'] = hf['tab']['binidx'][...]
                key_unq = np.unique(np.concatenate([i.split('t') for i in keys]))
                for key in key_unq:
                    data[f'{key}_tab'] = hf['tab'][key][...]
            else:
                op_info['tab'] = False

            #print out run information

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

            #save to the appropriate dictionary
            if combine:
                datas[run] = data
                axess[run] = axes
                op_infos[run] = op_info
            else:
                data_export = data
                axes_export = axes
                op_info_export = op_info
        
    #combine runs if applicable
    if combine:
        print('*---------------------*')
        print(f'Combining {len(runs)} Runs...')
        print('*---------------------*\n')

        #data dictionary & Ntot
        for key in datas[runs[0]].keys():
            #tabulated data just gets stacked on top of each other
            if 'tab' in key:
                data_export[key] = np.vstack([datas[run][key] for run in runs])
            #folds get combined, but you need to use Ntot_folds
            elif 'folds' in key:
                data_key_temp = np.array([datas[run][key] for run in runs])
                Ntot_folds_key_temp = np.array([op_infos[run]['Ntot_folds'] for run in runs])
                data_export[key], op_info_export['Ntot_folds'] = downbin_full(data_key_temp, Ntot_folds_key_temp)
            #all other matrices just use Ntot
            else:
                data_key_temp = np.array([datas[run][key] for run in runs])
                Ntot_key_temp = np.array([op_infos[run]['Ntot'] for run in runs])
                data_export[key], op_info_export['Ntot'] = downbin_full(data_key_temp, Ntot_key_temp, axis=0)

        #op_info dictionary
        for key in op_infos[runs[0]].keys():
            #timestamps get concatenated
            if ('timestamp' in key) or ('binidxs' in key):
                op_info_export[key] = np.concatenate([op_infos[run][key] for run in runs])
            #other stuff should remain the same across runs like binning &c. don't combine unlike runs
            elif 'Ntot' not in key:
                op_info_export[key] = op_infos[runs[0]][key]
            #ntot was processed in the data dictionary block since downbin_full handles that procedure

        #axes shouldn't change across runs (if you're combining runs with different axes we have problems)
        axes_export = axess[runs[0]]
    
    #get your number of bins after all of that combining 
    if op_info_export['bin_bool']:
        op_info_export['num_bins'] = len(op_info_export['bintypes'])

    #now we need to move into goose...
    goose_export = {}
    goose_info_export = op_info_export.copy()

    #evrs 0 doesn't care about goose so just move on and set the bool to False
    if (evrs <= 0) or ('evr_281' not in op_info_export.get('bintypes', [])):
        op_info_export['goose_bool'] = False
    #the other evrs do matter though
    else:
        print(f'Processing goose')
        #let the output know we're goosing
        op_info_export['goose_bool'] = True
        goose_info_export['goose_bool'] = True
        if evrs == 1:
            print('\tMaking a single goose background')
        else:
            print('\tMaking a goose background for each bin')
        #find where we're filtering on evr_281
        goose_bin_ind = op_info_export['bintypes'].index('evr_281')

        #the tabulated data needs to know what shots are duck and goose, so make a duck_msk and goose_msk
        if op_info['tab']:
            duck_msk = np.array([True if i[goose_bin_ind] == 0 else False for i in op_info_export['binidxs_tab']])
            goose_msk = ~duck_msk

        #Now we iterate through the dictionaries
        for key in data_export:
            #tabulated DATA just needs to be masked and you're good
            if 'tab' in key:
                goose_export[key] = data_export[key][goose_msk]
                data_export[key] = data_export[key][duck_msk]
                continue
            #separate out Ntot_folds matrix
            elif 'folds' in key:
                duck_Ntot = np.take(op_info_export['Ntot_folds'], 0, goose_bin_ind)
                goose_Ntot = np.take(op_info_export['Ntot_folds'], 1, goose_bin_ind)
            #separate out Ntot matrix
            else:
                duck_Ntot = np.take(op_info_export['Ntot'], 0, goose_bin_ind)
                goose_Ntot = np.take(op_info_export['Ntot'], 1, goose_bin_ind)

            #separate the matrices themselves
            duck_m = np.take(data_export[key], 0, goose_bin_ind)
            goose_m = np.take(data_export[key], 1, goose_bin_ind)

            #downbin if evrs is 1 and add an empty dimension to goose to keep things consistent with the op output for nonbinned data
            if (evrs == 1) and (len(op_info_export['bintypes']) != 1):
                goose_m, goose_Ntot = downbin_full(goose_m, goose_Ntot, axis=tuple(i for i in range(len(op_info_export['bintypes'])-1)))
                goose_m = np.expand_dims(goose_m, 0)

            #if duck/goose is your only binning you need to add an empty dimension to both the duck and goose to keep things consistent with the op output for nonbinned data
            if (len(op_info_export['bintypes']) == 1):
                duck_m = np.expand_dims(duck_m, 0)
                goose_m = np.expand_dims(goose_m, 0)

            #evrs 2 doesn't need any additional downbinning so you don't need to parse anything there, just take the right arrays
            #write the new matrices to export dictionaries
            data_export[key] = duck_m
            goose_export[key] = goose_m

        #make a loop instead of if/else block
        it = ['Ntot']
        if folds:
            it += ['Ntot_folds']

        #variable for dimension expansion if necessary
        btl = len(op_info_export['bintypes']) == 1

        #tab data needs to parse the binidxs
        if op_info['tab']:
            #mask the binidxs
            goose_info_export['timestamps_tab'] = goose_info_export['timestamps_tab'][goose_msk]
            op_info_export['timestamps_tab'] = op_info_export['timestamps_tab'][duck_msk]

            #the rest of these get rid of the duck/goose inds now that you've abstracted those bins
            op_info_export['binidxs_tab'] = np.delete(op_info_export['binidxs_tab'][duck_msk], [goose_bin_ind], axis=1)

            #just set everything to 0 for evrs 1 because there's one goose reference
            if evrs == 1:
                goose_info_export['binidxs_tab'] = np.zeros((sum(goose_msk), 1), dtype=int)
            else:
                goose_info_export['binidxs_tab'] = np.delete(goose_info_export['binidxs_tab'][goose_msk], [goose_bin_ind], axis=1)

        #this just splits the rest of the keys appropriately depending on the evrs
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

        #important to delete bintpyes, edges, num_bins, bincents, and turn bin_bool off if appropriate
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

        #reassess number of bins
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

def corr_seperator(mat, period, mat_dim=2, axis=0):
    '''
    Take a matrix and seperate it into period number matrices along axis

    Inputs
        mat (np.ndarray): matrix to decorrugate
        period (int): period to decorrugate over
        mat_dim (int, optional): dimension of matrix to decorrugate (default is 2)
        axis (int | tuple, optional): int or tuple of axes to apply this correction over (default is 0)

    Returns
        mat_new (np.ndarray): decorrugated matrix, additional dimension added of length period
    '''
    out_shape = list(mat.shape[:-mat_dim] + (period, ) + mat.shape[-mat_dim:])
    if not(isinstance(axis, tuple)):
        axis = (axis, )
    for ax in axis:
        reg_shp = out_shape[-(mat_dim - ax)]
        shp = reg_shp // period
        out_shape[-(mat_dim - ax)] = shp
    mat_new = np.zeros(tuple(out_shape))

    for i in range(period):
        inds = np.arange(i, reg_shp, period)[:shp]
        if len(axis) > 1:
            mat_new[..., i, :, :] = mat[..., inds, :][..., inds]
        elif axis == (1,):
            mat_new[..., i, :, :] = mat[..., :, inds]
        elif mat_dim == 2:
            mat_new[..., i, :, :] = mat[..., inds, :]
        else:
            mat_new[..., i, :] = mat[..., inds]
            
    return mat_new

def corr_recombiner(mat, dim=2):
    '''
    Recombine spooktroscopy results after decorrugation

    Inputs
        mat (np.ndarray): matrix containing the corrugation axis
        dim (int, optional): dimensionality of matrix (default is 2)

    Returns
        out (np.ndarray): corrugation recombined result
    '''
    if dim == 2:
        prods = [np.arange(i) for i in np.take(np.take(mat, 0, axis=-dim), 0, axis=-(dim+1)).shape]
    else:
        prods = [np.arange(i) for i in np.take(mat, 0, axis=-dim).shape]
    period = mat.shape[-(dim+1)]
    temp = np.zeros((period, mat.shape[-dim]*period))
    out_shape = mat.shape[:-(dim+1)] + (mat.shape[-dim]*period, )
    if dim == 2:
        out_shape += mat.shape[-(dim-1):]
    out = np.zeros(out_shape)
    for prod in it.product(*prods):
        for i in range(period):
            if dim == 2:
                trim = mat[tuple(prod[:-1])+(i,)][...,(prod[-1],)].flatten()
            else:
                trim = mat[tuple(prod[:-1])+(i,)].flatten()
            temp[i] = np.interp(np.arange(temp.shape[1]), np.arange(trim.shape[-1])*period+i, trim)
        if dim == 2:
            out[tuple(prod[:-1])+(i,)][...,(prod[-1],)] = np.nanmean(temp, axis=0)[:, None]
        else:
            out[tuple(prod[:-1])] = np.nanmean(temp, axis=0)
    return out














###############################################################################################
#                                                                                             #
#                                      GENERAL SPOOK                                          #
#                                                                                             #
#             Processing functions that are generally useful for spooktroscopy                #
#                                                                                             #
###############################################################################################

def fzp_processing(axes, data, fzpcorrection, fzp_correction_range, cut_zeros_range=None, trim_range=None, cc_q=True, plot=True):
    '''
    Performs processing steps on the zone plate given what we know is important for spooktroscopy. This code is largely to process the ranges properly and perform cc_q. Here is a list of functions:
        * Apply corrugation correction
        * identify trim range and cut zeros range
        * plot fzp spectrum with gain correction

    Inputs
        axes (dict): axes dictionary with 'A' in it (for more information see load_op docstring)
        data (dict): data dictionary with 'A' keys in it (for more information see load_op docstring)
        fzpcorrection (None | np.ndarray): if not None, plot your fzp spectrum with the gain correction applied
        fzp_correction_range (tuple): range to plot over, should match dimensions of fzpcorrection if that's not None. otherwise I just use this as a coarse trim of the FZP
        cut_zeros_range (None | tuple, optional): if None automatically determines where the FZP hits baseline, if tuple, uses those fzp px values (default is None)
        trim_range (None | tuple, optional): if None automatically determines where the FZP reaches 1/e of the max, if tuple, uses those fzp px values (default is None)
        cc_q (bool, optional): if True, adjusts all 'A' matrices to have the fzp_corr_v3 processing (default is True)
        plot (bool, optional): whether or not to plot results

    Returns
        data (dict): updated data dict with adjusted 'A' keys
        correction_slice (slice): slice object that trims the A matrix to be gain corrected
        cut_zeros_slice (slice):  slice object that cuts the A matrix to its baseline point after gain correction
        trim_slice (slice): slice object that trims the A matrix to where there is significant photon density
        gains (np.array): spectrum length vector of gains to multiply background corrected spectrum
        bgs (np.array): spectrum length vector of backgrounds to subtract before gain correction
    '''
    #copy so we don't modify in place
    data = data.copy()
    
    #apply the corrugation correction
    if cc_q:
        #run corrugation correction using the run average A
        gains, bgs, _ = fzp_corr_v3(axes['A'], np.nanmean(data['A'], 0))

        for key in data.keys():
            #AtA requires a bunch of work, but the formula is pretty easy to derive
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
            #AtM or MtA matrices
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

        #do the one dimensional A matrix
        data['A'] = np.apply_along_axis(lambda x: x*gains, -1, np.apply_along_axis(lambda x: x-bgs, -1, data['A']))
        
        #do the tabulated data
        if 'A_tab' in data:
            data['A_tab'] = np.apply_along_axis(lambda x: x*gains, -1, np.apply_along_axis(lambda x: x-bgs, -1, data['A_tab']))
    else:
        #need to output gains and bgs so pass None if not applicable
        gains, bgs = None, None
        
    avg_spec = np.nanmean(data['A'], axis=0)

    #automatically determine the cut and trim ranges based on the mean spectral intensity
    if isinstance(cut_zeros_range, type(None)):
        inds = peak_broadener(avg_spec, np.argmax(avg_spec), np.exp(-5))
        cut_zeros_range = (axes['A'][np.min(inds)], axes['A'][np.max(inds)])
    if isinstance(trim_range, type(None)):
        inds = peak_broadener(avg_spec, np.argmax(avg_spec), np.exp(-1))
        trim_range = (axes['A'][np.min(inds)], axes['A'][np.max(inds)])

    #build slice objects
    correction_slice = slice(fzp_correction_range[0]-axes['A'][0], fzp_correction_range[1]-axes['A'][0], None)
    cut_zeros_slice = slice(cut_zeros_range[0]-fzp_correction_range[0], cut_zeros_range[1]-fzp_correction_range[0], None)
    trim_slice = slice(trim_range[0]-cut_zeros_range[0], trim_range[1]-cut_zeros_range[0], None)

    #plot if you want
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
    '''
    Performs common matrix corrections to the precontracted matrices from the op accum, passed in in a dictionary.

    Inputs
        data (dict): a dictionary that contains all of the matrices (see load_op docstring for more info)
        op_info (dict): a dictionary that contains information about the number of shots, the binning parameters, &c. (see load_op docstring for more info)
        correction_slice (slice): A slice object that corresponds to the range you truncated the fzp gain correction, you can just put slice(None) if you don't want to do any additional trimming
        trim_range (tuple): a range over which there is significant density in your average A
        ToFdownbin (int | None, optional): Factor by which you want to downbin your ToF axis. This really shouldn't need to be done given you should be downbinning in the op accum (default is None)
        fzpdownbin (int | None, optional): Factor by which you want to downbin your FZP axis (default is None)
        meansub (bool, optional): If true, converts matrices to covariance matrices by doing CM1tM2 = M1tM2-<M1>t<M2> (default is True)
        fzpcorrection (np.array | None, optional): FZP correction from JtJ, JtA spooktroscopy, np.array corresponding to correction_slice (default is None)
        alpha (float | None, optional): alpha for third harmonic correction (default is None)
        cut_zeros_slice (slice | None, optional): slice object where the average A is extremely small (essentially 0) to be excluded from spooktroscopy (default is None)
        b_mask (dict | None, optional): Dictionary of ToF masks (default is None)

    Returns
        data_processed (dict): dictionary that contains all of the corrected matrices with the same keys as the input dictionary
        axes_processed (dict): dictionary that contains all of the corrected axes 'trim_inds' is added, which can be used on axes_processed['A']
    '''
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




















###############################################################################################
#                                                                                             #
#                                      JACK KNIFING                                           #
#                                                                                             #
#               Functions relevant to resampling analysis for error analysis                  #
#                                                                                             #
###############################################################################################

def prep_jackknife(keys, data, op_info):
    '''
    Prepare data for a jackknife routine.

    Inputs
        keys (list): list of keys to prepare e.g., ['AtA', 'AtD']
        data (dict): dictionary containing matrices, see load_op docstring for more info
        op_info (dict): dictionary containing info from the op accum, see load_op docstring for more info

    Returns
        del1_matrices (list): list of adjusted matrices in the same order as keys was passed
    '''
    #instantiate output list
    del1_matrices = []

    print('Modifying matrices for jack-knife correction')

    #iterate over each matrix
    for i, key in enumerate(keys):

        print(f'Starting matrix {i+1}: {key}')
        n_bins = op_info.get('num_bins', 1)

        #determine dimension of matrix from shape and the number of bins
        dim = len(data[key].shape) - n_bins
        
        #adjust size of matrix to match the folds
        full_m = np.expand_dims(data[key], -dim-1)
        fold_m = np.copy(data[f'{key}_folds'])

        #adjust size of ntots to match the matrices
        full_Ntot = np.expand_dims(op_info['Ntot'], tuple(-(i+1) for i in range(dim+1)))
        fold_Ntot = np.expand_dims(op_info['Ntot_folds'], tuple(-(i+1) for i in range(dim)))

        #calculate and append new matrix
        new_m = (full_Ntot * full_m - fold_Ntot * fold_m)/(full_Ntot - fold_Ntot)
        del1_matrices.append(new_m)

    return del1_matrices

def spook_jackknife_routine(solver, lsmooth, lsparse, keys, data, op_info, sigma=1):
    '''
    Perform spooktroscopy on each resampled matrix and calculate the error statistics

    Inputs
        solver: spooktroscopy solver e.g., SpookLinSolve
        lsmooth (tuple): smoothness hyperparmeter
        lsparse (float): sparsity hyperparameter
        keys (list[str]): list of tof keys to perform jackknife reconstruction on e.g., ['B', 'D'] 
        op_info (dict): dictionary containing info from the op accum, see load_op docstring for more info
        sigma (float, optional): number of standard deviations for the error bars (default is 1)

    Returns 
        out_means (list): list of reconstructed means
        out_errs (list): list of reconstructed standard deviations
        out_mnt (list): list of mean + sigma*err (error bar minimum)
        out_pnt (list): list of mean - sigma*err (error bar maximum)
        out_all (list): list of X0s for all resamplings
    '''
    #process tofs into AtM matrices
    keys_proc = [f'AtA'] + [f'At{i}' for i in keys]
    
    #skip this function if there are no folds
    if 'AtA_folds' not in data:
        print('No folds found, skipping jackknife analysis')
        return None, None, None, None

    #prepare your matrices for the jackknife reconstruction
    del1_matrices = prep_jackknife(keys_proc, data, op_info)
    AtA = del1_matrices[0]
    Atkeys = del1_matrices[1:]

    #process information about the dimensionality of each matrix
    n_bins = op_info.get('num_bins', 1)
    bins_shape = AtA.shape[:-3]
    folds_num = AtA.shape[-3]
    dim_AtM = len(del1_matrices[1].shape) - n_bins - 1
    if dim_AtM == 1:
        dim_spook = (AtA.shape[-1], )
    else:
        dim_spook = (AtA.shape[-1], Atkeys[0].shape[-1])

    #instantiate the output lists
    out_means, out_errs, out_mnt, out_pnt, out_all = [], [], [], [], []

    #iterate through all of the tofs
    for AtM in Atkeys:
        #instantiate output arrays
        means = np.zeros(bins_shape+dim_spook)
        errs = np.zeros_like(means)
        mnt = np.zeros_like(means)
        pnt = np.zeros_like(means)
        all_X0s = np.zeros(bins_shape + (folds_num, ) + dim_spook)

        #iterate over every bin in the matrix
        for i in it.product(*[np.arange(j) for j in bins_shape]):
            inds = np.array(i)

            X0_holder = np.zeros((folds_num, )+dim_spook)

            #perform spooktroscopy on each fold and write X0 to X0_holder
            for j in range(folds_num):
                ind = tuple(np.append(inds, j))
                spook = solver(AtM[ind], AtA[ind], 'contracted', lsmooth=lsmooth, lsparse=lsparse)
                X0_holder[j] = spook.getXopt().squeeze()

            #statistics including bessel correction
            m = np.mean(X0_holder, axis=0)
            sig = np.sqrt((folds_num - 1)/folds_num * np.sum((X0_holder - m[None, ...])**2, axis=0))
            means[inds] = np.copy(m)
            errs[inds] = np.copy(sig)
            mnt[inds] = m - sigma*sig
            pnt[inds] = m + sigma*sig
            all_X0s[i] = np.copy(X0_holder)

        #after every bin, save data to be exported
        out_means.append(means)
        out_errs.append(errs)
        out_mnt.append(mnt)
        out_pnt.append(pnt)
        out_all.append(all_X0s)

    return out_means, out_errs, out_mnt, out_pnt, out_all













###############################################################################################
#                                                                                             #
#                                 HYPERPARMETER SEARCH                                        #
#                                                                                             #
#                     Functions relevant to hyperparameter search procedures                  #
#                                                                                             #
###############################################################################################

def contract_tab(mats, data, op_info):
    '''
    Parse tabulated data, seperate into bins, and create contracted matrices out of them.
    
    Inputs
        mats (list): list of matrices that you want to generate e.g., ['AtA', 'AtD'] should be only two matrices and the mixed one should come second
        data (dict): dictionary containing matrices, see load_op docstring for more info
        op_info (dict): dictionary containing info from the op accum, see load_op docstring for more info

    Returns
        out (list): list of matrices contracted
        tab (list): list containing the tabulated data [A, M]
        Ntots (int): Number of shots
    '''
    #Realistically I should rewrite this function I don't know what I made some choices.

    bins_shape = data['AtA'].shape[:-2]

    #instantiate output
    out = []
    Ns = []

    #iterate over matrices
    for mat in mats:
        #parse shape information
        keys = mat.split('t')
        new_mat = np.zeros(data[mat].shape)
        Ntots = np.zeros(bins_shape)

        #iterate over bins
        for i in it.product(*[np.arange(i) for i in bins_shape]):
            #find bin
            inds = tuple(i)
            resid = np.nanmean((op_info['binidxs_tab'] - np.array(inds)[None, :])**2, axis=1)
            mask = np.argwhere(resid == 0.0).flatten()
            # mask = np.array([i for i in range(op_info['binidxs_tab'].shape[0]) if np.array_equal(op_info['binidxs_tab'][i], np.array(inds))])
            
            #save to bin
            new_mat[inds] = data[f'{keys[0]}_tab'][mask].T @ data[f'{keys[1]}_tab'][mask]
            Ntots[inds] = mask.shape[0]
        
        #save matrix
        out.append(new_mat)
        Ns.append(Ntots)

    #save tabulated information
    tab = [data[f'{keys[0]}_tab'], data[f'{keys[1]}_tab']]

    return out, tab, Ntots

def hyp_scan_single(solver, AtA_train, AtM_train, A_tab, M_tab, num_params_coarse=10, num_params_fine=10):
    '''
    Hyperparameter search for a single AtA and AtM matrix. Does a coarse scan then a finer scan after finding that minimum

    Inputs
        solver: spook solver to use e.g., SpookLinSolve
        AtA_train (np.ndarray): AtA matrix to calculate X0
        AtM_train (np.ndarray): Atb matrix to calculate X0
        A_tab (np.ndarray): tabulated data for the A matrix
        M_tab (np.ndarray): tabulated data for the b matrix
        num_params_coarse (int, optional): number of points for each hyperparameter in the coarse scan (default is 10)
        num_params_fine (int, optional): number of points for each hyperparameter in the fine scan (default is 10)

    Returns
        lsm_coarse (float): optimal smoothness hyperparameter
        lsp_coarse (float): optimal sparsity hyperparameter
        out (dict): information surrounding the hyperparameter scan results, can be used to build map
    '''
    #I should probably rewrite some of this function since it just does the same thing twice

    #coarse scan

    #instantiate search arrays
    lsps = np.logspace(-10, 6, num_params_coarse)
    lsms = np.logspace(-10, 6, num_params_coarse)

    ax1 = np.zeros(num_params_coarse**2)
    ax2 = np.zeros(num_params_coarse**2)
    plls = np.zeros(num_params_coarse**2)

    ax1[:] = ax2[:] = plls[:] = np.nan
    
    #instantiate spook solver that we will just scan over
    spook = solver(AtM_train, AtA_train, 'contracted', lsmooth=(1,0), lsparse=1.0)

    #hyperparameter search
    for i, (sp, sm) in enumerate(it.product(lsps, lsms)):
        ax1[i] = sm
        ax2[i] = sp
        with HiddenPrints():
            X0 = spook.getXopt(lsmooth=(sm, 0), lsparse=sp)
        Ax_val = (A_tab @ X0).squeeze()
        Ax_pos = Ax_val > 0
        Ax_pos = Ax_pos & (M_tab <= 20)

        #poisson log likelihood
        plls[i] = (np.sum(Ax_val[Ax_pos]) + np.sum(np.log(spspec.factorial(M_tab[Ax_pos]))) - np.sum(np.log(Ax_val[Ax_pos])*M_tab[Ax_pos]))/Ax_pos.shape[0]

    #find minimum
    min_arg = np.argmin(plls).squeeze()
    lsp_coarse = ax2[min_arg]
    lsm_coarse = ax1[min_arg]

    #create output dictionary
    out = {'lsp_coarse': ax2, 'lsm_coarse': ax1, 'pll_coarse': plls, 'min_coarse': min_arg}

    #instantiate new search arrays based on output of coarse scan
    sp_ind = np.argwhere(lsp_coarse == lsps).squeeze()
    sm_ind = np.argwhere(lsm_coarse == lsms).squeeze()

    lsps = np.logspace(np.log10(lsps[sp_ind])-1,np.log10(lsps[sp_ind])+1, num_params_fine)
    lsms = np.logspace(np.log10(lsms[sm_ind])-1,np.log10(lsms[sm_ind])+1, num_params_fine)

    ax1 = np.zeros(num_params_fine**2)
    ax2 = np.zeros(num_params_fine**2)
    plls = np.zeros(num_params_fine**2)

    ax1[:] = ax2[:] = plls[:] = np.nan

    #hyperparameter search
    for i, (sp, sm) in enumerate(it.product(lsps, lsms)):
        ax1[i] = sm
        ax2[i] = sp
        with HiddenPrints():
            X0 = spook.getXopt(lsmooth=(sm, 0), lsparse=sp)
        Ax_val = (A_tab @ X0).squeeze()
        Ax_pos = Ax_val > 0
        Ax_pos = Ax_pos & (M_tab <= 20)

        #poisson log likelihood
        plls[i] = (np.sum(Ax_val[Ax_pos]) + np.sum(np.log(spspec.factorial(M_tab[Ax_pos]))) - np.sum(np.log(Ax_val[Ax_pos])*M_tab[Ax_pos]))/Ax_pos.shape[0]

    #find fine scan optimum
    min_arg = np.argmin(plls).squeeze()
    lsp_coarse = ax2[min_arg]
    lsm_coarse = ax1[min_arg]

    #update output dict from fine scan
    out.update({'lsp_fine': ax2, 'lsm_fine': ax1, 'pll_fine': plls, 'min_fine': min_arg})

    return lsm_coarse, lsp_coarse, out

def tv_routine(solver, key, data, op_info):
    '''
    Peform a train and validate routine for a given set of data

    Inputs
        solver: spook solver to use e.g., SpookLinSolve
        key (str): tof key to use e.g. 'D'
        data (dict): dictionary containing matrices, see load_op docstring for more info
        op_info (dict): dictionary containing info from the op accum, see load_op docstring for more info

    Returns
        lsms (np.ndarray): optimal smoothness hyperparameters from search
        lsps (np.ndarray): optimal sparsity hyperparameters from search
        output_dict (dict): information from the hyperparameter scans
    '''

    print(f'Starting Train and Validate Routine')
    print('\tPreparing Matrices')
    #prepare matrices from their binning information
    n_bins = op_info.get('num_bins', 1)
    bins_shape = data['AtA'].shape[:-2]
    if len(bins_shape) == 0:
        bins_shape = (1,)

    dim_AtM = len(data[f'At{key}'].shape) - n_bins

    #contract the tabulated data
    [AtA_val, AtM_val], [A_tab, M_tab], N_val = contract_tab(['AtA', f'At{key}'], data, op_info)
    
    #create training matrices by subtracting the contracted tab matrices
    AtA_train = data['AtA'] * op_info['Ntot'][..., None, None] - AtA_val * N_val[..., None, None] / (op_info['Ntot'] - N_val)[..., None, None]
    AtM_train = data[f'At{key}'] * np.expand_dims(op_info['Ntot'], tuple(-(i+1) for i in range(dim_AtM))) - AtM_val * np.expand_dims(N_val, tuple(-(i+1) for i in range(dim_AtM))) / np.expand_dims(op_info['Ntot'] - N_val, tuple(-(i+1) for i in range(dim_AtM)))

    
    #instantiate outputs
    lsms = np.zeros(bins_shape)
    lsps = np.zeros(bins_shape)
    output_dict = {'inds': []}

    print('\tStepping into hyperparameter search')

    #iterate over all bins and update hyperparameter search results
    for i in tqdm(it.product(*[np.arange(i) for i in bins_shape]), total = np.prod(bins_shape)):
        inds = tuple(i)
        resid = np.nanmean((op_info['binidxs_tab'] - np.array(inds)[None, :])**2, axis=1)
        mask = np.argwhere(resid == 0.0).squeeze()

        AtA_train_iter = AtA_train[inds]
        AtM_train_iter = AtM_train[inds]
        A_tab_iter = A_tab[mask]
        M_tab_iter = M_tab[mask]

        lsms[inds], lsps[inds], out = hyp_scan_single(solver, AtA_train_iter, AtM_train_iter, A_tab_iter, M_tab_iter)
        output_dict.update({f'{key}_{inds}': val for key, val in out.items()})
        output_dict['inds'].append(inds)

    #print results
    print(f'\tsmoothness: {lsms}')
    print(f'\tsparsity: {lsps}')

    return lsms, lsps, output_dict

def plot_hyp_scan(scan_dict, norm='linear', ncols=4, scan='fine'):
    '''
    Plot results of a hyperparameter scan from a dictionary containing information about the hyperparameter scan

    Inputs
        scan_dict (dict): information surrounding hyperparameter scan coming from tv_routine
        norm (str, optional): matplotlib argument for colorbar normalization (default is 'linear')
        ncols (int, optional): number of columns in subplot (default is 4)
        scan ('coarse' | 'fine', optional): which scan to plot (default is 'Fine')
    '''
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

    return None













###############################################################################################
#                                                                                             #
#                                        SPOOK ROUTINE                                        #
#                                                                                             #
#             Spooktroscopy routine that does hyperparameter scan and jackknife               #
#                                                                                             #
###############################################################################################

def spook_routine(key, SpookSolver, lsmooth, lsparse, sigma, data, op_info, downbin=False, cc_q=False):
    '''
    Full spooktroscopy routine equipped to do hyperparameter scans and jackknife resampling

    Inputs
        key (str): key of the tof you want to spook e.g., 'D'
        lsmooth (tuple | None): if None and tab data exists, does a cross validation routine, otherwise pass in your tuple for smoothness
        lsparse (float | None): if None and tab data exists, does a cross validation routine, otherwise pass in your tuple for sparsity
        sigma (float): number of standard deviations to plot for your error bars
        data (dict): dictionary containing matrices, see load_op docstring for more info
        op_info (dict): dictionary containing info from the op accum, see load_op docstring for more info
        downbin (bool, optional): if True, gets rid of all of the bins and does the procedure on the downbinned result (default is False)

    Returns
        X0s (np.ndarray): spooktroscopy results resolved by bin
        means (np.ndarray): jackknife reconstructed results resolved by bin
        errs (np.ndarray): standard deviation from jackknifing
        mnts (np.ndarray): mean-sigma*errs for error bar creation
        pnts (np.ndarray): mean+sigma*errs for error bar creation
        output_dict (dict): information from the hyperparameter scans
        all_X (list | None): List of all resampled X0s or None
    '''
    
    #parse information about the binning of the matrices
    n_bins = op_info.get('num_bins', 1)
    bins_shape = data['AtA'].shape[:-2]
    if len(bins_shape) == 0:
        bins_shape = (1,)

    dim_AtM = len(data[f'At{key}'].shape) - n_bins

    if dim_AtM == 1:
        dim_spook = (data['AtA'].shape[-1], )
    else:
        dim_spook = (data['AtA'].shape[-1], data[f'At{key}'].shape[-1])
    
    #check whether we have folds
    if 'AtA_folds' in data:
        folds_bool = True
    else:
        folds_bool = False

    data_temp = data.copy()
    op_info_temp = op_info.copy()

    #if you want to downbin, downbin all the matrices you need to use
    if downbin:
        #raw matrices
        AtA, op_info_temp['Ntot'] = downbin_full(data['AtA'], op_info['Ntot'], axis=tuple(i for i in range(n_bins)))
        AtM = downbin_full(data[f'At{key}'], op_info['Ntot'], axis=tuple(i for i in range(n_bins)))[0]
        data_temp['AtA'], data_temp[f'At{key}'] = np.expand_dims(AtA, 0), np.expand_dims(AtM, 0)
        op_info_temp['Ntot'] = op_info_temp['Ntot'][:, 0]

        #fold matrices
        if folds_bool:
            AtA_folds, op_info_temp['Ntot_folds'] = downbin_full(data['AtA_folds'], op_info['Ntot_folds'], axis=tuple(i for i in range(n_bins)))
            AtM_folds = downbin_full(data[f'At{key}_folds'], op_info['Ntot_folds'], axis=tuple(i for i in range(n_bins)))[0]
            data_temp['AtA_folds'], data_temp[f'At{key}_folds'] = np.expand_dims(AtA_folds, 0), np.expand_dims(AtM_folds, 0)

        #tabulated data
        if op_info['tab']:
            op_info_temp['binidxs_tab'] = np.zeros((data_temp['A_tab'].shape[0], 1))

        #bookkeeping
        op_info_temp['bin_bool'] = False
        op_info_temp['num_bins'] = 1
        n_bins = 1
        bins_shape = (1, )


    if cc_q:
        if folds_bool:
            raise NotImplementedError
        data_temp['AtA'] = corr_seperator(data_temp['AtA'], 8, mat_dim=2, axis=(0,1))
        data_temp[f'At{key}'] = corr_seperator(data_temp[f'At{key}'], 8, mat_dim=dim_AtM, axis=0)
        if op_info['tab'] and ((lsmooth is None) or (lsparse is None)):
            data_temp['A_tab'] = np.swapaxes(corr_seperator(data_temp['A_tab'], 8, mat_dim=2, axis=1), 0, 1)
            new_binidxs = np.zeros((op_info_temp['binidxs_tab'].shape[0]*8, op_info_temp['binidxs_tab'].shape[1]+1))
            new_A = np.zeros((data_temp['A_tab'].shape[0]*8, data_temp['A_tab'].shape[-1]))
            new_M = np.zeros((data_temp[f'{key}_tab'].shape[0]*8, *data_temp[f'{key}_tab'].shape[1:]))
            for i in range(data_temp['A_tab'].shape[0]):
                for j in range(8):
                    new_binidxs[8*i+j] = np.concatenate([op_info_temp['binidxs_tab'][i], np.array([j])])
                    new_A[8*i+j] = data_temp['A_tab'][i][j]
                    new_M[8*i+j] = data_temp[f'{key}_tab'][i]
            op_info_temp['binidxs_tab'] = new_binidxs
            data_temp['A_tab'] = new_A
            data_temp[f'{key}_tab'] = new_M

        op_info_temp['num_bins'] = op_info_temp.get('num_bins', 1) + 1
        n_bins += 1
        bins_shape = bins_shape + (8, )
        dim_spook = list(dim_spook)
        dim_spook[-dim_AtM] = dim_spook[-dim_AtM]//8
        dim_spook = tuple(dim_spook)

    #perform train and validate procedure if applicable
    if op_info['tab'] and ((lsmooth is None) or (lsparse is None)):
        lsms, lsps, output_dict = tv_routine(SpookSolver, key, data_temp, op_info_temp)
    else:
        lsms = np.ones(bins_shape) * lsmooth[0]
        lsps = np.ones(bins_shape) * lsparse
        output_dict = {}

    X0s = np.zeros(bins_shape + dim_spook)

    #perform main spooktroscopy
    for i in it.product(*[np.arange(i) for i in bins_shape]):
        inds = tuple(i)

        spook = SpookSolver(data_temp[f'At{key}'][inds], data_temp['AtA'][inds], 'contracted', lsmooth=(lsms[inds], 0), lsparse=lsps[inds])
        X0s[inds] = spook.getXopt().squeeze()

    if cc_q:
        X0s = corr_recombiner(X0s, dim=dim_AtM)

    #jackknife if applicable
    if folds_bool:
        means, errs, mnts, pnts, all_X = [i[0] for i in spook_jackknife_routine(SpookSolver, lsms[inds], lsps[inds], [key],
                                                                                data_temp, op_info_temp, sigma=sigma)]
    else:
        means, errs, mnts, pnts, all_X = X0s, np.zeros_like(X0s), X0s, X0s, None

    return X0s, means, errs, mnts, pnts, output_dict, all_X


















###############################################################################################
#                                                                                             #
#                                    DOUBLE REGRESSION                                        #
#                                                                                             #
#                      Routine for Double Regression along GMD or xGMD                        #
#                                                                                             #
###############################################################################################

def dreg_routine(data, reg_key, X0s, rs_X, x_inds = None):
    '''
    Performs a double regression routine for any dimensional spooktroscopy result. Also performs statistical analysis if applicable

    Inputs
        data (dict): data dictionaries containing all of the keys
        reg_key (str): key name for the independent variable to pull out of data
        X0s (np.ndarray): non-resampled X0s where the first bin is the bin to regress over
        rs_X (np.ndarray): resampled X0s where the first bin is the bin to regress over
        x_inds (np.ndarray | None, optional): np.array that defines which bins to regress over, if None then does everything (default is None)

    Returns
        out_slope (np.ndarray): X0s.shape[1:] like array that defines the slope at each point
        out_ints (np.ndarray): X0s.shape[1:] like array that defines the intercept at each point
        sms (np.ndarray): X0s.shape[1:] like array that defines the standard deviation of the slope at each point
        sbs (np.ndarray): X0s.shape[1:] like array that defines the standard deviation of the intercept at each point
    
    '''
    if x_inds is None:
        x_inds = np.arange(data[reg_key].shape[0])


    #instantiate output arrays
    prod = it.product(*[np.arange(i) for i in X0s.shape[1:]])
    out_slope = np.zeros(X0s.shape[1:])
    out_int = np.zeros(X0s.shape[1:])
    sms = np.zeros(X0s.shape[1:])
    sbs = np.zeros(X0s.shape[1:])


    #determine the x-axis
    if rs_X is not None:
        ind_var = data[reg_key+'_folds'][x_inds].flatten()
    else:
        ind_var = data[reg_key][x_inds].flatten()


    for i in prod:
        # Determine the y values for this particular set of values
        if rs_X is not None:
            pts = rs_X[x_inds, :, i].flatten()
        else:
            pts = X0s[(x_inds,) + i].flatten()

        #linear fit
        out_slope[i], out_int[i] = np.polyfit(ind_var, pts, 1)

        #statistical analysis
        if rs_X is not None:
            norm_ind = data[reg_key][x_inds].flatten()
            bess = np.sqrt((rs_X.shape[1] - 1) / rs_X.shape[1])
            ev = out_slope[i] * ind_var + out_int[i]
            sr = np.sqrt(np.sum((pts - ev)**2)/(pts.shape[0] - 2))
            sms[i] = bess * sr * np.sqrt(1 / np.sum((norm_ind - np.mean(norm_ind))**2))
            sbs[i] = bess * sr * np.sqrt(np.sum(norm_ind**2)/(norm_ind.shape[0]*np.sum(norm_ind**2)-np.sum(norm_ind)**2))

    return out_slope, out_int, sms, sbs

def BE_conv(px2ev, fzpaxis, trim_inds, Eaxis, n_bins, out_slope, out_int, sms, sbs, T2E_OM):
    '''
    Convert a 2D mesh with axes of photon energy in axis 0 and tof in axis 1 to a 1D binding energy plot by averaging over a dispersive ROI

    Inputs
        px2ev (lambda): px2ev calibration that takes a pixel value and converts to a photon energy in eV
        fzpaxis (np.ndarray): photon energy axis in eV
        trim_inds (np.ndarray): define active region using indices for the photon energy axis
        Eaxis (np.ndarray): electron kinetic energy axis in eV
        n_bins (int): number of final bins in the binding energy axis
        out_slope (np.ndarray): X0s.shape[1:] like array that defines the slope at each point
        out_ints (np.ndarray): X0s.shape[1:] like array that defines the intercept at each point
        sms (np.ndarray): X0s.shape[1:] like array that defines the standard deviation of the slope at each point
        sbs (np.ndarray): X0s.shape[1:] like array that defines the standard deviation of the intercept at each point
        T2E_OM (np.ndarray): Time to energy rebinning matrix

    Returns
        BE_ax (np.ndarray): binding energy axis in eV
        BEslopes (np.ndarray): out_slope equivalent in binding energy
        BEints (np.ndarray): out_int equivalent in binding energy
        sBEs (np.ndarray): sms equivalent in binding energy
        sBEb (np.ndarray): sbs equivalent in binding energy
    
    '''

    #build BE bins and make sure the axis is in photon energy
    fzpaxis = fzpaxis[trim_inds]
    if px2ev is None:
        raise ValueError('You need to define a photon energy calibration')
    BE_bins = np.linspace(np.max(fzpaxis)-np.max(Eaxis), np.min(fzpaxis)-np.min(Eaxis), n_bins + 1)
    BE_ax = (BE_bins[1:] + BE_bins[:-1])/2

    #Convert everything to KE
    KEslope = out_slope @ T2E_OM.T
    KEint = out_int @ T2E_OM.T
    varKEslope = (sms**2) @ T2E_OM.T
    varKEint = (sbs**2) @ T2E_OM.T

    #instantiate output arrays
    BEslopes = np.zeros(n_bins)
    BEints = np.zeros(n_bins)
    sBEs = np.zeros(n_bins)
    sBEb = np.zeros(n_bins)

    for binidx in range(n_bins):
        slopes_iter, ints_iter, sms_iter, sbs_iter = np.array([]), np.array([]), np.array([]), np.array([])
        for i, hv in enumerate(fzpaxis):
            #for a given photon energy, find an roi that corresponds to this particular binding energy range
            msk = np.argwhere((hv - Eaxis >= BE_bins[binidx]) & (hv - Eaxis <= BE_bins[binidx+1])).flatten()
            #concatenate all binding energy values
            slopes_iter = np.concatenate([slopes_iter, KEslope[i][msk]])
            ints_iter = np.concatenate([ints_iter, KEint[i][msk]])
            sms_iter = np.concatenate([sms_iter, varKEslope[i][msk]])
            sbs_iter = np.concatenate([sbs_iter, varKEint[i][msk]])
        #once we've looped over all the photon energies, do statistics
        BEslopes[binidx] = np.mean(slopes_iter)
        BEints[binidx] = np.mean(ints_iter)
        sBEs[binidx] = np.sqrt(np.sum(sms_iter))
        sBEb[binidx] = np.sqrt(np.sum(sbs_iter))

    return BE_ax, BEslopes, BEints, sBEs, sBEb

















###############################################################################################
#                                                                                             #
#                                    MRCO PROCESSING                                          #
#                                                                                             #
#                     Processing of OP keys for MRCO for Spooktroscopy                        #
#                                                                                             #
###############################################################################################

def tof_combiner(data, op_info, t0_inds, mode='all', rej_tofs=[]):
    '''
    Combine MRCO ToFs from the outer product accumulator

    Inputs
        data (dict): data dictionary containing all of the matrices
        op_info (dict): outer product accumulator info dictionary
        t0_inds (np.ndarray): numpy array containing the light peak index for each tof
        mode (str | list, optional): if 'all', combine all non-rejected tofs; if 'K'-'Z', only pull out that specific ToF; if list of angles, sum only those angles if not rejected (default is 'all')
        rej_tofs (list, optional): angle values to reject (default is [])

    Returns
        D (np.ndarray): Run average spectrum downbinned
        AtD (np.ndarray): Run average Atb matrix downbinned
    '''

    #just write the one key
    if isinstance(mode, str) and (mode != 'all'):
        return data[mode], data[f'At{mode}']

    #list of keys or all keys
    elif (mode == 'all') or isinstance(mode, list):
        #list of keys
        if isinstance(mode, list):
            tofs = np.array(mode)
        #all keys
        else:
            tofs = np.arange(0, 360, 22.5).astype(int)

        #convert angles to the stupid letters
        tof_keys = list(np.array(list(string.ascii_uppercase))[np.round(np.array(tofs)/22.5).astype(int)+10])

        #reject the tofs
        kys = [j for i, j in zip(tofs, tof_keys) if i not in rej_tofs]
        inds = [j for i, j in zip(tofs, np.arange(16)) if i not in rej_tofs]

        #dimension handling
        Ntot_exp1, Ntot_exp2 = np.expand_dims(op_info['Ntot'], -1), np.expand_dims(op_info['Ntot'], (-2, -1))

        #1D matrices
        sv_stack = np.array([np.roll(data[tky], -t0_inds[i], axis=-1) for i, tky in zip(inds, kys)])
        D = np.mean(sv_stack * Ntot_exp1[None, :], axis=0)/Ntot_exp1

        #2D matrices
        dv_stack = np.array([np.roll(data[f'At{tky}'], -t0_inds[i], axis=-1) for i, tky in zip(inds, kys)])
        AtD = np.mean(dv_stack * Ntot_exp2[None, :], axis=0)/Ntot_exp2 

        #get rid of the old keys
        for ky in tof_keys:
            del data[ky], data[f'At{ky}']

        return D, AtD
    else:
        raise TypeError(f'mode is of an unsupported type: {type(mode)}')
