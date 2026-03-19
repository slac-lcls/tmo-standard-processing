#!/usr/bin/env python3

import numpy as np
import psana as ps
import h5py
import sys

import time

import os
import traceback
from pathlib import Path

from collections import OrderedDict
from scipy.optimize import curve_fit
from scipy.ndimage import gaussian_filter as gf

from socket import gethostname
from event_handler import EventHandler
from event_processor import EventProcessor
import config_analysis as cnfg
import pickle

from locate_path import locate_import_path

import random

# MPI setup
from mpi4py import MPI

comm = MPI.COMM_WORLD
rank = comm.Get_rank()
size = comm.Get_size()


utils_path = locate_import_path()
if rank == 0: print(f"tmo_utils path location : {utils_path}")
sys.path.append(utils_path)
from tmo_utils.tmo_analyzers import ATMAnalyzer



# preallocation of the hsd values ~ they are dictionaries...

hsd_preal_dict = {}
# preallocation of the hsd waveform dictionary
times_preal = np.arange(0, 9.99502404e-06, 1.6826923076923078e-10)
for hsd_i in [0,1]:
    hsd_preal_dict[hsd_i] = {}
    hsd_preal_dict[hsd_i]["times"] = times_preal
    hsd_preal_dict[hsd_i][0] = np.zeros_like(times_preal)

with open("FEX_pad.pkl", "rb") as file:
    hsd_preal_FEX_dict = pickle.load(file)


det_call_dict = OrderedDict(
    {
        ("dream_hsd_lmcp", "raw", "padded"): {
            "name": "hsd_waveforms",
            "break": True,
            "preal": hsd_preal_dict,
        },
        ("mbes_hsd", "raw", "peaks"): {
            "name": "hsd_fex_peaks",
            "break": False,
            "preal": hsd_preal_FEX_dict,
        },
        ("itof_hsd", "raw","waveforms"):{
            "name": "itof_hsd",
            "break": False,
            "preal": hsd_preal_dict,
        },
        ("timing", "raw", "eventcodes"): {
            "name": "evr",
            "break": False,
            "preal": [1] * 288,
        },
        ("xgmd", "raw", "milliJoulesPerPulse"): {
            "name": "xgmd_energy",
            "break": False,
            "preal": 1000,
        },
        ("gmd", "raw", "milliJoulesPerPulse"): {
            "name": "gmd_energy",
            "break": False,
            "preal": 1000,
        },
        ("timing", "raw", "destination"): {"name": "dest", "break": True, "preal": -1},
        ("atm_piranha_ip2", "raw", "raw"): {
            "name": "imtt",
            "break": False,
            "preal": np.zeros((2048)),
        },
        ("tmo_atmopal", "raw", "image"): {
            "name": "imtt_opal",
            "break": False,
            "preal": np.zeros((1024, 1024)),
        },
        ("tmo_fzppiranha", "raw", "raw"): {
            "name": "im_fzp",
            "break": False,
            "preal": np.zeros((2048)),
        },
    }
)
tmo_dest = 4


def create_dummy_function(preallocated_value):
    """
    In the event that the detector that we want to call is not in the DAQ ~ but we want to proceed with the analysis, we will simply create a dummy
    function that can act as the exp.Detector('key') attributes.
    Whenever this attribute is called with the event generator ~ it will simply spit out the preallocated thing we wanted.
    """

    def dummy_function(*args, **kwargs):
        return preallocated_value

    return dummy_function


def DAQ_detector_checking(det_call_dict, exp_run):
    daq_dict = exp_run.detinfo  # call a list of detectors and attributes from the DAQ

    for value in daq_dict.items():
        print(value)

    # build list of tuples for the detectors in DAQ and the detectors you want to call for easy comparison ...

    # DAQ list ~ put the attribute into the key tuple
    det_call_tuple = [
        key + tuple([att]) for key, value in daq_dict.items() for att in value
    ]

    # Call list ~ just get the keys that are tuples themselves in form ('detector', 'data format', 'parameter attribute')
    daq_tuple = det_call_dict.keys()

    common = set(daq_tuple).intersection(
        set(det_call_tuple)
    )  # returns keys that are in both list
    missing = set(daq_tuple).difference(
        set(det_call_tuple)
    )  # returns keys that in call dictionary but are missing in the DAQ list

    print("\n In DAQ:")
    for element in common:
        print(f"\t {element}")
        det_call_dict[element]["atts"] = getattr(
            getattr(
                exp_run.Detector(element[0]), element[1]  # 'detector'
            ),  # 'data format'
            element[2],
        )  # 'parameter attribute'
        det_call_dict[element]["failed"] = 0
    print("\n Not in DAQ: ")

    for element in missing:
        print(f"\t {element}")

        if det_call_dict[element]["break"] is False:

            print(
                "\t \t We decided we dont want this detector ~ we will preallocate every shot"
            )
            det_call_dict[element]["atts"] = create_dummy_function(
                det_call_dict[element]["preal"]
            )

        elif det_call_dict[element]["break"] is True:
            if size == 1 or rank != callback_rank:
                print(
                    f"\t \t We decided we want this detector ~ so we are breaking: rank {rank}"
                )
                sys.exit()
            else:
                det_call_dict[element]["atts"] = create_dummy_function(
                    det_call_dict[element]["preal"]
                )
        else:
            print(f"Something is wrong with prealocation flag in {element}")
    return det_call_dict


