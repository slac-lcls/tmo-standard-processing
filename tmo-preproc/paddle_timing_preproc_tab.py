import sys
import os
import importlib

import argparse
import time

import numpy as np
import psana as ps


from collections import OrderedDict
from functools import partial

from mpi4py import MPI

gen_cnfg = importlib.import_module('configs.general_config')


sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
from tmo_utils.tmo_analyzers import ATMAnalyzer, EventProcessor
from tmo_utils.tmo_analyzers import AccumulateData as accum_data
from tmo_utils.utils import DAQ_detector_checking
from tmo_utils.atm_utils import accumulate_init_bg
from tmo_utils.tmo_ana_tools import FEXpad_peaks2hits




os.environ['PS_SRV_NODES'] = str(gen_cnfg.PS_SRV_NODES)
os.environ['PS_EB_NODES'] = str(gen_cnfg.PS_EB_NODES)

comm = MPI.COMM_WORLD
rank = comm.Get_rank()
size = comm.Get_size()

mode = os.environ.get('PS_PARALLEL', 'mpi')
if rank==0: print("mode: ", mode)

sys.path.append(gen_cnfg.folder_path)
from tmo_utils.tmo_analyzers import ATMAnalyzer, FZPAnalyzer
from tmo_utils.atm_utils import accumulate_init_bg
from tmo_utils.utils import fix_wf_baseline
from tmo_utils.tmo_ana_tools import fzp_analyze_v2
from tmo_utils import tmo_ana_tools

def gen_cnfg_name(args):
    out = f'configs.paddle_timing_tab_config'
    if len(args.config) > 0:
        out = out + f'_{args.config}'
    return out

if rank == 0:
    print('Size: {0}'.format(size))
    print('{0} loading data'.format(rank))
else:
    print('{0} loading data'.format(rank))


parser = argparse.ArgumentParser(description='Preprocessing Tabulation Application')
parser.add_argument('-r', '--run', type=int, required=True, help='Run number')
parser.add_argument('-w', '--save_waveform', action='store_true', help="Flag to save full waveforms.", default=False)
parser.add_argument('-c', '--config', type=str, help='Suffix for the config file to be read e.g., preproc_tab_config_suffix.py', default='')
ARGS = parser.parse_args()

cnfg_path = gen_cnfg_name(ARGS)
cnfg = importlib.import_module(cnfg_path)
if rank == 0:
    print(f'Writing general config file:\n----------')
    with open(gen_cnfg.__file__, 'r') as f:
        print(f.read())
    print(f'----------\nFinish writing general config file\n')
    print(f'Reading from preproc_tab config file: {cnfg_path}\n')
    print(f'Writing contents of config file:\n----------')
    with open(cnfg.__file__, 'r') as f:
        print(f.read())
    print(f'----------\nFinish writing config file\n')

exp = gen_cnfg.EXPNAME # changeme
version = cnfg.data_version # changeme
preprocessed_folder = '/sdf/data/lcls/ds/tmo/{}/scratch/preproc/{}/'.format(exp, version) 

if os.path.isdir(preprocessed_folder):
    if rank==0:
        print('preprocessed_folder exists: ', preprocessed_folder)

else:
    if rank==0:
        print('preprocessed_folder does not exist, creating: ', preprocessed_folder)

    os.mkdir(preprocessed_folder)


filename = preprocessed_folder+'run{}_{}.h5'.format(ARGS.run, version)




# ds instantiation migrated to right before the event loop, to accommodate ATM bg initialization




tmo_dest = 4

Nfound = 0
Nbad = 0
times = None

    

det_rollcall = OrderedDict(
    {
        ("timing", "raw", "eventcodes"): {
            "name": "evr",
            "break": True,
            "preal": [1] * 288,
        },
        ("xgmd", "raw", "milliJoulesPerPulse"): {
            "name": "xgmd_energy",
            "break": False,
            "preal": np.nan,
        },
        ("gmd", "raw", "milliJoulesPerPulse"): {
            "name": "gmd_energy",
            "break": False,
            "preal": np.nan,
        },
        ("timing", "raw", "destination"): {
            "name": "dest",
            "break": True,
             "preal": -1},
        ("laser_wav8_ip1","raw","raw_all"): {
            "name": "wav8",
            "break": True,
            "preal": np.zeros((8, 256))
        }
    }
)


print('making data source: rank',rank)
if cnfg.live_mode:
    print('live mode activated')
    ds = ps.DataSource(exp=exp, run=ARGS.run,live=True,dir=f"/sdf/data/lcls/drpsrcf/ffb/tmo/{exp}/xtc",**cnfg.data_source)
else:
    print('reading from offline mode')
    ds = ps.DataSource(exp=exp, run=ARGS.run,**cnfg.data_source)
print('making small data: rank',rank)
smd = ds.smalldata(filename=filename, batch_size=1000)


# values to not send to callback
rm_keys = ['hsd_padded',
        'evr',
        'imtt',
        'atm_bkg',
        'atm_is_bg',
        'atm_r_contra_filt',
        'atm_bkg',
        'atm_r_contra_mean',
        'var_hsd_hf_times',
        'var_hsd_hf_heights',
        'hsd_fex_max',
        'duck_q',
        'goose_q']

# values to not send to callback depending on config flags

