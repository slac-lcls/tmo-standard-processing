###############################################################################################
#                           Outer Product Accumulator Script                                  #
#            Most of this original script was written by Jun Wang and Erik Isele              #
#            The code was adapted and modernized by Kurtis Borne and John Walters             #
#                                                                                             #
#         This code seeks to take a config file and generate shot averages of                 #
#                   various parameters up to three dimensional arrays                         #
###############################################################################################


###############################################################################################
#                                                                                             #
#                                    IMPORT STATEMENTS                                        #
#                                                                                             #
#                           Import packages and helpful functions                             #
#                                                                                             #
###############################################################################################

import numpy as np
import os
import sys
import importlib
import argparse
import psana as ps
import h5py
from mpi4py import MPI
import time
import itertools as it
import psutil
from random import randrange
from socket import gethostname

from tmo_preproc import event_processor as epd
from tmo_preproc.configs.config_utils import common_config_arguments, load_job_config, gen_fname, code_version, scantab_path_generator
from tmo_utils.op_support import OutProdStreamer, keymap_parser, filter_parser, bin_parser, writeh5op

###############################################################################################
#                                                                                             #
#                                    INITIAL PREPARATION                                      #
#                                                                                             #
#                          Set up MPI and some necessary variables                            #
#                                                                                             #
###############################################################################################

#MPI Setup
comm = MPI.COMM_WORLD
rank = comm.Get_rank()
MPIsize = comm.Get_size()

if rank == 0:
    print(f"[tmo_preproc] running {__file__}", flush=True)
    print(f"[tmo_preproc] code version: {code_version()}", flush=True)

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

if rank == 0:
    print(f'Arguments parsed!\n\texp: {ARGS.EXPERIMENT}\n\trun(s): {ARGS.RUN_NUM}\n')

#Config setup

gen_cnfg = importlib.import_module("tmo_preproc.configs.general_config")
job_config = load_job_config('op', ARGS.config)

frac_tab = getattr(job_config,'frac_tab',0)
if frac_tab > 0:
    tab = True
else:
    tab = False

#Environment setup
os.environ['PS_SRV_NODES'] = str(job_config.PS_SRV_NODES)  
os.environ['PS_EB_NODES'] = str(job_config.PS_EB_NODES)  
callback = not(MPIsize == 1 or (MPIsize - (job_config.PS_SRV_NODES)) > rank)

#Set up output file name
OUT_DIR = f'/sdf/data/lcls/ds/tmo/{ARGS.EXPERIMENT}/hdf5/smalldata/op'

#Load in stuff from the config
dets = job_config.dets
opconfig = job_config.opconfig
filters = job_config.filters
bins = job_config.bins

#shmem setup
is_shmem = getattr(job_config, 'mode', None) == 'shmem'
is_drp = gethostname()[:3] =='drp'

if is_shmem:
    if tab:
        raise ValueError(f'You cannot run the op in tabulated mode and in shmem mode')

    events_per_callback = getattr(job_config, 'events_per_callback', 1)

    outCSVname = (
        os.path.expanduser(f"~/{ARGS.config}_m_{MPIsize}_cb_{events_per_callback}.csv")
        if getattr(job_config, 'write_csv', False) else None
    )

    reset_pv_name = 'TMO:VARS:INT:10'
    elog_pv_name  = 'TMO:VARS:STRING:10'

    os.environ['PS_SRV_NODES'] = '1'

    if is_drp:
        server_rank = 0
    else:
        server_rank = MPIsize-1


###############################################################################################
#                                                                                             #
#                                  SAMPLE EVENT PROCESSING                                    #
#                                                                                             #
#    Run a sample event of just padding to know how to adjust arrays and set up op streamer   #
#                                                                                             #
###############################################################################################

#Force all dets to break...
#The shared memory and tabulated preprocessing are interested in this padding, but here it would screw up covariances
for key in dets.keys():
    dets[key]['break_bool'] = True

#we need to do some stupid stuff with the scan variables for this to work...
#make sure all of the scantabs are there and delete the detector if it's not an actual scan
#also check to see if there are accumulation configs for the shmem
rms = []
accum_cnfgs = []
for key, val in dets.items():
    if 'accumulation_cnfg' in val:
        accum_cnfgs.append(True)
    else:
        accum_cnfgs.append(False)
    if (val['analyzer'] == 'scan_Analyzer'):
        for run in ARGS.RUN_NUM:
            try:
                scantab_path = scantab_path_generator(ARGS.EXPERIMENT, run)
            except FileNotFoundError as e:
                raise AssertionError(
                    f'missing scantab for run {run} ({e}), take scan_Analyzer out of dets')

            with h5py.File(scantab_path) as hf:
                det_names = hf['names'][...]

            det_names = [dname.decode('utf-8') for dname in det_names]

            dets[key]['nvar'] = len(det_names) - 1

            if dets[key]['nvar'] == 0:
                rms.append(key)
                print('WARNING: Deleting the scan analyzer class because this is NOT a scan!')

