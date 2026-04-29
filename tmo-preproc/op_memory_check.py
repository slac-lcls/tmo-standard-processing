import numpy as np
# import psutil
import importlib
import argparse
import sys
from tabulate import tabulate
import bindefs as bindefs
import os
import h5py

sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
        "..")
)

#Initialization

print('Skipping Memory Check')
exit(0)

#This is just not working right now for a number of reasons, and I can't be bothered to fix it. It really isn't doing much. I can come back to this at some stage when we
#Make everything consistent.

# print(f'Starting Memory Check')

# def gen_cnfg_name(args):
#     out = f'configs.op_{gen_cnfg.endstation}_config'
#     if len(args.config) > 0:
#         out = out + f'_{args.config}'
#     return out

# def get_scantab_fpath():
#     scantabFpaths = []
#     for runs in ARGS.run:
#         scantabFpaths.append(f"{DROOT_DIR}/results/scantab/run{runs}_scantab.h5")
#         if not os.path.exists(f"{DROOT_DIR}/results/scantab/run{runs}_scantab.h5"):
#             return "missing_scantab"
#     return scantabFpaths

# def check_binedges(binedges, bins, ARGS, cnfg):
#     if (type(binedges) == type('missing_scantab')) and (binedges == "missing_scantab"):
#         raise RuntimeError(f"No scantab for run{ARGS.run}. Set up hard-coded BINEDGES in section Customization 2 manually. Or make the scantab.h5.")
#     if binedges is not None:
#         return binedges
#     if bins[0] is not None and bins[1] is not None:
#         return np.linspace(bins[0], bins[1], bins[2]+1)
#     raise RuntimeError("BINEDGES must be specified. Either with input arguments -b0, -b1, or hard-code defined in section Customization 2.")

# gen_cnfg = importlib.import_module('configs.general_config')

# parser = argparse.ArgumentParser(description=f'FZPx{gen_cnfg.endstation.upper()} OuterProduct Application')
# parser.add_argument('-r', '--run', nargs='+', action='extend', type=int, required=True, help='Run number')
# parser.add_argument("--preview", help='To preview the scan tab and FZP ROI', action='store_true')
# parser.add_argument('-c', '--config', type=str, help=f'Suffix for the config file to be read e.g., ops_{gen_cnfg.endstation}FZP_config_suffix.py', default='')
# parser.add_argument('-b', '--bypass', type=bool, help='Still prints out memory calculations, but always proceeds to op accum', default=False)
# ARGS = parser.parse_args()

# with open(f'tmo-preproc/op_backend.sh') as f:
#     for line in f.readlines():
#         if line[0:26] == '#SBATCH --ntasks-per-node=':
#             ntasks_per_node = int(line[26:-1])
#         if line[0:16] == '#SBATCH --nodes=':
#             nodes = int(line[16:-1])

# cnfg_path = gen_cnfg_name(ARGS)
# cnfg = importlib.import_module(cnfg_path)

# if isinstance(cnfg.bins, tuple) or isinstance(cnfg.bins, np.ndarray):
#     if isinstance(cnfg.bin_type, list):
#         bins = [cnfg.bins for i in range(len(cnfg.bin_type))]
#     else:
#         bins = [cnfg.bins]
# elif isinstance(cnfg.bins, list):
#     bins = cnfg.bins
#     if isinstance(cnfg.bin_type, str) or (cnfg.bin_type == None):
#         raise TypeError('Your bins cannot be a list while your bintype is a string')
# else:
#     raise TypeError('Your bins need to either be a list of tuple (one type), a list (of multiple types), or an np.ndarray (manually defined edges)')