def callback_wrapper(data_dict):
    """
    attribute callback in the event_handler class that will do all the additional multi-shot processing and plotting
    """
    evt_handler.callback(data_dict)


if __name__ == "__main__":

    tic = time.time()
    """
    to get the shared memory version running, ssh to psdev and then ssh to drp-neh-cmp007 
    to read from xtc, ssh to psana
    make sure that conda2 python environment is set: source /cds/sw/ds/ana/conda2/manage/bin/psconda.sh 
    to check the rate of the DAQ, go to (check out MEB event rate):
    https://pswww.slac.stanford.edu/system/grafana/d/FyA_DdXmz/teb-performance?orgId=1&var-instrument=tmo&var-partition=0&from=now-5m&to=now&refresh=5s
    """

    if rank==0 : print("\n Host Name: {0} \n".format(gethostname()))
    callback_rank = size - 1 if gethostname()[:3] == "sdf" else 0

    EVT_IR_ON = 282  # aka "laser on", intensity ON/OFF, not cotime/mistimed # leave as None if no ON/OFF flipping
    EVT_MISTIME = 281  # aka "goose"

    # evt_mistime indicates mistimed or not
    # evt_IRon indicates IR intensity on/off, rather than on-time or mistimed
    atm_analyzer = ATMAnalyzer(
        gauss_sgm=25,
        dark_baseline=10,
        roll_rate=0.1,
        min_xgmd=cnfg.tt_gdlim,
        evt_mistime=281,
        evt_IRon=282,
        # ROI_IRcutoff=0.05
    )

    if rank == callback_rank:  # initialize object used in the callback function here.
        print(f"callback_rank = {callback_rank}")
        global evt_handler

        evt_handler = EventHandler(
            atm_analyzer,
            gdlim=cnfg.gdlim,
            hsd_slct=cnfg.hsd_slct,
            port_compare_slct=cnfg.port_compare_slct,
            avg_nums=cnfg.avg_nums,
            tof_int_roi=cnfg.tof_int_roi,
            hsd_bin_len_dict=cnfg.hsd_bin_len_dict,
            hf_hist_bin_len=cnfg.hf_hist_bin_len,
            hsd_bin_times_dict=cnfg.hsd_bin_times_dict,
            hist_times=cnfg.hist_times,
            perform_tt=cnfg.perform_tt,
            size=size,
        )

    evt_processor = EventProcessor(
        atm_analyzer,
        tmo_dest=tmo_dest,
        hist_times=cnfg.hist_times,
        hsd_slct=cnfg.hsd_slct,
        wf_threshold_q=cnfg.wf_threshold_q,
        wf_threshold=cnfg.wf_threshold,
        tof_roi=cnfg.tof_roi,
        height_fex_pk_fnd=cnfg.height_fex_pk_fnd,
        prominence_fex_pk_fnd=cnfg.prominence_fex_pk_fnd,
        t0_list=cnfg.t0_list,
        tof_int_roi=cnfg.tof_int_roi,
        size=size,
        hsd_bin_len_dict = cnfg.hsd_bin_len_dict
    )

    os.environ["PS_SRV_NODES"] = "1"

    host_prefix = gethostname()[:3]
    if host_prefix == "sdf":
        exp_name = "tmo101333524"
        run_num = 771
        ds = ps.DataSource(exp=exp_name, run=[run_num])
        offline_test = False
    elif host_prefix == "drp":
        offline_test = False
        ds = ps.DataSource(shmem="tmo_meb1",max_events = 10_000)
    else:
        print(
            "\n Improper host name for shared memory: {0}, \n exiting \n".format(
                gethostname()
            )
        )
        sys.exit()

    smd = ds.smalldata(batch_size=1, callbacks=[callback_wrapper])

    
    for exp_run in ds.runs():
        print(f'stepping into experiment on rank {rank}/{size}')

        det_call_dict = DAQ_detector_checking(
            det_call_dict, exp_run
        )  # function that builds the detector attributes to read in the data

        if cnfg.scan_run:
            try:
                motor = list(exp_run.scaninfo.items())[2][0][0]
                scan_var = exp_run.Detector(motor)
                print(f"Motor scan: {motor}")
            except Exception as e:
                print(e)
                scan_var = create_dummy_function(0)
                print("No scan motor detected")
        else:
            try:
                scan_var = create_dummy_function(0)
                #scan_var = exp_run.Detector("las_phase_control_set")
                print(f"Motor fly scan: lxt")
            except Exception as e:
                print(e)
                scan_var = create_dummy_function(0)
                print("No scan motor detected")
        
        build_tic,build_time, build_evts = time.time(),0,0
        
        readin_tic,readin_time,readin_evts = time.time(),0, 0

        process_tic,process_time,process_evts = time.time(), 0,0

        callback_tic,callback_time,callback_evts = time.time(),0,0
        
        nevt_accum=0

        clear_buffer = True
        for nevt, evt in enumerate(exp_run.events()):
            
            
            build_time += (time.time() - build_tic)
            build_evts +=1
            if build_evts%100==0:    
                print(f"rank {rank} ~ build time = {int((10**3*(build_time/build_evts)))} ms")
            
            readin_tic = time.time()
            try:
                readin_tic = time.time()
                skip_q = False

                smd_dict = (
                    {}
                )  # preallocate dictionary that contains the single shot data that will get sent to 'event_processor' for further analysis and then 'event_handler' for plotting

                # Read the data
                for det_atts in det_call_dict.values():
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
                        smd_dict[det_atts["name"]] = det_atts["preal"]
                        if cnfg.det_fail_readback:
                            print(
                            "unimportant failed detector {0} on shot {1}, detector failed number {2}".format(
                                det_atts["name"], nevt, det_atts["failed"]
                            )
                            )
                        det_atts["failed"] += 1

                    else:
                        smd_dict[det_atts["name"]] = value

                if skip_q:
                    build_tic = time.time()
                    print(f'rank {rank} skipping shot {nevt}')
                    continue  # skip this shot

                readin_time += (time.time() - readin_tic)
                readin_evts +=1
                if readin_evts%100==0:    
                    print(f"rank {rank} ~ read in time = {int((10**3*(readin_time/readin_evts)))} ms")

                nevt_accum+=1
                smd_dict["nevt"] = nevt
                smd_dict["nevt_accum"]=nevt_accum
                smd_dict["timestamp"] = evt.timestamp

                smd_dict["scan_var"] = scan_var(evt)
                #smd_dict["scan_var"] = np.random.randint(0,10)
                smd_dict["rank"] = rank

                ## PROCESSING DATA
                process_tic = time.time()
                
                smd_dict = evt_processor.process_smd_dict(smd_dict,clear_buffer)
                
                process_time += (time.time() - process_tic)
                process_evts +=1
                if process_evts%100==0:    
                    print(f"rank {rank} ~ process time = {int((10**3*(process_time/process_evts)))} ms")

                ## CALLBACK DATA
                if nevt%cnfg.callback_rate==0:
                    callback_tic = time.time()
                    # print(smd_dict["nevt_accum"])
                    smd.event(evt, **smd_dict)
                    callback_time += (time.time()-callback_tic)
                    callback_evts +=1                    
                    print(f"rank {rank} ~ callback time = {int((10**3*(callback_time/callback_evts)))} ms")
                    clear_buffer = True
                else:
                    clear_buffer = False                    
            except Exception as e:  # catch all exceptions and try and troubleshoot
                # exc_type, exc_obj, exc_tb = sys.exc_info()
                # fname = os.path.split(exc_tb.tb_frame.f_code.co_filename)[1]
                print(f"""Error Occured on shot: {nevt} rank :{rank} \n""")
                print(traceback.format_exc())
                sys.exit()


            build_tic = time.time()

    toc = time.time()

    print(f"rank {rank} time with events and {size} cores: {toc-tic}")