for run in ds.runs():

    print('stepping into run on rank',rank)

    print(f'stepping into experiment on rank {rank}/{size}')

            # adding the scan values to the dictionary
    record_scan = False
    if size==1 or (size-(cnfg.PS_SRV_NODES))>rank:
        scaninfo = list(run.scaninfo.items())
        for i in range(2, len(scaninfo)):
                # motor = list(run.scaninfo.items())[i][0][0]
                det_rollcall.update({scaninfo[i][0][0]:
                                        {"name":"scan_var_{0}".format(i-2),
                                        "break": True,
                                        "preal": np.nan}})
                record_scan = True
        


        
    else:
        print(f'Rank {rank} will not see scan variables')
        

        

    det_rollcall = DAQ_detector_checking(
        det_rollcall, run,live_mode = False
        )  # function that builds the detector attributes to read in the data
     

                
    #     if hasattr(run, 'epicsinfo'):
    #         epics_strs = [item[0] for item in run.epicsinfo.keys()][1:] # first one is weird
    #         epics_detectors = [run.Detector(item) for item in epics_strs]


    build_tic,build_time, build_evts = time.time(),0,0
    
    readin_tic,readin_time,readin_evts = time.time(),0, 0

    process_tic,process_time,process_evts = time.time(), 0,0

    callback_tic,callback_time,callback_evts = time.time(),0,0

    initialize_timing = True
    for nevt, evt in enumerate(run.events()):

        if initialize_timing:
            t0_timestamp = evt.timestamp
            initialize_timing = False
        if nevt%1000==0:    
            print(f' time since start : {int((evt.timestamp - t0_timestamp)*10**-9)} seconds : {nevt} : on rank {rank} ~ ')
        
        build_time += (time.time() - build_tic)
        build_evts +=1
        if build_evts%1000==0:    
            print(f"build time = {int((10**6*(build_time/build_evts)))} us on rank {rank} ~ ")
        
        try:

            readin_tic = time.time()

            data = {}

            skip_q = False

            tic = time.time()
            for det_atts in det_rollcall.values():
                value = det_atts["atts"](evt)

                if (value is None) and (
                    det_atts["break"]
                ):  # shot will be skipped ~ important data returned None
                    if cnfg.det_fail_readback:
                        print(
                        "critical failed detector {0} on shot {1} : detector failed number {2}".format(
                            det_atts["name"], nevt, det_atts["failed"]
                        )
                        )
                    det_atts["failed"] += 1
                    skip_q = True
                    break
                elif (value is None) and (
                    not det_atts["break"]
                ):  # data will be preallocated ~ unimportant detector returned None
                    data[det_atts["name"]] = det_atts["preal"]
                    if cnfg.det_fail_readback:
                        print(
                        "unimportant failed detector {0} on shot {1}, detector failed number {2}".format(
                            det_atts["name"], nevt, det_atts["failed"]
                        )
                        )
                    det_atts["failed"] += 1

                else:
                    data[det_atts["name"]] = value

            if skip_q:
                build_tic = time.time()
                Nbad+=1
                build_tic = time.time()

                continue  # skip this shot

            readin_time += (time.time() - readin_tic)
            readin_evts +=1
            if readin_evts%1000==0:    
                print(f"read in time = {int((10**6*(readin_time/readin_evts)))} us on rank {rank} ~ ")
            
            process_tic = time.time()
            [data.update({'evr_'+str(val): data['evr'][val]}) for val in cnfg.evrs_slct]

            process_time += (time.time() - process_tic)
            process_evts +=1
            if process_evts%1000==0:    
                print(f"process time = {int((10**6*(process_time/process_evts)))} us on rank {rank} ~ ")



            # Get rid of the dictionaries in data dictionary so small-data tools can handle it ...

            for key in rm_keys:
                if key in data.keys(): 
                    del data[key]


            callback_tic=time.time()
            smd.event(evt, **data)
            callback_time += (time.time()-callback_tic)
            callback_evts+=1
            if callback_evts%1000==0:
                print(f"callback time = {int((10**6*(callback_time/callback_evts)))} us on rank {rank} ~ ")







            Nfound += 1


        except Exception as e:

            print(f'exception on shot {nevt} : rank {rank} : {e}')
            
            Nbad+=1

        build_tic = time.time()


if smd.summary:
    Nbad = smd.sum(Nbad)
    Nfound = smd.sum(Nfound)
    summary_info = {} # a nested dictionary that will be flattened within smd.save_summary 

    detector_list = []
    for key in det_rollcall.keys():
        print(key)
        detector_list.append(str(key).replace("'", "").replace("(", "").replace(")", "").replace(", ", "-"))
    summary_info["det_rollcall"] = detector_list
    if record_scan: 
        for i in range(2, len(scaninfo)):
                # motor = list(run.scaninfo.items())[i][0][0]
                
                summary_info["scan_var_name_"+str(i-2)] = str(scaninfo[i][0][0])
    # if record_mbes_hsd:
    #     summary_info['peak_find_out_params'] = cnfg.peak_find_out_params
    #     summary_info['peak_find_in_params'] = cnfg.peak_find_in_params
    # if record_fzp:
    # summary_info["FZPdesc"] = fzp_ana.export_state
    smd.save_summary(summary_info, Nfound=Nfound, Nbad=Nbad, 
                     )
    

smd.done()