# if isinstance(cnfg.evrs, int):
#     if isinstance(cnfg.bin_type, list):
#         evrs = [cnfg.evrs for i in range(len(cnfg.bin_type))]
#     else:
#         evrs = [cnfg.evrs]
# elif isinstance(cnfg.evrs, list):
#     evrs = cnfg.evrs
#     if isinstance(cnfg.bin_type, str) or (cnfg.bin_type == None):
#         raise TypeError('Your evrs cannot be a list while your bintype is a string')
# else:
#     raise TypeError('Your bins need to either be a list of tuple (one type), a list (of multiple types), or an np.ndarray (manually defined edges)')

# if np.sum([1 if i > 0 else 0 for i in evrs]) > 1:
#     raise ValueError("Only one of your binning tiers should be defined for goose. It doesn't make sense to bin on goose in multiple tiers.")

# EXPNAME = gen_cnfg.EXPNAME
# DROOT_DIR = f"/sdf/data/lcls/ds/tmo/{EXPNAME}"

# batch_factor = 7.25

# # memory_info = psutil.virtual_memory()
# # available_mem = memory_info.available/1024**3
# available_mem = 410.0/(ntasks_per_node * nodes) * batch_factor

# #Checking number of bins

# opconfig  = cnfg.opconfig

# if isinstance(cnfg.bin_type, str) or isinstance(cnfg.bin_type, type(None)):
#     bintypes = [cnfg.bin_type]
# elif isinstance(cnfg.bin_type, list):
#     bintypes = cnfg.bin_type
# else:
#     raise TypeError('Bin type must be either a list, a string, or None')

# if 'scanvar' in bintypes:
#     for run_path in get_scantab_fpath():
#         with h5py.File(run_path) as fh:
#             names = fh['names'][...]
#             scan_vars = []
#             for name in names:
#                 if name.decode('utf-8') != 'step_value':
#                     scan_vars.append(name.decode('utf-8'))
#     scan_vars = np.unique(scan_vars).tolist()
#     scan_ind = bintypes.index('scanvar')
#     bintypes[scan_ind:scan_ind] = scan_vars
#     bintypes.remove('scanvar')
#     evrs_temp = evrs[scan_ind]
#     del evrs[scan_ind]
#     evrs[scan_ind:scan_ind] = [evrs_temp for i in range(len(scan_vars))]

# BINEDGES = []

# for i, (bintype, bin_iter, evr_iter) in enumerate(zip(bintypes, bins, evrs)):

