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

sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
          "..")
          )

import event_processor as epd
from configs.config_utils import common_config_arguments, find_job_config_location, gen_fname
from tmo_utils.op_support import OutProdStreamer, keymap_parser, filter_parser, bin_parser, writeh5op, scantab_file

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
job_config_location = find_job_config_location('op',ARGS.config)
gen_cnfg = importlib.import_module("configs.general_config")
job_config = importlib.import_module(job_config_location)

if job_config.frac_tab > 0:
    tab = True
else:
    tab = False

#Environment setup
os.environ['PS_SRV_NODES'] = str(job_config.PS_SRV_NODES)  
os.environ['PS_EB_NODES'] = str(job_config.PS_EB_NODES)  
callback = not(MPIsize == 1 or (MPIsize - (job_config.PS_SRV_NODES)) > rank)

#Set up output file name
OUT_DIR = f'/sdf/data/lcls/ds/tmo/{ARGS.EXPERIMENT}/scratch/op'

#Load in stuff from the config
dets = job_config.dets
opconfig = job_config.opconfig
filters = job_config.filters
bins = job_config.bins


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
rms = []
for key, val in dets.items():
    if val['analyzer'] == 'scan_Analyzer':
        for run in ARGS.RUN_NUM:
            if not os.path.exists(scantab_file(ARGS.EXPERIMENT, run)):
                raise AssertionError(f'missing scantab for run {run} at path: {scantab_file(ARGS.EXPERIMENT, run)}, take out scan analyzer from dets')
            
            with h5py.File(scantab_file(ARGS.EXPERIMENT, run)) as hf:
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
keymaps_needed = np.unique(np.concatenate([i.split('t') for i in opconfig['regnames']]))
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
    print(f'keymaps processed, updated keymap and keys: {[(key, value["key"]) for key, value in opconfig["keymap"].items()]}\n')

#Check to make sure all of the required evt_data keys are present in the evt_data
keymap_values = [val['key'] for val in opconfig['keymap'].values()]
keys_needed = np.unique(keymap_values+[i['key'] for i in filters]+[i['key'] for i in bins])
for key in keys_needed:
    if key not in sample_data.keys():
        raise KeyError(f'{key} not present in evt_data, adjust dets accordingly')
    
#Remove unneccesary analyzers from dets now that we know the necessary evt_data keys
# Ideally this will minimize compute time by not doing unnecessary processing steps
for i, ana in enumerate(EP_test.analyzers):
    ana_keys = [j for j in ana.process('pad').keys()]
    if len(np.intersect1d(ana_keys, keys_needed)) == 0:
        if rank == 0:
            print(f'Removing {ana.cnfg["key"]} from dets because keys arent needed\n')
        del dets[ana.cnfg['key']]


###############################################################################################
#                                                                                             #
#                                BIN AND FILTER PROCESSING                                    #
#                                                                                             #
#             This will parse the filters and bins lists from the config file                 #
#                                                                                             #
###############################################################################################

tic = time.time()
if rank == 0:
    print('Parsing keymap, filters, and bins')

#filter parsing and bin parsing
filtmap = filter_parser(filters)
binmap, bin_values, bin_lens = bin_parser(bins, ARGS)
binidx = np.zeros(len(bin_lens), dtype=int)

#take folding into account
dim_output = list(np.copy(bin_lens))
opconfig['bin_dims'] = len(dim_output)
if job_config.folds_num > 1:
    dim_output.append(job_config.folds_num)
if len(dim_output) == 0:
    dim_output = [1]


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
ds = ps.DataSource(
    exp = ARGS.EXPERIMENT, run=ARGS.RUN_NUM, live=ARGS.live_mode, xdetectors=xdets, **job_config.PSDSKwargs
)

if tab:
    smd = ds.smalldata(filename = f'{OUT_DIR}/{gen_fname(ARGS.RUN_NUM, job_config.v)}_tab.h5')
else:
    smd = ds.smalldata()

if rank == 0:
    print(f'DataSource instantiated in {time.time()-tic}\n')

if rank == 0:
    print(f'Parsing complete in {time.time() - tic}\n')

    print('Instantiating outer product objects')