for key in rms:
    del dets[key]

#if we use the blanket "scanvar," then we need to append the appropriate stuff
bintypes = [i['key'] for i in bins]

if 'scanvar' in bintypes:
    scan_ind = bintypes.index('scanvar')
    temp = bins[scan_ind].copy()
    del temp['key']
    for i in range(dets['scan_var']['nvar']):
        bins.insert(scan_ind+i+1, {'key': f'scan_var_{i}', **temp})
    del bins[scan_ind]

bintypes = [i['key'] for i in bins]

#we need to rename all of the detectors to 'scan_var_num' form to read from evt_data
for bin in bins:
    if (isinstance(bin['spec'], type(''))) and (bin['spec'] == 'scantab'):
        if 'scan_var' in bin['key']:
            continue
        else:
            if bin['key'] not in det_names:
                raise ValueError(f'{bin["key"]} is supposed to be a scan variable, but not found in scantab names: {det_names}')
            col = det_names.index(bin['key'])
            bin['key'] = f'scan_var_{col-1}'

#rename for output
bintypes = [det_names[int(i.split('_')[-1])+1] if 'scan_var' in i else i for i in bintypes]

#Instantiate a sample event processor to get dimensions and do some necessary building
#If you pass 'pad' to the event loop it just pulls padding
tic = time.time()
EP_test = epd.EventProcessor(None, dets)
sample_data = EP_test.evt_loop('pad')
ep_axes = EP_test.axes_rollcall()

if rank == 0:
    print(f'Event processor built and test event processed in: {time.time() - tic}\nPossible keys:\n{sample_data.keys()}\n')

#Check to make sure all the required keymaps are present as defined in regnames so you don't call A without defining what A is
keymap_keys = [i[0] for i in opconfig['keymap'].keys()]
keymaps_needed = np.unique(np.concatenate([i.split('t') for i in opconfig['regnames']])) if len(opconfig['regnames']) > 0 else []
for key in keymaps_needed:
    if key not in keymap_keys:
        raise KeyError(f'{key} not found in keymap')

#Reduce keymap to just the required keymaps, so like if I wasn't being called in the regnames, we get rid of it for better bookkeeping
keymap_new = {}
for key in opconfig['keymap'].keys():
    if key in keymaps_needed:
        keymap_new.update({key: opconfig['keymap'][key]})
opconfig['keymap'] = keymap_new
if rank == 0:
    print(f'keymaps processed, updated keymap and keys: {[(key, value["key"]) for key, value in opconfig["keymap"].items()]}')

#Check to make sure all of the required evt_data keys are present in the evt_data
keymap_values = [val['key'] for val in opconfig['keymap'].values()]
keys_needed = np.unique(keymap_values+[i['key'] for i in filters]+[i['key'] for i in bins])
for key in keys_needed:
    if key not in sample_data.keys():
        raise KeyError(f'{key} not present in evt_data, adjust dets accordingly')
    
#Remove unneccesary analyzers from dets now that we know the necessary evt_data keys
# Ideally this will minimize compute time by not doing unnecessary processing steps
for i, (ana, accum) in enumerate(zip(EP_test.analyzers, accum_cnfgs)):
    if accum:
        continue
    
    ana_keys = [j for j in ana.process('pad').keys()]
    if len(np.intersect1d(ana_keys, keys_needed)) == 0:
        if rank == 0:
            print(f'\tRemoving {ana.cnfg["key"]} from dets because keys arent needed')
        del dets[ana.cnfg['key']]


#Now we can build our event handler for the shmem
if is_shmem and (rank == server_rank):
    from tmo_preproc import event_handler as ehd

    evt_handler = ehd.EventHandler(
        dets,
        CSV_file=outCSVname,
        reset_pv_name=reset_pv_name,
        elog_pv_name=elog_pv_name,
        verbose=1
    )

    callbacks = [evt_handler.callback]

else:
    callbacks = []


###############################################################################################
#                                                                                             #
#                                BIN AND FILTER PROCESSING                                    #
#                                                                                             #
#             This will parse the filters and bins lists from the config file                 #
#                                                                                             #
###############################################################################################

tic = time.time()
if rank == 0:
    print('\nParsing keymap, filters, and bins')