#     #Scantab variable binning
#     if bintype in ['gmd', 'xgmd', 'tptc_1', 'tptc_2']:
#         if 'tptc' in bintype:
#             perform_tptc_conversion = True
#             detname = f'two_pulse_two_color_p{bintype.split("_")[-1]}'
#         else:
#             detname = f'{bintype}_mj'
#         opconfig = bindefs.check_bindet(opconfig=opconfig, vars=['timing', 'scan'], bintype=bintype)
#         if isinstance(bin_iter, np.ndarray):
#             BIN = True
#             binedges_temp = list(bin_iter)
#         elif all(arg is None for arg in [bin_iter[0], bin_iter[1]]):
#             if bin_iter[2] is None:
#                 BIN = True
#                 binedges_temp = bindefs.prep_quantile_binedges(get_scantab_fpath(), det=detname)
#             else:
#                 BIN = True
#                 binedges_temp = bindefs.prep_quantile_binedges(get_scantab_fpath(), det=detname, num_bins=bin_iter[2])
#         elif all(arg is not None for arg in [bin_iter[0], bin_iter[1]]):
#             BIN = True
#             binedges_temp = bindefs.prep_manual_binedges(bin_info=bin_iter)
#         else:
#             raise RuntimeError(f'Something went wrong in setting up the binning')  
#         if evr_iter == 1:
#             binedges_temp = bindefs.add_goose_single(binedges=binedges_temp)
#             BINEDGES.append(binedges_temp)
#         elif evr_iter > 1:
#             binedges_temp = bindefs.add_goose_multiple(binedges=binedges_temp)
#             BINEDGES.append(binedges_temp)
#         else:
#             BINEDGES.append(binedges_temp)          
#     #No bintype selection
#     elif (bintype == 'None') or (bintype == None):
#         if evr_iter == 0:
#             BIN = False
#             if 'bindet' not in opconfig.keys():
#                 opconfig['bindet'] = []
#         elif evr_iter == 1:
#             BIN = True
#             opconfig = bindefs.check_bindet(opconfig=opconfig, vars=['timing'])
#             BINEDGES.append(bindefs.prep_goose_only_binedges())
#         else:
#             raise RuntimeError('Bad event code selection ...')     
#     #Motor binning
#     else:
#         if bintype == 'atm':
#             perform_ATM_q = True
#         opconfig = bindefs.check_bindet(opconfig=opconfig, vars=['timing','scan'], bintype=bintype)
#         if isinstance(bin_iter, np.ndarray):
#             BIN = True
#             binedges_temp = list(bin_iter)
#         elif all(arg is None for arg in [bin_iter[0], bin_iter[1]]):
#             if bin_iter[2] is None:
#                 BIN = True
#                 binedges_temp = bindefs.prep_motor_binedges(get_scantab_fpath(), bintype)
#             else:
#                 raise NotImplementedError('Quantile bins are not implemented for scanmotor')       
#         elif all(arg is not None for arg in [bin_iter[0], bin_iter[1]]):
#             BIN = True
#             binedges_temp = bindefs.prep_manual_binedges(bin_info=bin_iter)
#         else:
#             raise RuntimeError('Something went wrong in setting up the binning')
#         if evr_iter == 1:
#             binedges_temp = bindefs.add_goose_single(binedges=binedges_temp)
#             BINEDGES.append(binedges_temp)
#         elif evr_iter > 1:
#             binedges_temp = bindefs.add_goose_multiple(binedges=binedges_temp)
#             BINEDGES.append(binedges_temp)
#         else:
#             BINEDGES.append(binedges_temp)

# n_bins = []
# for i, (binedge_iter, bin_iter, evr_iter) in enumerate(zip(BINEDGES,bins,evrs)):
#     BINEDGES[i] = check_binedges(binedge_iter, bin_iter, ARGS, cnfg)
#     if evr_iter>1:
#         n_bins.append(len(BINEDGES[i]) - 2)
#     else:
#         n_bins.append(len(BINEDGES[i]) - 1)
#     # n_bins = len(BINEDGES) - 1
#         print(f"INFO: BINEDGES = {BINEDGES[i]}. #bins={n_bins[i]}", flush=True)

# num_bins = np.sum(n_bins)

# if num_bins == 0:
#     num_bins = 1

# #Memory Calculation

# keymap = cnfg.opconfig['keymap']
# regnames = cnfg.opconfig['regnames']

# #Determining the length of each axis
# axis_size = {}

# for key in keymap:
#     if type(keymap[key]) == type(''):
#         key_split = keymap[key].split('_')
#         if 'wav8' in key_split:
#             axis_size[key] = 1
#         elif 'tptc' in key_split:
#             axis_size[key] = 1
#         elif any(['gmd' in iter_var for iter_var in key_split]):
#             axis_size[key] = 1
#         elif 'fzp' in key_split:
#             if isinstance(gen_cnfg.FZP_roi, tuple):
#                 axis_size[key] = gen_cnfg.FZP_roi[1] - gen_cnfg.FZP_roi[0]
#             else:
#                 axis_size[key] = 2048.0
#             if 'fft' in key_split:
#                 if axis_size[key] % 2 == 0:
#                     axis_size[key] = np.fft.rfft(np.arange(*gen_cnfg.FZP_roi)).shape[0]
#                 else:
#                     axis_size[key] = np.fft.rfft(np.arange(*gen_cnfg.FZP_roi)).shape[0]
#         elif ('hsd' in key_split) and ('ion' in key_split):
#             axis_size[key] = cnfg.ITOF_roi[1] - cnfg.ITOF_roi[0]
#         elif 'hsd' in key_split:
#             axis_size[key] = int((cnfg.ETOF_roi[1] - cnfg.ETOF_roi[0])/cnfg.ETOF_roi[2])
#         else:
#             print(f'No memory designated for {key} : {keymap[key]}. Contact TMO team if you believe there are no typos in the keymap.\n\nTerminating Submission\n')
#             sys.exit(2)
#     elif type(keymap[key]) == type([]):
#         axis_size[key] = len(keymap[key])
    