###############################################################################################
#                                                                                             #
#                                 INSTANIATE OP STREAMERS                                     #
#                                                                                             #
#                          Now we can instantiate our heavy hitters                           #
#                                                                                             #
###############################################################################################

#Instantiate keymaps
s2dmap, v2pmap, keymap_axes = keymap_parser(opconfig)

#Instantiate Outer Product Accumulator Objects
tic = time.time()
opstreams = {}
itprod = it.product(*[np.arange(i).tolist() for i in dim_output]) #generate op streamer for each bin combination
for j, k in enumerate(itprod):
    opstreams_key = str(k)
    if j == 0:
        counting_key = str(np.copy(opstreams_key)) #to keep track of timestamps and binidxs
    opstreams[opstreams_key] = OutProdStreamer(opconfig, sample_data, s2dmap, v2pmap, smd=smd, tab=tab)

    #memory check
    memory_info = psutil.virtual_memory()
    print(f'Rank {rank} : Bin {j+1}/{np.prod(dim_output)} instatiated: {np.round(time.time()-tic)} \n \t Total memory: {memory_info.total / (1024 ** 3):.2f} GB \n \t  Available memory: {memory_info.available / (1024 ** 3):.2f} GB \n \t  Used memory: {memory_info.used / (1024 ** 3):.2f} GB \n \t Memory percentage used: {memory_info.percent}%')


###############################################################################################
#                                                                                             #
#                                        EVENT LOOP                                           #
#                                                                                             #
#                              Loop over the events in the run(s)                             #
#                                                                                             #
###############################################################################################

for run in ds.runs():
    
    if rank == 0:
        print('\n\nStarting Event Loop\n')

    #Have to check to see if this is the callback node... callback doesn't see the detectors so it breaks on instantiation
    if not(callback):
        EP = epd.EventProcessor(run, dets)

    t0_timestamp = time.time()

    for nevt, evt in enumerate(run.events()):
        if nevt % 1000 == 0:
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
            if tab:
                binidx_out = binidx
        elif tab:
            binidx_out = np.array([0])

        #process folds
        if job_config.folds_num > 1:
            rand_fold = randrange(job_config.folds_num)
            opstream_evt_key = str(tuple(np.concatenate([binidx, np.array([rand_fold], dtype=int)])))
        elif binidx.shape[0] == 0:
            opstream_evt_key = counting_key
        else:
            opstream_evt_key = str(tuple(binidx))

        #Save timestamps and binidxs
        opstreams[counting_key].timestamps[opstreams[counting_key].timestamps[-1]] = evt.timestamp
        opstreams[counting_key].binidxs[opstreams[counting_key].timestamps[-1]] = binidx
        opstreams[counting_key].timestamps[-1] += 1

        #Calculate outer products and save to chunk / sum in chunk
        accumulate = opstreams[opstream_evt_key].run(evt_data)

        if tab and (np.random.rand() <= 1/job_config.frac_tab):
            accumulate.update({'binidx': binidx_out})
            smd.event(evt, **accumulate)

###############################################################################################
#                                                                                             #
#                                      OUTPUT DATA                                            #
#                                                                                             #
#                         Conclude OP Streamers and write to *.h5                             #
#                                                                                             #
###############################################################################################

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


#process output file
if tab and smd.summary:
    print(f'rank {rank} gathering tabulated data\n')
    smd.save_summary()

outs = {}
for i, (key, opstream) in enumerate(opstreams.items()):
    if opstream.isroot:
        print('Finalizing')
    print(f"rank={rank}, Nloctot={opstream.N_loctot}")
    print(f"Starting to conclude bin {j} of rank {rank}")
    out = opstream.conclude()
    print(f"Concluded bin {j} of rank {rank}") 
    for ky, vl in out.items():
            if hasattr(vl, "numpy"):
                out[ky] = vl.numpy()
    outs[key] = out
if opstream.isroot:
    print('Root is saving to H5')
    #write the output file
    writeh5op(OUT_DIR, rank, ARGS, gen_cnfg, job_config, bintypes, bin_values, bin_lens, dim_output, opconfig['regnames'], outs, output_axes)

print(f"Rank {rank} completed reduce and file saving step")

smd.done()

comm.Barrier()
