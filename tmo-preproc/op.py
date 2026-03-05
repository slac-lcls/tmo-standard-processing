"""
FZPxMBES Outer-Product Application
Authors: JW, EI
"""
import numpy as np
import psana as ps
import sys
import h5py
from scipy.signal import find_peaks
from functools import partial
import argparse
import time
import inspect
import psutil
import importlib
import itertools as it
import ast

from configs.config_utils import *
 
import bindefs as bindefs

from random import randrange
from mpi4py import MPI
comm = MPI.COMM_WORLD
rank = comm.Get_rank()
MPIsize = comm.Get_size()

import os
gen_cnfg = importlib.import_module('configs.general_config')

os.environ['PS_SRV_NODES'] = str(gen_cnfg.PS_SRV_NODES) #added for psana smalldata
os.environ['PS_EB_NODES'] = str(gen_cnfg.PS_EB_NODES) # number of event builder nodes


# NON_SRVsize = MPIsize - int(os.environ['PS_SRV_NODES'])
# N_BD_NODES = MPIsize - (1+int(os.environ['PS_EB_NODES'])+int(os.environ['PS_SRV_NODES']))
# print(f"NON_SRVsize={NON_SRVsize}")

# sys.path.append(MOD)
sys.path.append(gen_cnfg.folder_path)
from tmo_utils.atm_utils import accumulate_init_bg
from tmo_utils.tmo_analyzers import ATMAnalyzer, EventProcessor
from tmo_utils.src.outprod import OutProdStreamer
from tmo_utils.tmo_analyzers import FZPAnalyzer
# from tmo_utils.utils import fix_wf_baseline
from tmo_utils.tmo_ana_tools import FEX_WF_peaks2hits, mrco_peaks2hits, FEXpad_peaks2hits
#############################################################
# Internal Supporting Functions for the App
# Unlikely needs customization
def dict2group(h5handle, d):
    for k, v in d.items():
        if isinstance(v, dict):
            g1 = h5handle.create_group(k)
            dict2group(g1, v)
        elif isinstance(v, np.ndarray):
            h5handle[k] = v
        else:
            h5handle.attrs[k] = v
    return