#filter parsing and bin parsing
filtmap = filter_parser(filters)
binmap, bin_values, bin_lens = bin_parser(bins, ARGS)
if len(bin_lens) == 0:
    binidx = np.array([0])
    bin_lens = (1,)
else:
    binidx = np.zeros(len(bin_lens), dtype=int)

#take folding into account
dim_output = list(np.copy(bin_lens))
opconfig['bin_dims'] = dim_output
folds_num = getattr(job_config, 'folds_num', 1)
if folds_num > 1:
    if is_shmem:
        raise ValueError(f'Cannot accumulate folds while in shmem mode')
    dim_output_f = dim_output + [folds_num]
    opconfig['folds'] = folds_num
    opconfig['bin_dims_f'] = dim_output_f


###############################################################################################
#                                                                                             #
#                                   INSTANIATE DATASOURCE                                     #
#                                                                                             #
#                         Instanitate psana datasource to read our data                       #
#                                                                                             #
###############################################################################################

#check to see if there are epics variables in the dets to add to xdetectors
xdets = []
if 'EPICS_Analyzer' in [i['analyzer'] for i in dets.values()]:
    if rank == 0:
        print('EPICS variables detected... will not reject that data\n')
    xdets.append('epics')

#Instantiate psana datasource
tic = time.time()
if rank == 0:
    print('Instantiating DataSource')

if is_shmem and is_drp:
    ds = ps.DataSource(shmem='tmo_meb1')
else:
    ds = ps.DataSource(
        exp = ARGS.EXPERIMENT, run=ARGS.RUN_NUM, live=ARGS.live_mode, xdetectors=xdets, **getattr(job_config, 'PSDSKwargs', {})
    )

if tab:
    smd = ds.smalldata(filename = f'{OUT_DIR}/{gen_fname(ARGS.RUN_NUM, job_config.v)}_tab.h5', callbacks=callbacks, batch_size=getattr(job_config, 'batch_size', 1))
else:
    smd = ds.smalldata(callbacks=callbacks, batch_size=getattr(job_config, 'batch_size', 1))

if rank == 0:
    print(f'DataSource instantiated in {time.time()-tic}\n')

if rank == 0:
    print(f'Parsing complete in {time.time() - tic}\n')

    print('Instantiating outer product streamer')

###############################################################################################
#                                                                                             #
#                                 INSTANIATE OP STREAMERS                                     #
#                                                                                             #
#                          Now we can instantiate our heavy hitters                           #
#                                                                                             #
###############################################################################################

#Instantiate keymaps
s2dmap, v2pmap, keymap_axes = keymap_parser(opconfig)

#process axes
output_axes = {}

for keymap, evt_key in s2dmap.items():
    if isinstance(keymap_axes[keymap], type(slice(None))):
        output_axes.update({keymap: ep_axes[evt_key][keymap_axes[keymap]]})
    elif not(isinstance(keymap_axes[keymap], type(None))):
        output_axes.update({keymap: keymap_axes[keymap]})
    elif not(isinstance(ep_axes[evt_key], type(None))):
        output_axes.update({keymap: ep_axes[evt_key]})
    else:
        continue

#Instantiate Outer Product Accumulator Objects
tic = time.time()
opstreamer = OutProdStreamer(opconfig, sample_data, s2dmap, v2pmap, smd=smd, tab=tab)
memory_info = psutil.virtual_memory()
streamer_gb = opstreamer.mem_footprint() / 1024 ** 3
proc_rss_gb = psutil.Process().memory_info().rss / 1024 ** 3
print(f'Rank {rank} : Opstreamer instatiated: {np.round(time.time()-tic)} \n \t Streamer arrays (this rank): {streamer_gb:.2f} GB \n \t Process RSS (this rank): {proc_rss_gb:.2f} GB \n \t Node total memory: {memory_info.total / (1024 ** 3):.2f} GB \n \t Node available memory: {memory_info.available / (1024 ** 3):.2f} GB')