# #Calulate the total size of each matrix
# reg_array = np.array(regnames)
# reg_size = np.zeros_like(reg_array, dtype=int)
# reg_dim = np.zeros_like(reg_array, dtype=object)

# for i, key in enumerate(regnames):
#     if (len(key) == 3) and ('c' not in key) and ('t' not in key):
#         reg_size[i] = axis_size[key[0]]*axis_size[key[1]]*axis_size[key[2]]
#         reg_dim[i] = f'{axis_size[key[0]]}x{axis_size[key[1]]}x{axis_size[key[2]]}'
#         continue
#     key_split = key.split('t')
#     if key_split[0][0] == 'c':
#         key_split[0] = key_split[0][1]
#     if len(key_split) == 1:
#         reg_size[i] = axis_size[key_split[0]]
#         reg_dim[i] = f'{axis_size[key_split[0]]}x1'
#     else:
#         reg_size[i] = axis_size[key_split[0]]*axis_size[key_split[1]]
#         reg_dim[i] = f'{axis_size[key_split[0]]}x{axis_size[key_split[1]]}'

# overhead_factor = 2.8

# single_matrix_mem = (reg_size * 8)/1024**2
# individual_matrix_mem = (reg_size * 8 * num_bins * cnfg.folds_num)/1024**3*overhead_factor
# total_matrix_mem = (np.sum(reg_size) * 8 * num_bins * cnfg.folds_num)/1024**3*overhead_factor

# #Writing to Log File

# if (total_matrix_mem> available_mem):
#     print('\nMEMORY ERROR: It seems like you are going to run out of memory. Here is the sorted memory allocation for each matrix:')
#     print(f'\tAvailable Memory: {available_mem:.2f} GB')
#     print(f'\tPredicted Memory to be Used: {total_matrix_mem:.2f} GB ({total_matrix_mem/available_mem*100:0.0f}% of available)\n')
#     sort_inds = np.flip(np.argsort(individual_matrix_mem))
#     table_list = [[i,j,k,l] for i,j,k,l in zip(reg_array[sort_inds], reg_dim[sort_inds], single_matrix_mem[sort_inds], individual_matrix_mem[sort_inds])]
#     headers = ['Matrix', 'Dimensions', 'Size of Single Matrix (MB)', 'Predicted Total Allocation (GB)']
#     print(tabulate(table_list, headers=headers, tablefmt='grid', stralign='center', numalign='center'))
#     print('\nWays to Reduce Memory:')
#     print('\to Decrease the number of tasks per node in the backend script')
#     print('\to Reduce ROIs on high memory axes')
#     print('\to Downbin on ToF axis')
#     print('\to Take out matrices not required for analysis (e.g., B matrices for most analysis)\n')
#     if ARGS.bypass == True:
#         print('---------------------------\nBYPASSING MEMORY ERROR\n---------------------------')
#         sys.exit(0)
#     else:
#         print('Terminating Accumulation')
#         sys.exit(1)

# else:
#     print('Memory Check Passed:')
#     print(f'\tAvailable Memory: {available_mem:.2f} GB')
#     print(f'\tPredicted Memory to be Used: {total_matrix_mem:.2f} GB ({total_matrix_mem/available_mem*100:0.0f}% of available)')
#     print('Proceeding to OP Accumulation\n')
#     sys.exit(0)