def downbin(matrix_array, Ntot, nbins):
    assert matrix_array.shape[0] % nbins == 0, f'Cannot evenly distribute {matrix_array.shape[0]} matrices into {nbins}'
    Ntot = np.array(np.array_split(Ntot, nbins))
    matrix_temp = np.array(np.array_split(matrix_array, nbins))
    combined_matrix = np.zeros((matrix_array.shape[0]//nbins,*matrix_array.shape[1:]))
    for i in range(nbins):
        temp = np.sum([Ntot[i][j] * matrix_temp[i][j] for j in range(Ntot.shape[1])],0)/np.sum(Ntot[i])
        combined_matrix[i] = temp
    return combined_matrix

def updateH5Bin(outH5fname, outs):
    print(f"rank={rank} updating h5")
    print('Starting preparation of h5 arrays')
    with h5py.File(outH5fname, 'r+') as fout:
        for i, (streamer_key, out) in enumerate(outs.items()):
            print('i : ',i)
            streamer_key_tuple = ast.literal_eval(streamer_key)
            for op_key, val in out.items():
                print('\t key: ', op_key)
                if i == 0:
                    if (op_key[0:3] == 'rej') and (op_key != 'rej_fzproi') and (streamer_key == counting_key):
                        fout.create_dataset(op_key, (1,), dtype=int)
                        fout[op_key][...] = out[op_key]
                    else:
                        shape = tuple(dim_output)
                        if cnfg.folds_num > 1:
                            shape_concat = tuple(dim_output[:-1])
                        else:
                            shape_concat = tuple(dim_output)
                        if hasattr(val, 'shape'):
                            shape = shape + val.shape
                            shape_concat = shape_concat + val.shape
                        dtype = type(val)
                        if hasattr(val, "dtype"):
                            dtype = val.dtype
                        if cnfg.folds_num > 1:
                            print(streamer_key_tuple)
                            fout.create_dataset(f'{op_key}_folds', shape, dtype=dtype)
                            fout[f'{op_key}_folds'][streamer_key_tuple] = val
                            fout.create_dataset(op_key, shape_concat, dtype=dtype)
                        else:
                            fout.create_dataset(op_key, shape, dtype=dtype)
                            fout[op_key][streamer_key_tuple] = val
                elif (op_key[0:3] != 'rej') or (op_key == 'rej_fzproi'):
                    if cnfg.folds_num > 1:
                        fout[f'{op_key}_folds'][streamer_key_tuple] = val
                    else:
                        fout[op_key][streamer_key_tuple] = val
        if cnfg.folds_num > 1:
            print('Preparation complete. Downbinning data and writing to regular matrix in h5')
            for op_key in out.keys():
                print('\t key: ', op_key)
                if (op_key[0:3] == 'rej') and (op_key != 'rej_fzproi'):
                    continue
                if (op_key == 'Ntot') or (op_key == 'rej_fzproi'):
                    fout[op_key][...] = np.sum(fout[f'{op_key}_folds'][...], axis=len(dim_output)-1)
                else:
                    for j in it.product(*[np.arange(j).tolist() for j in dim_output[:-1]]):
                        fout[op_key][j] = downbin(fout[f'{op_key}_folds'][j], fout[f'Ntot_folds'][j], 1)[0]
                if op_key[0:3] == 'rej':
                    del fout[f'{op_key}_folds']


def initlogH5(outH5fname, fzp_ana, MBEScfg, BIN=False):
    print(f"INFO: rank={rank} initializing {outH5fname}",end='...')
    dt = h5py.special_dtype(vlen=str)
    with h5py.File(outH5fname, 'w') as h5fout:
        dict2group(h5fout.create_group("FZPcfg"), fzp_ana.export_state)
        dict2group(h5fout.create_group("MBEScfg"), MBEScfg)
        h5fout.attrs["exp"] = EXPNAME
        h5fout.attrs["rnum"] = RUNNUM[0 if len(RUNNUM) == 1 else slice(None)]
        h5fout.attrs['evrs'] = str(evrs)
        if BIN==True:
            h5fout.attrs["nbins"] = n_bins
            h5fout.create_dataset("BINEDGES", data=str([list(i) for i in BINEDGES]), dtype=dt)
            h5fout.attrs['bin_types'] = str(bintypes)
        dict2group(h5fout.create_group("op_keymap"), opconfig["keymap"])
        sg = h5fout.create_group("scripts")
        if BIN==True:
            for i, calc_binidx in enumerate(calc_binidxs):
                if type(calc_binidx) is partial:
                    calc_binidx_ = calc_binidx.func
                else:
                    calc_binidx_ = calc_binidx
                sg.create_dataset(f'calc_binidx_{i}', 
                                data=inspect.getsource(calc_binidx_), dtype=dt)
        sg.create_dataset('process_fzp', 
                         data=inspect.getsource(process_fzp), dtype=dt)
        sg.create_dataset('process_tofpeaks', 
                         data=inspect.getsource(process_tofwaveform), dtype=dt)
    print(f"Done!")
    return
    
def gen_fname(args, cnfg):
    out = f"run{args.run[0 if len(args.run) == 1 else slice(None)]}"
    if len(cnfg.suffix) > 0:
        out = out + f"_{cnfg.suffix}"
    if args.preview:
        out = out + f"_preview"
    return out

# def gen_cnfg_name(endstation,op_configuration_name):
#     out = f'configs.op_{endstation}_config'
#     if len(op_configuration_name) > 0:
#         out = out + f'_{op_configuration_name}'
#     return out

class NewStepFilter:
    def __init__(self, max_events_per_step=-1):
        self._step_val = 0
        self.nev = 0
        self.max_events = max_events_per_step
    def __call__(self, run):
        stpr = run.Detector("step_value")
        for evt in run.events():
            stepv = stpr(evt)
            if stepv is None:
                print("Bad step_value: %d" % nev)
                continue
            if self._step_val == stepv:
                self.nev += 1
                if self.max_events>0 and self.nev>=self.max_events:
                    print("Exceeded max event: %d" % nev)
                    continue
            else:
                self.nev = 0
                self._step_val = stepv
            yield evt



def check_fzproi(mean_fzp, margin=5, thres=0.1):
    peak = mean_fzp.max()
    baseline = np.concatenate([mean_fzp[:margin], mean_fzp[-margin:]])
    has_peak = peak * thres > np.std(baseline)
    if not has_peak:
        return False
    left_foot, right_foot = np.mean(mean_fzp[:margin]), np.mean(mean_fzp[-margin:])
    return (left_foot < peak * thres) and (right_foot < peak * thres)

def get_scantab_fpath():
    scantabFpaths = []
    for runs in ARGS.run:
        scantabFpaths.append(f"{DROOT_DIR}/results/scantab/run{runs}_scantab.h5")
        if not os.path.exists(f"{DROOT_DIR}/results/scantab/run{runs}_scantab.h5"):
            return "missing_scantab"
    return scantabFpaths

def get_bindet(run, opconfig):
    bindet = {}
    for ky in opconfig["bindet"]:
        print(ky)
        if 'wav8' in ky:
            if gen_cnfg.endstation == 'dream':
                bindet[ky] = run.Detector('laser_wav8_ip2')
            else:
                bindet[ky] = run.Detector('laser_wav8_ip1')
        elif 'tptc' in ky:
            bindet[ky] = None
        elif 'xgmd_e' in ky:
            bindet[ky] = run.Detector('xgmd')
        elif 'gmd_e' in ky:
            bindet[ky] = run.Detector('gmd')
        else:
            bindet[ky] = run.Detector(ky)
    return bindet

def check_binedges(binedges, bins, ARGS, cnfg):
    if (type(binedges) == type('missing_scantab')) and (binedges == "missing_scantab"):
        raise RuntimeError(f"No scantab for run{ARGS.run}. Set up hard-coded BINEDGES in section Customization 2 manually. Or make the scantab.h5.")
    if binedges is not None:
        return binedges
    if bins[0] is not None and bins[1] is not None:
        return np.linspace(bins[0], bins[1], int(bins[2])+1)
    raise RuntimeError("BINEDGES must be specified. Either with input arguments -b0, -b1, or hard-code defined in section Customization 2.")

def keymap_parser(Cnfg):
    keymaps = Cnfg.opconfig['keymap']
    dets = ['timing','scan']
    # hsds = []
    hsd_keymaps = {}
    channels = {}
    keymaps_new = {}
    fzp_fft_bool = False
    fzp_autocorr_bool = False
    perform_tptc_conversion = False
    wav8_chan = None
    for key in keymaps.keys():
        if type(keymaps[key]) == type(''):
            split_keymap = keymaps[key].split('_')
            if key in str(Cnfg.opconfig['regnames']):
                if ('hsd' in split_keymap) and (split_keymap[-1] == 'ion'):
                    dets.append('itof_hsd')
                elif 'wav8' in split_keymap:
                    wav8_chan = int(split_keymap[-1])
                    if ('laser_wav8_ip1' not in dets) or ('laser_wav8_ip2' not in dets):
                        if gen_cnfg.endstation == 'dream':
                            dets.append('laser_wav8_ip2')
                        else:
                            dets.append('laser_wav8_ip1')
                elif keymaps[key] in ['tptc_1', 'tptc_2', 'gmd_e', 'xgmd_e', 'xgmd_e1', 'xgmd_e2']:
                    perform_tptc_conversion = True
                    if 'tptc' in keymaps[key]:
                        if 'gmd' not in dets:
                            dets.append('gmd')
                        if 'xgmd' not in dets:
                            dets.append('xgmd')
                    else:
                        if split_keymap[0] not in dets:
                            dets.append(split_keymap[0]) 
                elif keymaps[key] in ['xgmd', 'gmd']:
                    if split_keymap[0] not in dets:
                        dets.append(split_keymap[0])
                elif ('fzp' in split_keymap):
                    if fzp_det_name not in dets:
                        dets.append(fzp_det_name)
                    if 'fft' in split_keymap:
                        fzp_fft_bool = True
                    if 'autocorr' in split_keymap:
                        fzp_autocorr_bool = True
                elif ('hsd' in split_keymap):
                    # hsd_keymaps.append(keymaps[key])
                    # hsds.append(split_keymap[1:])
                    # hsds[-1][-1] = int(hsds[-1][-1])
                    if (f'{gen_cnfg.endstation}' == 'dream'):
                        #Append to list of channels in channels dict
                        if f'{gen_cnfg.endstation}_hsd_{split_keymap[-2]}' in channels.keys():
                            channels[f'{gen_cnfg.endstation}_hsd_{split_keymap[-2]}'].append(int(split_keymap[-1]))
                        else:
                            channels[f'{gen_cnfg.endstation}_hsd_{split_keymap[-2]}'] = [int(split_keymap[-1])]
                        #Append to list of hsd in detector in hsd_keymaps dict
                        if f'{gen_cnfg.endstation}_hsd_{split_keymap[-2]}' in hsd_keymaps.keys():
                            hsd_keymaps[f'{gen_cnfg.endstation}_hsd_{split_keymap[-2]}'].append(keymaps[key])
                        else:
                            hsd_keymaps[f'{gen_cnfg.endstation}_hsd_{split_keymap[-2]}'] = [keymaps[key]]
                        #Add detector if not in already
                        if (f'{gen_cnfg.endstation}_hsd_{split_keymap[-2]}' not in dets):
                            dets.append(f'{gen_cnfg.endstation}_hsd_{split_keymap[-2]}')
                    elif (f'{gen_cnfg.endstation}' != 'dream'):
                        #Append to list of channels in channels dict
                        if f'{gen_cnfg.endstation}_hsd' in channels.keys():
                            channels[f'{gen_cnfg.endstation}_hsd'].append(int(split_keymap[-1]))
                        else:
                            channels[f'{gen_cnfg.endstation}_hsd'] = [int(split_keymap[-1])]
                        #Append to list of hsd in detector in hsd_keymaps dict
                        if f'{gen_cnfg.endstation}_hsd' in hsd_keymaps.keys():
                            hsd_keymaps[f'{gen_cnfg.endstation}_hsd'].append(keymaps[key])
                        else:
                            hsd_keymaps[f'{gen_cnfg.endstation}_hsd'] = [keymaps[key]]
                        #Add detector if not in already
                        if (f'{gen_cnfg.endstation}_hsd' not in dets):
                            dets.append(f'{gen_cnfg.endstation}_hsd')
                    # if (f'{gen_cnfg.endstation}_hsd' not in dets):
                    #     if gen_cnfg.endstation == 'dream':
                    #         dets.append(f'{gen_cnfg.endstation}_hsd_{split_keymap[-2]}')
                    #     else:
                    #         dets.append(f'{gen_cnfg.endstation}_hsd')
            else:
                continue
        elif (type(keymaps[key]) == type([])):
            for key_iter in keymaps[key]:
                split_keymap = key_iter.split('_')
                if not((key_iter in ['gmd', 'xgmd', 'xgmd_e', 'gmd_e', 'xgmd_e1', 'xgmd_e2', 'tptc_1', 'tptc_2']) or ('wav8' in key_iter)):
                    raise ValueError('Invalid keymap inside of list, must be gmd, xgmd, or a wav8 channel')
                if 'wav8' in split_keymap:
                    wav8_chan = int(split_keymap[-1])
                    if ('laser_wav8_ip1' not in dets) or ('laser_wav8_ip2' not in dets):
                        if gen_cnfg.endstation == 'dream':
                            dets.append('laser_wav8_ip2')
                        else:
                            dets.append('laser_wav8_ip1')
                elif keymaps[key] in ['tptc_1', 'tptc_2', 'gmd_e', 'xgmd_e', 'xgmd_e1', 'xgmd_e2']:
                    perform_tptc_conversion = True
                    if 'tptc' in keymaps[key]:
                        if 'gmd' not in dets:
                            dets.append('gmd')
                        if 'xgmd' not in dets:
                            dets.append('xgmd')
                    else:
                        if split_keymap[0] not in dets:
                            dets.append(split_keymap[0]) 
                elif keymaps[key] in ['xgmd', 'gmd']:
                    if split_keymap[0] not in dets:
                        dets.append(split_keymap[0])
        else:
            raise TypeError('Invalid type for keymap')
            
        keymaps_new[key] = keymaps[key] 
    opconfig = Cnfg.opconfig.copy()
    opconfig['keymap'] = keymaps_new
    return dets, hsd_keymaps, channels, opconfig, fzp_fft_bool, fzp_autocorr_bool, wav8_chan, perform_tptc_conversion


tic = time.time()
parser = argparse.ArgumentParser(description=f'FZPx{gen_cnfg.endstation.upper()} OuterProduct Application')
parser.add_argument('-r', '--run', nargs='+', action='extend', type=int, required=True, help='Run number')
parser.add_argument("--preview", help='To preview the scan tab and FZP ROI', action='store_true')
parser.add_argument('-c', '--config', type=str, help=f'Suffix for the config file to be read e.g., ops_{gen_cnfg.endstation}FZP_config_suffix.py', default='')
parser.add_argument('-e', '--experiment', type=str, help=f'Experiment for local variables (usually with the ARP, will bypass any experiment name in the config files = {gen_cnfg.EXPNAME}', default='')
parser.add_argument('-b', '--bypass', type=bool, help='Still prints out memory calculations, but always proceeds to op accum', default=False)
# parser.add_argument('-bintype', '--bintype', help="Binning criteria, current options are 'gmd' and 'xgmd'.", default=None, choices=["gmd", "xgmd"])
print(f'Arguments parsed: {time.time()-tic} seconds')
ARGS = parser.parse_args()

cnfg_path = gen_cnfg_name(gen_cnfg.endstation, ARGS.config)
cnfg = importlib.import_module(cnfg_path)

if isinstance(cnfg.bins, tuple) or isinstance(cnfg.bins, np.ndarray):
    if isinstance(cnfg.bin_type, list):
        bins = [cnfg.bins for i in range(len(cnfg.bin_type))]
    else:
        bins = [cnfg.bins]
elif isinstance(cnfg.bins, list):
    bins = cnfg.bins
    if isinstance(cnfg.bin_type, str) or (cnfg.bin_type == None):
        raise TypeError('Your bins cannot be a list while your bintype is a string')
else:
    raise TypeError('Your bins need to either be a list of tuple (one type), a list (of multiple types), or an np.ndarray (manually defined edges)')

if isinstance(cnfg.evrs, int):
    if isinstance(cnfg.bin_type, list):
        evrs = [cnfg.evrs for i in range(len(cnfg.bin_type))]
    else:
        evrs = [cnfg.evrs]
elif isinstance(cnfg.evrs, list):
    evrs = cnfg.evrs
    if isinstance(cnfg.bin_type, str) or (cnfg.bin_type == None):
        raise TypeError('Your evrs cannot be a list while your bintype is a string')
else:
    raise TypeError('Your bins need to either be a list of tuple (one type), a list (of multiple types), or an np.ndarray (manually defined edges)')

if np.sum([1 if i > 0 else 0 for i in evrs]) > 1:
    raise ValueError("Only one of your binning tiers should be defined for goose. It doesn't make sense to bin on goose in multiple tiers.")

# n_bins = cnfg.bins[2]
# BIN = n_bins is not None

HSD_DT = 1.68269231e-10

# End of Internal Supporting Functions
##########################################################
# Customization 0: Experiment path

if len(ARGS.experiment)>0:
    EXPNAME = ARGS.experiment
    print(f'Getting {EXPNAME} from the command line argument, bypassing the config file')
else:
    EXPNAME = gen_cnfg.EXPNAME
    print(f'Getting {EXPNAME} from the command line argument, bypassing the config file')

DROOT_DIR = f"/sdf/data/lcls/ds/tmo/{EXPNAME}"
SMD_PATH = f"{DROOT_DIR}/scratch/op/"


if int(EXPNAME[-2:]) >= 25:
    fzp_det_name = 'fzp_piranha'
    if gen_cnfg.ATM_motor == 'lxt_ttc':
        if gen_cnfg.endstation == 'dream':
            ATM_motor = 'lxt_ttc_ip2'
        else:
            ATM_motor = 'lxt_ttc_ip1'
    else:
        ATM_motor = gen_cnfg.ATM_motor
else:
    fzp_det_name = 'tmo_fzppiranha'
    ATM_motor = gen_cnfg.ATM_motor 

DETS, hsd_keymaps, channels, opconfig, fzp_fft_bool, fzp_autocorr_bool, wav8_chan, perform_tptc_conversion = keymap_parser(cnfg)

# print(f'DETS: {DETS}')
# print(f'hsd_keymaps: {hsd_keymaps}')
# print(f'channels: {channels}')
# print(f'opconfig: {opconfig}')

# exit()

# Customization 2: Binning rule
"""
The binning functions, calc_binidx, needs to be customized in an external python script at BINDEF_fpath. It provides compatibility between different types of binning. As of Aug 2024, TMO has already identified two cases of binning: (1) by GMD and (2) by a combination of goose event code and lxt. Such external python 
"""
# GMD binning
# from bindefs import calc_gmd_binidx as calc_binidx 

# LXT binning
# from bindefs import prep_gslxt_binedges 
# from bindefs import calc_gslxt_binidx as calc_binidx
# opconfig["bindet"] = ["timing", "lxt_ttc", 'scan']
# Assigning BINEDGES here will override the inputs -b0 & -b1
# BINEDGES = prep_gslxt_binedges(get_scantab_fpath()) # a list ['goose', be0, be1,..., beN]
# # In case you come across an archaic run before the scantab appears:
# BINEDGES = ["goose"]+list(np.linspace(cnfg.bins[0], cnfg.bins[1], n_bins+1))

# Bin type configuration

tic = time.time()

if isinstance(cnfg.bin_type, str) or isinstance(cnfg.bin_type, type(None)):
    bintypes = [cnfg.bin_type]
elif isinstance(cnfg.bin_type, list):
    bintypes = cnfg.bin_type
else:
    raise TypeError('Bin type must be either a list, a string, or None')

if 'scanvar' in bintypes:
    for run_path in get_scantab_fpath():
        with h5py.File(run_path) as fh:
            names = fh['names'][...]
            scan_vars = []
            for name in names:
                if name.decode('utf-8') != 'step_value':
                    scan_vars.append(name.decode('utf-8'))
    scan_vars = np.unique(scan_vars).tolist()
    scan_ind = bintypes.index('scanvar')
    bintypes[scan_ind:scan_ind] = scan_vars
    bintypes.remove('scanvar')
    bins_temp = tuple(np.copy(bins[scan_ind]))
    del bins[scan_ind]
    bins[scan_ind:scan_ind] = [bins_temp for i in range(len(scan_vars))]
    evrs_temp = evrs[scan_ind]
    del evrs[scan_ind]
    evrs[scan_ind:scan_ind] = [evrs_temp for i in range(len(scan_vars))]

if bintypes == []:
    bintypes = [None]
    bins = [(None,None,None)]
    evrs = [0]

BINEDGES = []
calc_binidxs = []
atm_inds = []

perform_ATM_q = False

for i, (bintype, bin_iter, evr_iter) in enumerate(zip(bintypes, bins, evrs)):

    #Scantab variable binning
    if bintype in ['gmd', 'xgmd', 'tptc_1', 'tptc_2']:
        if rank == 0: print(f'Looking at binning on parameter {bintype}')

        if 'tptc' in bintype:
            perform_tptc_conversion = True
            detname = f'two_pulse_two_color_p{bintype.split("_")[-1]}'
        else:
            detname = f'{bintype}_mj'

        opconfig = bindefs.check_bindet(opconfig=opconfig, vars=['timing', 'scan'], bintype=bintype)

        if isinstance(bin_iter, np.ndarray):
            if rank == 0: print('\t ... setting up bin edges with pre-defined bin edges')
            BIN = True
            binedges_temp = list(bin_iter)

        elif all(arg is None for arg in [bin_iter[0], bin_iter[1]]):
            if bin_iter[2] is None:
                if rank == 0: print('\t ... setting up automated quantile bin edges with a default number (10)')
                BIN = True
                binedges_temp = bindefs.prep_quantile_binedges(get_scantab_fpath(), det=detname)
            else:
                if rank == 0: print(f'\t ... setting up automated quantile bin edges with {bin_iter[2]} bins')
                BIN = True
                binedges_temp = bindefs.prep_quantile_binedges(get_scantab_fpath(), det=detname, num_bins=bin_iter[2])
        
        elif all(arg is not None for arg in [bin_iter[0], bin_iter[1]]):
            if rank == 0: print('... setting up manual bin edges')
            BIN = True
            binedges_temp = bindefs.prep_manual_binedges(bin_info=bin_iter)
            
        else:
            raise RuntimeError(f'Something went wrong in setting up the binning')
        
        if evr_iter == 1:
            if rank == 0: print(f'\t ... and separating on single EVR codes')
            binedges_temp = bindefs.add_goose_single(binedges=binedges_temp)
            BINEDGES.append(binedges_temp)
            calc_binidxs.append(partial(bindefs.calc_goose_single_binidx, det=bintype, goose_code = gen_cnfg.goose_seq[0][1]))
        elif evr_iter > 1:
            if rank == 0: print(f'\t ... and including a goose reference at each delay step')
            binedges_temp = bindefs.add_goose_multiple(binedges=binedges_temp)
            BINEDGES.append(binedges_temp)
            calc_binidxs.append(partial(bindefs.calc_goose_multiple_binidx, det=bintype, goose_code = gen_cnfg.goose_seq[0][1]))
        else:
            BINEDGES.append(binedges_temp)
            calc_binidxs.append(partial(bindefs.calc_binidx, det=bintype))
            
    #No bintype selection
    elif (bintype == 'None') or (bintype == None):
        if rank == 0: print('No bintype selected, so NOT looking into the scantab for parameters')

        if evr_iter == 0:
            if rank == 0: print(f'\t ... and NOT separating on EVR codes')
            BIN = False
            if 'bindet' not in opconfig.keys():
                opconfig['bindet'] = []
            calc_binidxs.append(None)
        elif evr_iter == 1:
            if rank == 0: print('\t ... and binning on EVR codes')
            BIN = True
            opconfig = bindefs.check_bindet(opconfig=opconfig, vars=['timing'])
            BINEDGES.append(bindefs.prep_goose_only_binedges())
            calc_binidxs.append(partial(bindefs.calc_goose_only_binidx, goose_code = gen_cnfg.goose_seq[0][1]))
        else:
            raise RuntimeError('Bad event code selection ...')
        
    #Motor binning
    else:
        if rank == 0: print(f'Looking at binning on parameter {bintype}')

        if bintype == 'atm':
            perform_ATM_q = True
            atm_inds.append(i)
            bindefs.check_bindet(opconfig=opconfig, vars=['timing','scan'], bintype=ATM_motor)

        else:
            opconfig = bindefs.check_bindet(opconfig=opconfig, vars=['timing','scan'], bintype=bintype)

        if isinstance(bin_iter, np.ndarray):
            if rank == 0: print('\t ... setting up bin edges with pre-defined bin edges')
            BIN = True
            binedges_temp = list(bin_iter)

        elif all(arg is None for arg in [bin_iter[0], bin_iter[1]]):
            if bin_iter[2] is None:
                if rank == 0: print('\t ... setting up bin edges from scantab')
                BIN = True
                binedges_temp = bindefs.prep_motor_binedges(get_scantab_fpath(), bintype)
            else:
                raise NotImplementedError('Quantile bins are not implemented for scanmotor')
            
        elif all(arg is not None for arg in [bin_iter[0], bin_iter[1]]):
            if rank == 0: print('... setting up manual bin edges')
            BIN = True
            binedges_temp = bindefs.prep_manual_binedges(bin_info=bin_iter)
        
        else:
            raise RuntimeError('Something went wrong in setting up the binning')
        
        if evr_iter == 1:
            if rank == 0: print(f'\t ... and separating on single EVR codes')
            binedges_temp = bindefs.add_goose_single(binedges=binedges_temp)
            BINEDGES.append(binedges_temp)
            if bintype == 'atm':
                calc_binidxs.append(partial(bindefs.calc_goose_single_binidx, det=ATM_motor, goose_code = gen_cnfg.goose_seq[0][1]))
            else:
                calc_binidxs.append(partial(bindefs.calc_goose_single_binidx, det=bintype, goose_code = gen_cnfg.goose_seq[0][1]))
        elif evr_iter > 1:
            if rank == 0: print(f'\t ... and including a goose reference at each delay step')
            binedges_temp = bindefs.add_goose_multiple(binedges=binedges_temp)
            BINEDGES.append(binedges_temp)
            if bintype == 'atm':
                calc_binidxs.append(partial(bindefs.calc_goose_multiple_binidx, det=ATM_motor, goose_code = gen_cnfg.goose_seq[0][1]))
            else:
                calc_binidxs.append(partial(bindefs.calc_goose_multiple_binidx, det=bintype, goose_code = gen_cnfg.goose_seq[0][1]))
        else:
            BINEDGES.append(binedges_temp)
            if bintype == 'atm':
                calc_binidxs.append(partial(bindefs.calc_binidx, det=ATM_motor))
            else:
                calc_binidxs.append(partial(bindefs.calc_binidx, det=bintype))

print(f'Bin customization defined : {time.time()-tic}')

tic = time.time()
# Customization 3: Spectra processing prior to the outer product
FZP_roi =gen_cnfg.FZP_roi # Adjust according to avg spec preview
fzp_ana = FZPAnalyzer(margin=200, 
                      pattern_period=8, midpoint=1024,
                      roi=FZP_roi, hwhm=200)

# MBES_bgfrom = 500*64
MINNER_hf_cfg = dict(wf_height=20,fex_height=20, wf_prominence=10,fex_prominence=10)
MOUTER_hf_cfg = dict(wf_height=30,fex_height=30, wf_prominence=15,fex_prominence=15)
MION_hf_cfg = dict(height=30,prominence=15)
MBES_roi = cnfg.ETOF_roi
ITOF_roi = cnfg.ITOF_roi
MBEScfg = dict(hit_outer=MOUTER_hf_cfg, 
               hit_inner=MINNER_hf_cfg,
               roi=MBES_roi,
               DT=HSD_DT, 
               #bgfrom=MBES_bgfrom, 
               )
ITOFcfg = dict(hit_itof=MION_hf_cfg, 
               roi=ITOF_roi,
               DT=HSD_DT, 
               #bgfrom=MBES_bgfrom, 
               )


opconfig["dims"] = {"fzp": np.ptp(FZP_roi),
                    "gmd":  1,
                    "xgmd": 1,
                    'gmd_e': 1,
                    'xgmd_e1': 1,
                    'xgmd_e2': 1,
                    'xgmd_e': 1,
                    'tptc_1': 1,
                    'tptc_2': 1}

hsd_list = []
for _, i in hsd_keymaps.items():
    hsd_list.extend(i)

for i in opconfig['keymap'].values():
    if type(i) == type([]):
        opconfig['dims'][str(i)] = len(i)
    else:
        continue 

for hsd in hsd_list:
    opconfig['dims'][hsd] = len(np.arange(*MBES_roi))

if 'itof_hsd' in DETS:
    opconfig['dims'][f'hsd_ion'] = np.ptp(ITOF_roi)

if ('laser_wav8_ip1' in DETS) or ('laser_wav8_ip2' in DETS):
    opconfig['dims'][f'wav8_{wav8_chan}'] = 1

if fzp_fft_bool:
    if len(np.arange(*MBES_roi))%2 == 0:
        if 'fzp_fft' in opconfig['keymap'].values():
            opconfig['dims']['fzp_fft'] = np.fft.rfft(np.arange(*FZP_roi)).shape[0]
        if 'fzp_fft_sq' in opconfig['keymap'].values():
            opconfig['dims']['fzp_fft_sq'] = np.fft.rfft(np.arange(*FZP_roi)).shape[0]
    else:
        if 'fzp_fft' in opconfig['keymap'].values():
            opconfig['dims']['fzp_fft'] = np.fft.rfft(np.arange(*FZP_roi)).shape[0]
        if 'fzp_fft_sq' in opconfig['keymap'].values():
            opconfig['dims']['fzp_fft_sq'] = np.fft.rfft(np.arange(*FZP_roi)).shape[0]

if fzp_autocorr_bool:
    if 'fzp_autocorr' in opconfig['keymap'].values():
        opconfig['dims']['fzp_autocorr'] = int(len(np.arange(*FZP_roi)))

print(f"\n\ndims: {opconfig['dims']}\n\n")

# exit()

print(f'Spectra customization defined : {time.time()-tic}')

def process_fzp(spec, margin=300):
    bg = (spec[...,:margin].mean(axis=-1,keepdims=True) + spec[...,-margin:].mean(axis=-1, keepdims=True))/2
    return spec - bg

def reject_fzp(spec, fzp_slice):
    '''
    if True then reject FZP
    '''
    if isinstance(cnfg.FZP_reject_roi, tuple):
        threshold = 0.04
        reject_roi = slice(*tuple(x - fzp_slice.start for x in cnfg.FZP_reject_roi))
        upper = np.sum(spec[reject_roi.stop-20:])/np.sum(spec[reject_roi]) < threshold
        lower = np.sum(spec[:reject_roi.start+21])/np.sum(spec[reject_roi]) < threshold
        return not(upper and lower)
    else:
        return False

def process_tofwaveform(wf, hitfind_config, tbins):
    wf_basefixed = fix_wf_baseline(wf, bgfrom=MBES_bgfrom)
    tpk, _ = find_peaks(wf_basefixed, **hitfind_config)
    hf_histogram, _ = np.histogram(tpk, tbins)
    return hf_histogram

def process_tofpeaks(hsdpks, channel, hitfind_config, tbins):
    # tpks = mrco_peaks2hits(hsdpks, channel, **hitfind_config) # peak positions in integers
    tpks = FEX_WF_peaks2hits(**hsdpks,tof_idx = channel,**hitfind_config,
                wf_baseline=2048.0, fex_baseline=2048<<1,fex_scale = 16,flip_polarity = True)
    hist_ss, _ = np.histogram(tpks, tbins) # single-shot histogram
    return hist_ss

def process_itofpeaks(hsdpks, channel, hitfind_config, tbins):
    tpks = mrco_peaks2hits(hsdpks, channel, **hitfind_config) # peak positions in integers
    hist_ss, _ = np.histogram(tpks, tbins) # single-shot histogram
    return hist_ss
    
# End of Customizations
##############################################################
OUT_DIR = f"{DROOT_DIR}/scratch/op"

RUNNUM = ARGS.run
outH5Fname = f"{OUT_DIR}/{gen_fname(ARGS, cnfg)}.h5"

tmo_dest = 4

if BIN:
    n_bins = []
    for i, (binedge_iter, bin_iter, evr_iter) in enumerate(zip(BINEDGES,bins,evrs)):
        BINEDGES[i] = check_binedges(binedge_iter, bin_iter, ARGS, cnfg)
        if evr_iter>1:
            n_bins.append(len(BINEDGES[i])-1)
        else:
            n_bins.append(len(BINEDGES[i]) - 1)
        # n_bins = len(BINEDGES) - 1
        if comm.Get_rank()==0: 
            print(f"INFO: BINEDGES = {BINEDGES[i]}. #bins={n_bins[i]}", flush=True)
else:
    n_bins = [None]

# Optional filter on the Event-Building cores
# PSDSkwargs = {"smd_callback":NewStepFilter(100)}

PSDSkwargs = gen_cnfg.PSDSkwargs

FZP_SLC = slice(*FZP_roi)
# DETS = ["fzp_piranha", f'{gen_cnfg.endstation}_hsd', "timing", 'scan','gmd','xgmd']
print(f'DETS: {DETS}')
for nm in opconfig.get("bindet",[]):
    if (nm not in DETS) and (nm != None):
        DETS.append(nm)
# DROP_MBES = f'{gen_cnfg.endstation}_hsd' not in DETS
DROP_MBES = len([i for i in DETS if 'hsd' in i]) == 0
if ARGS.preview:
    opconfig["regnames"] = ["A",]
    opconfig["keymap"] = {'A':'fzp'}
    mbesidc = DETS.index(f"{gen_cnfg.endstation}_hsd")
    if 'itof_hsd' in DETS:
        itofidc = DETS.index("itof_hsd")
        del DETS[itofidc]
    del DETS[mbesidc]
    sfilt = NewStepFilter(100) # 100 events per step per BD core
    PSDSkwargs["smd_callback"] = sfilt
    DROP_MBES = True

if perform_ATM_q and (int(EXPNAME[-2:]) >= 25):
    if gen_cnfg.endstation == 'dream':
        atm_det_name = 'atm_piranha_ip2'
    else:
        atm_det_name = 'atm_piranha_ip1'
elif perform_ATM_q:
    if gen_cnfg.endstation == 'dream':
        print("Let John know if you're actually trying to bin on DREAM ATM before run 25")
        print('Terminating...')
        exit()
    else:
        atm_det_name = 'tmo_atmpiranha' 

if perform_ATM_q:
    DETS.append(atm_det_name)

if perform_ATM_q:
    print('initializing ATM background: rank',rank)
    atm_analyzer = ATMAnalyzer(
    **gen_cnfg.ATMcnfg
    )    
    accumulate_init_bg(atm_analyzer, 100, EXPNAME, ARGS.run[0], 
                       comm, ps, tmo_dest, verbose=False, atm_piranha_name=atm_det_name)
    atm_analyzer.roi = atm_analyzer.identify_roi()
    print('background initialized: rank',rank)
else:
    atm_analyzer = None
    print('Not doing atm analysis: rank',rank)

print(f'DROP_MBES {DROP_MBES}')

    
#### Preparation: Manual configurations should be done by this line
##############################
#### Iteration over the dataset
if comm.Get_rank()==0:
    initlogH5(outH5Fname, fzp_ana, MBEScfg, BIN=BIN)
    with h5py.File(outH5Fname, 'r+') as fout:
        print(f'Writing general config file:\n----------')
        with open(gen_cnfg.__file__, 'r') as f:
            gen_cnfg_txt = f.read()
            print(gen_cnfg_txt)
            fout.create_dataset('gen_cnfg', data=np.array(gen_cnfg_txt.encode('utf-8'), dtype='S'))
        print(f'----------\nFinish writing general config file\n')
        print(f'Reading from ops_mbes config file: {cnfg_path}\n')
        print(f'Writing contents of config file:\n----------')
        with open(cnfg.__file__, 'r') as f:
            cnfg_txt = f.read()
            print(cnfg_txt)
            fout.create_dataset('cnfg', data=np.array(cnfg_txt.encode('utf-8'), dtype='S'))
        print(f'----------\nFinish writing config file\n')

if gen_cnfg.live_mode:
    ds = ps.DataSource(exp=EXPNAME, run=RUNNUM,
                    detectors=DETS,
                    dir = f'/sdf/data/lcls/drpsrcf/ffb/tmo/{EXPNAME}/xtc',
                    live = True,
                    **PSDSkwargs # To pass in any early-stop EB filter
                    )
else:
    ds = ps.DataSource(exp=EXPNAME, run=RUNNUM,
                    detectors=DETS,
                    live = False,
                    **PSDSkwargs # To pass in any early-stop EB filter
                    )

smd = ds.smalldata()

tic = time.time()

#instantiate op streamers
opstreams = {}
dim_output = [j for j in n_bins if j != None]
if cnfg.folds_num >1:
    dim_output.append(cnfg.folds_num)
if len(dim_output) == 0:
    dim_output = [1]
itprod = it.product(*[np.arange(j).tolist() for j in dim_output])
for j, k in enumerate(itprod):
    opstreams_key = str(k)
    if j == 0:
        counting_key = str(np.copy(opstreams_key))
    opstreams[opstreams_key] = OutProdStreamer(opconfig, smd)
    memory_info = psutil.virtual_memory()
    print(f'Rank {rank} : Bin {j+1}/{np.prod(dim_output)} instatiated: {np.round(time.time()-tic)} \n \t Total memory: {memory_info.total / (1024 ** 3):.2f} GB \n \t  Available memory: {memory_info.available / (1024 ** 3):.2f} GB \n \t  Used memory: {memory_info.used / (1024 ** 3):.2f} GB \n \t Memory percentage used: {memory_info.percent}%')

if rank==0:
    print("INFO: Instantiated OutProdStreamer(s)")

Tbins = np.arange(MBES_roi[0], MBES_roi[1]+1,MBES_roi[2]) - 0.5*MBES_roi[2]
itof_Tbins = np.arange(ITOF_roi[0], ITOF_roi[1]+1) - 0.5 
# Tbins is an array of bin edges, where -0.5 has avoided on-edge ambiguity

print(f'Rank {rank} going into run')

if (gen_cnfg.endstation == 'mbes') or (gen_cnfg.endstation == 'dream'):
    f_pol = True
elif gen_cnfg.endstation == 'mrco':
    f_pol = False
else: f_pol = True

for run in ds.runs():

    try:
        hsd_hf_analyzers_dict = {}
        DETS_hsds = [i for i in DETS if 'hsd' in i]
        if gen_cnfg.read_raw:
            print('Doing hit-finding on the Raw')
            baseline = 2048.0
            for i in DETS_hsds:
                hsd_hf_analyzers_dict[i] = partial(FEXpad_peaks2hits,find_peaks_kwargs = gen_cnfg.hf_cnfg,baseline=baseline,flip_polarity = f_pol,return_ToF = False,fex_scale=1)
                # hsd_hf_analyzers = partial(FEXpad_peaks2hits,find_peaks_kwargs = gen_cnfg.hf_cnfg,baseline=baseline,flip_polarity = f_pol,return_ToF = False,fex_scale=1)
        else:
            print('Doing hit-finding on the padded FEX')
            for i in DETS_hsds:
                print(f'Detector: {i}')
                baseline = float(run.Detector(i).raw._seg_configs()[0].config.user.fex.corr.baseline)
                hsd_hf_analyzers_dict[i] = partial(FEXpad_peaks2hits,find_peaks_kwargs = gen_cnfg.hf_cnfg,baseline=baseline,flip_polarity = f_pol,return_ToF = False,fex_scale=16)

        if fzp_det_name in DETS:
            fzp_cc_q_bool = True
        else:
            fzp_cc_q_bool = False

        evt_processors = {}
        for i in DETS_hsds:
            evt_processors[i] = EventProcessor(
                    atm_analyzer,
                    hsd_hf_analyzers_dict[i],
                    hsd_chans = channels[i],
                    hf_cnfg=gen_cnfg.hf_cnfg,
                    tmo_dest=tmo_dest,
                    perform_ATM_q = perform_ATM_q,
                    perform_hf_q = True,
                    duck_seq = [("evr",280),("evr",282),("dest",4)],
                    goose_seq = [("evr",281),("evr",282),("dest",4)],
                    fft_roi=fzp_ana.roi,
                    perform_fzp_cc_q=fzp_cc_q_bool,
                    perform_fzp_fft=fzp_fft_bool,
                    perform_fzp_autocorr=fzp_autocorr_bool,
                    perform_tptc_conversion=perform_tptc_conversion,
                    tptc_cnfg=gen_cnfg.tptc_cnfg
                )
        
        if len(DETS_hsds) == 0:
            evt_processor = EventProcessor(
                    atm_analyzer,
                    None,
                    hsd_chans = None,
                    hf_cnfg=gen_cnfg.hf_cnfg,
                    tmo_dest=tmo_dest,
                    perform_ATM_q = perform_ATM_q,
                    perform_hf_q = False,
                    duck_seq = [("evr",280),("evr",282),("dest",4)],
                    goose_seq = [("evr",281),("evr",282),("dest",4)],
                    fft_roi=fzp_ana.roi,
                    perform_fzp_cc_q=fzp_cc_q_bool,
                    perform_fzp_fft=fzp_fft_bool,
                    perform_fzp_autocorr=fzp_autocorr_bool,
                    perform_tptc_conversion=perform_tptc_conversion,
                    tptc_cnfg=gen_cnfg.tptc_cnfg
                )
        
    except Exception as e:

        print(e)
        print('evt_processor not seen on rank',rank)

        
    for val in run.detinfo.keys():
        print(val)

    print(f'... rank {rank} in run')
    if fzp_det_name in DETS:
        fzpr = run.Detector(fzp_det_name)
    if 'gmd' in DETS:
        gmdr = run.Detector("gmd")
    if 'xgmd' in DETS:
        xgmdr = run.Detector("xgmd")
    if perform_ATM_q:
        atmr = run.Detector(atm_det_name)

    if ('laser_wav8_ip1' in DETS) or ('laser_wav8_ip2' in DETS):
        if gen_cnfg.endstation == 'dream':
            wav8r = run.Detector('laser_wav8_ip2')
        else:
            wav8r = run.Detector('laser_wav8_ip1')

    if not DROP_MBES:
        hsdrs = {}
        for i in DETS_hsds:
            hsdrs[i] = run.Detector(i)
        if 'itof_hsd' in DETS:
            itof_hsdr = run.Detector("itof_hsd")

    evr = run.Detector("timing")
    bindet = get_bindet(run, opconfig)
    t0 = time.time()
    for nev, evt in enumerate(run.events()):
        data = {}
        # t0 = time.time()

        if (nev+1) % 1_000 == 0:
            print(f"rank={rank}, nev={nev}", flush=True)
        if fzp_det_name in DETS:
            fzpspec = fzpr.raw.raw(evt)
        if 'gmd' in DETS:
            gmd = gmdr.raw.milliJoulesPerPulse(evt)
            if gmd is None:
                print("Bad GMD: %d" % nev)
                opstreams[counting_key].N_rejgmd += 1
                continue
        if 'xgmd' in DETS:
            xgmd = xgmdr.raw.milliJoulesPerPulse(evt)
            if xgmd is None:
                print("Bad XGMD: %d" % nev)
                opstreams[counting_key].N_rejxgmd += 1
                continue

        if perform_tptc_conversion:
            gmd_e = gmdr.raw.RMS_E1(evt)

            if gmd_e is None:
                print('Bad GMD: %d' % nev)
                opstreams[counting_key].N_rejgmd += 1
                continue
            
            xgmd_e1 = xgmdr.raw.RMS_E1(evt)
            xgmd_e2 = xgmdr.raw.RMS_E1(evt)

            if (xgmd_e1 is None) or (xgmd_e2 is None):
                print("Bad XGMD: %d" % nev)
                opstreams[counting_key].N_rejxgmd += 1
                continue
        
        if (fzp_det_name in DETS) and (fzpspec is None):
            # print("Bad FZP: %d" % nev)\
            opstreams[counting_key].N_rejfzp += 1
            continue

        if ('laser_wav8_ip1' in DETS) or ('laser_wav8_ip2' in DETS):
            wav8 = wav8r.raw.raw_all(evt)[wav8_chan]
            if wav8 is None:
                print('Bad wav8: %d' % nev)
                opstreams[counting_key].N_rejwav8 += 1
                continue

        dest = evr.raw.destination(evt)

        evt_codes = evr.raw.eventcodes(evt)


        evt_datas = {}
        evt_data_total = {}

        skip_shot = False
        for j, i in enumerate(DETS_hsds):
            evt_datas[i] = {"dest": dest,
                    "evr": evt_codes}
        # evt_data = {"gmd_energy" : gmd,
        #             "xgmd_energy": xgmd,
        #             "dest": dest,
        #             "evr": evt_codes}
            if 'gmd' in DETS:
                evt_datas[i]['gmd_energy'] = gmd
            
            if 'xgmd' in DETS:
                evt_datas[i]['xgmd_energy'] = xgmd

            if ('laser_wav8_ip1' in DETS) or ('laser_wav8_ip2' in DETS):
                evt_datas[i][f'wav8_{wav8_chan}'] = np.max(wav8) - np.min(wav8)

            if fzp_det_name in DETS:
                evt_datas[i]['fzp'] = fzpspec
        
            if perform_tptc_conversion:
                evt_datas[i]['gmd_e'] = gmd_e
                evt_datas[i]['xgmd_e1'] = xgmd_e1
                evt_datas[i]['xgmd_e2'] = xgmd_e2

            if not DROP_MBES:

                try:
                    if gen_cnfg.read_raw:
                        evt_datas[i]['hsd_padded'] = hsdrs[i].raw.waveforms(evt)
                    else:
                        evt_datas[i]['hsd_padded'] = hsdrs[i].raw.padded(evt)
                except Exception as e:
                    print(e)
                    print(f'pychansegs error on {nev}')
                    skip_shot = True
                    break

                if evt_datas[i]['hsd_padded'] == None:
                    print_det = ['raw' if gen_cnfg.read_raw else 'FEX'][0]
                    print(f'{print_det} not seen on {nev}')
                    skip_shot = True
                    break

                # mbes_hsd_fexout = hsdr.raw.peaks(evt)
                # mbes_hsd_wfout = hsdr.raw.waveforms(evt)
                # itof_hsd_fexout = itof_hsdr.raw.peaks(evt)
                # if mbes_hsd_fexout is None:
                    # print("mbes_hsd_fexout is None: %d" % nev)
                    # continue
                # evt_data["hsd_in"]  = process_tofpeaks(hsdpks = {'waveform' : mbes_hsd_wfout[0][0],'FEX_peaks' : mbes_hsd_fexout}, channel = 0, hitfind_config = MINNER_hf_cfg, tbins = Tbins)
                # evt_data["hsd_out"] = process_tofpeaks(hsdpks = {'waveform' : mbes_hsd_wfout[1][0],'FEX_peaks' : mbes_hsd_fexout}, channel = 1, hitfind_config = MOUTER_hf_cfg, tbins = Tbins)
                # evt_data["hsd_ion"] = process_itofpeaks(hsdpks=itof_hsd_fexout,channel=0,hitfind_config=MION_hf_cfg,tbins=itof_Tbins)

            if perform_ATM_q:
                imtt = atmr.raw.raw(evt)
                
                if imtt is None:
                    print("Bad IMTT: %d" % nev)
                    opstreams[counting_key].N_rejimtt += 1
                    skip_shot = True
                    break
                evt_datas[i]['imtt'] = imtt

            evt_datas[i] = evt_processors[i].process_smd_dict(evt_datas[i])

            # print(f'fft size: {len(evt_data["fzp_fft"])}')
            # print(f'fzp_ana.roi {fzp_ana.roi}')

            for hsd_keymap, chan in zip(hsd_keymaps[i],channels[i]):
                # if gen_cnfg.endstation == 'dream':
                if gen_cnfg.hitfind:
                    evt_datas[i][hsd_keymap] = np.histogram(evt_datas[i]['var_hsd_hf_times'][chan], Tbins)[0]
                else:
                    evt_datas[i][hsd_keymap] = np.histogram(evt_datas[i]['hsd_padded'][chan]['times'] * 5939900090.880471, bins=Tbins, weights=evt_datas[i]['hsd_padded'][chan][0])[0]

                if len(evt_data_total.keys()) > 0:
                    evt_data_total[hsd_keymap] = evt_datas[i][hsd_keymap]
                # else:
                #     evt_data[i][f'hsd_{hsd}'] = np.histogram(evt_data['var_hsd_hf_times'][hsd[1]], Tbins)[0]
            # evt_data["hsd_in"] = np.histogram(evt_data['var_hsd_hf_times'][0], Tbins)[0]
            # evt_data["hsd_out"] = np.histogram(evt_data['var_hsd_hf_times'][1], Tbins)[0]
            
            if len(evt_data_total.keys()) == 0:
                if 'gmd' in DETS:
                    evt_datas[i]['gmd'] = evt_datas[i]['gmd_energy']/1000
                if 'xgmd' in DETS:
                    evt_datas[i]['xgmd'] = evt_datas[i]['xgmd_energy']/1000
                if fzp_det_name in DETS:
                    evt_datas[i]['fzp'] = evt_datas[i]['fzp'][fzp_ana.roi]
                evt_data_total = evt_datas[i]

        if len(DETS_hsds) == 0:
            evt_data_total = {"dest": dest,
                    "evr": evt_codes}
            
            if 'gmd' in DETS:
                evt_data_total['gmd_energy'] = gmd

            if 'xgmd' in DETS:
                evt_data_total['xgmd_energy'] = xgmd
            
            if ('laser_wav8_ip1' in DETS) or ('laser_wav8_ip2' in DETS):
                evt_data_total[f'wav8_{wav8_chan}'] = np.max(wav8) - np.min(wav8)

            if fzp_det_name in DETS:
                evt_data_total['fzp'] = fzpspec

            if perform_tptc_conversion:
                evt_data_total['gmd_e'] = gmd_e
                evt_data_total['xgmd_e1'] = xgmd_e1
                evt_data_total['xgmd_e2'] = xgmd_e2

            if perform_ATM_q:
                imtt = atmr.raw.raw(evt)
                
                if imtt is None:
                    print("Bad IMTT: %d" % nev)
                    opstreams[counting_key].N_rejimtt += 1
                    continue

                evt_data_total['imtt'] = imtt

            evt_data_total = evt_processor.process_smd_dict(evt_data_total)

            evt_data_total['gmd'] = evt_data_total['gmd_energy']/1000
            evt_data_total['xgmd'] = evt_data_total['xgmd_energy']/1000
            if fzp_det_name in DETS:
                evt_data_total['fzp'] = evt_data_total['fzp'][fzp_ana.roi]

        if skip_shot:
            print('skipping shot for some reason')
            continue

        if perform_ATM_q:
            atm_jitter = gen_cnfg.pix2fs*(evt_data_total['atm_epos']-gen_cnfg.pix0)

        if perform_tptc_conversion:
            tptcs = [evt_data_total['tptc_1'], evt_data_total['tptc_2']]
            print(tptcs)
        else:
            tptcs = None

        if BIN:
            binidxs = np.zeros(len(BINEDGES), dtype=int)
            for i, (calc_binidx, binedge, evrs_temp) in enumerate(zip(calc_binidxs, BINEDGES, evrs)):
                if perform_ATM_q and (i in atm_inds):
                    binidx = calc_binidx(bindet=bindet, evt=evt, binedges=binedge, atm_jitter = atm_jitter, tptcs=tptcs)
                elif perform_ATM_q and (evrs_temp > 0) and (i not in atm_inds):
                    binidx = calc_binidx(bindet=bindet, evt=evt, binedges=binedge, atm_jitter = 0, tptcs=tptcs)
                else:
                    binidx = calc_binidx(bindet=bindet, evt=evt, binedges=binedge, tptcs=tptcs)

                if binidx is None or binidx<0 or binidx>(n_bins[i]-1):
                    # print(f'Bad BINIDX: {nev}: binidx = {binidx} binidx<0 = {binidx<0} or binidx>(ARGS.nbins-1) = {binidx>(ARGS.nbins-1)}')
                    opstreams[counting_key].N_rejbinidx += 1
                    skip_shot = True
                binidxs[i] = binidx
        else:
            binidxs = np.array([], dtype=int)
        
        if skip_shot:
            print('skipping shot for some reason')
            continue

        if cnfg.folds_num > 1:
            rand_fold = randrange(cnfg.folds_num)
            key_as_tuple = tuple(np.concatenate([binidxs, np.array([rand_fold], dtype=int)]))
            opstream_evt_key = str(key_as_tuple)
        elif binidxs.shape[0] == 0:
            opstream_evt_key = counting_key
        else:
            opstream_evt_key = str(tuple(binidxs))

        try:
            if (fzp_det_name in DETS) and reject_fzp(evt_data_total['fzp'], fzp_ana.roi):
                print("Reject FZP: %d" % nev)
                opstreams[opstream_evt_key].N_rejfzproi += 1
                continue

        except:
            print('Error in Rejecting FZP, shipping shot: %d' % nev)
            opstreams[opstream_evt_key].N_rejfzproi += 1
            continue

        # t1 = time.time()
        # data["loaddat_time"] = (t1-t0)*1e3
        
        # print("starting timing data saving")

        # if BIN:
        #     k_indx = randrange(cnfg.folds_num)
        #     accumulate = opstreams[n_bins*k_indx+binidx].run(evt_data)
        #     t0 = time.time()

        # else:
        #     binidx = randrange(cnfg.folds_num)
        #     accumulate = opstreams[binidx].run(evt_data)

        # print(f'evt data total keys {evt_data_total.keys()}')
        accumulate = opstreams[opstream_evt_key].run(evt_data_total)

outs = {}
for i, (key, opstream) in enumerate(opstreams.items()):
    if opstream.isroot:
        print('Finalizing')
    print(f"rank={rank}, Nloctot={opstream.N_loctot}")
    print(f"Starting to conclude bin {j} of rank {rank}")
    out = opstream.conclude()
    print(f"Concluded bin {j} of rank {rank}") 
    if opstream.isroot:
        opstream.trim_output(out)
    for ky, vl in out.items():
            if hasattr(vl, "numpy"):
                out[ky] = vl.numpy()
    outs[key] = out
if opstream.isroot:
    print('Root is saving to H5')
    updateH5Bin(outH5Fname, outs)

print(f"Rank {rank} completed reduce and file saving step")

smd.done()

if ARGS.preview and opstreams[key].isroot:
    fzproi_good = check_fzproi(out["A"].numpy()) # Note out['A'] is still a torch Tensor
    if fzproi_good:
        print(f"INFO: FZP_roi={FZP_roi} is good.")
    else:
        print(f"FZP_roi={FZP_roi} is too narrow. Check visually and edit.")
comm.Barrier()