#Preflight: the streamer arrays are fully committed here and every rank holds a copy,
#so compare against what Slurm actually granted this job per node (an OOM kill later
#leaves nothing in the .log/.err -- warn about it now while we still can)
if rank == 0:
    slurm_mem_mb = os.environ.get('SLURM_MEM_PER_NODE')
    if slurm_mem_mb is None and 'SLURM_MEM_PER_CPU' in os.environ:
        slurm_mem_mb = float(os.environ['SLURM_MEM_PER_CPU']) * float(os.environ.get('SLURM_CPUS_ON_NODE', 1))
    tasks_per_node = os.environ.get('SLURM_NTASKS_PER_NODE', os.environ.get('SLURM_TASKS_PER_NODE', '0')).split('(')[0]
    if slurm_mem_mb and tasks_per_node:
        limit_gb = float(slurm_mem_mb) / 1024
        #~2 GB/rank covers python + torch + psana machinery; the extra streamer_gb
        #is the root's reduce buffer materialized at the end of the run
        est_gb = int(tasks_per_node) * (streamer_gb + 2.0) + streamer_gb
        print(f'Estimated job memory per node: {est_gb:.1f} GB (Slurm allocation: {limit_gb:.1f} GB)')
        if est_gb > limit_gb:
            print(f'WARNING: estimated per-node memory ({est_gb:.1f} GB) exceeds the Slurm '
                  f'allocation ({limit_gb:.1f} GB). The job will likely be OOM-killed with no '
                  f'python traceback. Request more memory (submit.sh -M <mem>), reduce '
                  f'folds_num/bins, or coarsen the keymap binning.', flush=True)

if is_shmem:
    evt_handler.build_op(opstreamer, output_axes, bin_lens, bin_values, bintypes)

###############################################################################################
#                                                                                             #
#                                        EVENT LOOP                                           #
#                                                                                             #
#                              Loop over the events in the run(s)                             #
#                                                                                             #
###############################################################################################

for run in ds.runs():
    
    if rank == 0:
        print('\n'+19*'='+'\nStarting Event Loop\n'+19*'='+'\n')

    #Have to check to see if this is the callback node... callback doesn't see the detectors so it breaks on instantiation
    if not(callback):
        EP = epd.EventProcessor(run, dets)

    t0_timestamp = time.time()

    if is_shmem:
        events_since_callback = 0
        callback_N = 0

    for nevt, evt in enumerate(run.events()):
        if (nevt % 1000 == 0) and not(is_shmem):
            print(
                f" time since start : {int((time.time() - t0_timestamp))} seconds : {nevt} : on rank {rank} ~ "
            )

        #Process data for the event
        evt_data = EP.evt_loop(evt)

        #check for damage
        if evt_data is None:
            continue

        #go through filters
        breaker = False
        for key, lambda_func in filtmap.items():
            if not(lambda_func(evt_data[key])):
                breaker = True
                break
        if breaker:
            continue

        #calculate binidx
        if len(bin_lens) > 0:
            breaker = False
            for i, (key, lambda_func) in enumerate(binmap.items()):
                val = lambda_func(evt_data[key])
                if val == None:
                    breaker = True
                    break
                if isinstance(val, np.ndarray):
                    val = val[0]
                binidx[i] = val
            if breaker:
                continue

        #process folds
        if folds_num > 1:
            rand_fold = randrange(folds_num)
            idx_stream = np.concatenate([binidx, np.array([rand_fold], dtype=int)])
        else:
            idx_stream = binidx

        #Calculate outer products and save to chunk / sum in chunk
        accumulate = opstreamer.run(evt_data, idx_stream)
        opstreamer.update_single_shot(binidx, evt.timestamp)

        if tab and (np.random.rand() <= 1/frac_tab):
            accumulate.update({'binidx': binidx})
            smd.event(evt, **accumulate)

        if is_shmem:
            events_since_callback += 1
            if events_since_callback >= events_per_callback:
                ops = opstreamer.retrieve_ops(idx_stream)
                evt_data.update(ops)
                evt_data.update(EP.bin_data())
                evt_data.update({'op_idx': binidx})
                events_since_callback=0
                evt_data['walltime'] = time.time()
                evt_data['callback_N'] = callback_N
                smd.event(evt, **evt_data)
                callback_N += 1




###############################################################################################
#                                                                                             #
#                                      OUTPUT DATA                                            #
#                                                                                             #
#                         Conclude OP Streamers and write to *.h5                             #
#                                                                                             #
###############################################################################################

if is_shmem:
    smd.done()
    comm.Barrier()
    exit()


#process output file
if tab and smd.summary:
    print(f'rank {rank} gathering tabulated data\n')
    smd.save_summary()

out = {}
if opstreamer.isroot:
    print('Finalizing')
print(f"rank={rank}, Nloctot={opstreamer.N_loctot}")
print(f"Starting to conclude rank {rank}")
out = opstreamer.conclude()
print(f"Concluded rank {rank}") 
for ky, vl in out.items():
    if hasattr(vl, "numpy"):
        out[ky] = vl.numpy()
if opstreamer.isroot:
    print('Root is saving to H5')
    #write the output file
    writeh5op(OUT_DIR, rank, ARGS, gen_cnfg, job_config, bintypes, bin_values, bin_lens, dim_output, opconfig['regnames'], out, output_axes)

print(f"Rank {rank} completed reduce and file saving step")

smd.done()

comm.Barrier()
