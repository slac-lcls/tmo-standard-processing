#!/usr/bin/env python3

import os
import time
import sys
import pickle
import epics
import h5py

from socket import gethostname
from functools import partial
from collections import OrderedDict
from event_handler import EventHandler

from locate_path import locate_import_path

import config_analysis as cnfg
import numpy as np
import psana as ps

# MPI setup
from mpi4py import MPI

comm = MPI.COMM_WORLD
rank = comm.Get_rank()
size = comm.Get_size()


utils_path = locate_import_path()
if rank == 0: print(f"tmo_utils path location : {utils_path}")
sys.path.append(utils_path)
from tmo_utils.tmo_analyzers import ATMAnalyzer, EventProcessor
from tmo_utils.tmo_analyzers import AccumulateData as accum_data

from tmo_utils.utils import DAQ_detector_checking, create_dummy_function
from tmo_utils.tmo_ana_tools import FEXpad_peaks2hits
# from tmo_utils.bindefs import get_scan_binedges, calc_gsmotor_binidx, get_bindet

# preallocation of the hsd values ~ they are dictionaries...

hsd_preal_dict = {}
hsd_ion_preal_dict = {}

# preallocation of the hsd waveform dictionary
HSD_BIN = 1.6826923076923078e-10

for hsd_i in [0,1]:
    hsd_preal_dict[hsd_i] = {"times" : np.arange(0, 11_880)*HSD_BIN, 0 : np.zeros(11_880)}




hsd_ion_preal_dict[0] = {"times" : np.arange(0, 59_400)*HSD_BIN, 0 : np.zeros(59_400)}

with open("FEX_pad.pkl", "rb") as file:
    hsd_preal_FEX_dict = pickle.load(file)


det_rollcall = OrderedDict(
    {
        ("xgmd", "raw", "milliJoulesPerPulse"): {
            "name": "xgmd_energy",
            "break": True,
            "preal": 10**-6,
        },
        ("gmd", "raw", "milliJoulesPerPulse"): {
            "name": "gmd_energy",
            "break": True,
            "preal": 10**-6,
        },
        ("mrco_hsd","raw","padded"):{
            "name": "hsd_padded",
            "break": True,
            "preal": hsd_preal_dict
        },
        ("timing", "raw", "eventcodes"): {
            "name": "evr",
            "break": True,
            "preal": [1] * 288,
        },
        ("timing", "raw", "destination"): {"name": "dest", "break": True, "preal": -1},
        ("atm_piranha_ip1", "raw", "raw"): {
            "name": "imtt",
            "break": True,
            "preal": np.zeros((2048)),
        },
        ("tmo_atmopal", "raw", "image"): {
            "name": "imtt_opal",
            "break": False,
            "preal": np.zeros((1024, 1024)),
        },
        ("fzp_piranha", "raw", "raw"): {
            "name": "fzp",
            "break": True,
            "preal": np.zeros((2048)),
        },
    }
)





def callback_wrapper(data_dict):
    """
    attribute callback in the event_handler class that will do all the additional multi-shot processing and plotting
    """
    evt_handler.callback(data_dict,
                         tt_gdlim=cnfg.tt_gdlim)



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

    os.environ['PS_SRV_NODES'] = '1' #added for psana smalldata
    # os.environ['PS_EB_NODES'] = str(size-1) # number of event builder nodes


    host_prefix = gethostname()[:3]

    exp_name = cnfg.experiment_name
    run_num = cnfg.run_number

    if host_prefix == "sdf":
        ds = ps.DataSource(exp=exp_name, run=[run_num], **cnfg.ds_kwarts)
        scan_tab_file = f'/sdf/data/lcls/ds/tmo/{exp_name}/results/scantab/run{run_num}_scantab.h5'
    elif host_prefix == "drp":
        ds = ps.DataSource(shmem="tmo_meb1") 
        scantab_bins=None
        scantab_edges=None
        scan_tab_file = f'/cds/home/opr/tmoopr/daq_scan_preproc/{exp_name}/run{run_num}_scantab.h5'


    else:
        print(
            "\n Improper host name for shared memory: {0}, \n exiting \n".format(
                gethostname()
            )
        )
        sys.exit()
    
    if os.path.exists(scan_tab_file) and cnfg.scan_run:
        print(f"The file '{scan_tab_file}' exists.")
        with h5py.File(scan_tab_file) as hf:
            for keys in hf:
                print(keys)
            if 'tab' in hf.keys():
                tab = np.array(hf['tab'])
                print('scan tab',tab)
                scan_bins = np.unique(tab[:,1])
                binedges = np.concatenate([[-np.inf],0.5*(scan_bins[1:]+scan_bins[:-1]),[np.inf]])
            else:
                print(f"No scan tab found in {scan_tab_file}, setting scan edges to 0")
                scan_bins = np.array([0])
    else:
        print(f"The file '{scan_tab_file}' does not exist, setting scan edges to 0.")
        scan_bins = np.array([0])

    binedges = np.concatenate([[-np.inf],0.5*(scan_bins[1:]+scan_bins[:-1]),[np.inf]])

    # evt_mistime indicates mistimed or not
    # evt_IRon indicates IR intensity on/off, rather than on-time or mistimed
    atm_analyzer = ATMAnalyzer(
        **cnfg.ATMcnfg
    )


    if rank == callback_rank:  # initialize object used in the callback function here.
        print(f"callback_rank = {callback_rank}")
        global evt_handler

        evt_handler = EventHandler(
                perform_ATM_q=cnfg.perform_ATM_q,
                perform_hf_q = cnfg.perform_hf_q,
                atm_esnr_edges = cnfg.atm_esnr_edges,
                atm_eheight_edges = cnfg.atm_eheight_edges,
                atm_epos_edges = cnfg.atm_epos_edges,
                hits_per_shot_edges = cnfg.hits_per_shot_edges,
                gmd_edges = cnfg.gmd_edges,
                xgmd_edges = cnfg.xgmd_edges,
                hsd_slct=cnfg.hsd_slct,
                hsd_fex_max_edges = cnfg.hsd_fex_max_edges,
                hsd_hf_heights_edges = cnfg.hsd_hf_heights_edges,
                etof_edges = cnfg.etof_edges,
                size=size,
                fzp_avg=cnfg.fzp_avg,
                scan_bins = scan_bins
            )
    

    smd = ds.smalldata(batch_size=1, callbacks=[callback_wrapper])

    # # EPICS PVs 
    # pv_status = epics.PV('TMO:VARS:TTZF_sStatus')
    # pv_post1 = epics.PV('TMO:VARS:TTZF_sPost1')
    # pv_post2 = epics.PV('TMO:VARS:TTZF_sPost2')

    for exp_run in ds.runs():
        print(f'stepping into experiment on rank {rank}/{size}')

        det_rollcall = DAQ_detector_checking(
            det_rollcall, exp_run
        )  # function that builds the detector attributes to read in the data

        if ("mrco_hsd","raw","padded") in det_rollcall.keys():
            baseline = float(exp_run.Detector('mrco_hsd').raw._seg_configs()[0].config.user.fex.corr.baseline)
            hsd_hf_analyzers = partial(FEXpad_peaks2hits,find_peaks_kwargs = cnfg.hf_cnfg,baseline=baseline,flip_polarity = False,fex_scale=16, return_ToF = False)
        elif("mrco_hsd","raw","waveforms") in det_rollcall.keys():
            baseline = 2048.0
            hsd_hf_analyzers = partial(FEXpad_peaks2hits,find_peaks_kwargs = cnfg.hf_cnfg,baseline=baseline,flip_polarity = False,fex_scale=1, return_ToF = False)
        else:
            print('bad hsd-detector selected for hit finding')
            sys.exit()
        
        evt_processor = EventProcessor(
            atm_analyzer,
            hsd_hf_analyzers,
            hsd_chans = cnfg.hsd_slct,
            hf_cnfg=cnfg.hf_cnfg,
            tmo_dest=cnfg.tmo_dest,
            perform_ATM_q = cnfg.perform_ATM_q,
            perform_hf_q = cnfg.perform_hf_q,
            duck_seq = cnfg.duck_seq,
            goose_seq = cnfg.goose_seq,
            perform_fzp_cc_q=cnfg.perform_fzp_cc_q
        )

        try:
            motor = list(exp_run.scaninfo.items())[2][0][0]
            scan_val = exp_run.Detector(motor)
            print(f"Motor scan: {motor}")


        except Exception as e:
            print(e)
            scan_val = create_dummy_function(0)
            print("No scan motor detected")

        scan_counts = np.zeros(len(binedges)-1,dtype=int)
        scan_spectra = np.zeros((len(binedges)-1,59_400,len(cnfg.hsd_slct)),dtype=int)

        build_tic,build_time, build_evts = time.time(),0,0
        
        readin_tic,readin_time,readin_evts = time.time(),0, 0

        process_tic,process_time,process_evts = time.time(), 0,0

        callback_tic,callback_time,callback_evts = time.time(),0,0
        
        nevt_accum=0

        # preconfiguration for accumulated data...

        # ... for the non-HSD data

        # ... ... for data that will always be accumulated
        data_to_accum = ['gmd_energy','xgmd_energy','rank']
        
        data_to_accum_edges = {'gmd_energy': cnfg.gmd_edges,
                              'xgmd_energy':cnfg.xgmd_edges,
                              'rank':[0,size+1,1]}

        
        # ... ... for the data associated with atm scan
        if cnfg.perform_ATM_q:
            data_to_accum_edges.update({
                'atm_epos': cnfg.atm_epos_edges,
                'atm_eheight': cnfg.atm_eheight_edges,
                'atm_esnr': cnfg.atm_esnr_edges
            })

            [data_to_accum.append(atm_str) for atm_str in ['atm_epos','atm_eheight','atm_esnr']]


        # dictionary for the non-hsd data
        smd_dict_accum = {str+'_data': accum_data(np.arange(*data_to_accum_edges[str])) for str in data_to_accum}

        # ... ... for the data associated with a scan        
        if binedges is not None:
            data_to_accum.append('scan_val')
            data_to_accum_edges.update({'scan_val': binedges})
            smd_dict_accum.update({'scan_val_data': accum_data(binedges)})


        # ... for the hsd-data (want to have entries for each hsd channel ...)
        data_to_accum_hsd = ['hits_per_shot','hsd_fex_max','var_hsd_hf_heights']   # data dictionary keys to accumulate...

        data_to_accum_hsd_edges = {'hits_per_shot':cnfg.hits_per_shot_edges,  # ... and their corresponding bins
                                'hsd_fex_max':cnfg.hsd_fex_max_edges,
                                'var_hsd_hf_heights':cnfg.hsd_hf_heights_edges}
        
        smd_dict_accum_hsd = {str+'_data': {
            chan: accum_data(np.arange(*data_to_accum_hsd_edges[str])) for chan in cnfg.hsd_slct
            } for str in data_to_accum_hsd}
        
        #... ... preallocation for duck and goose sequencing
        xgmd_duck_goose = {'duck': 0, 'goose': 0, 'none':0}
        evt_num_duck_goose = {'duck':0, 'goose': 0,'none':0}
        etof_accum_duck_goose = {evt_str : {chan: accum_data(np.arange(*cnfg.etof_edges)) for chan in cnfg.hsd_slct} for evt_str in ['duck','goose','none']}
        atm_snr_duck_goose = {evt_str :  accum_data(np.arange(*cnfg.atm_esnr_edges)) for evt_str in ['duck','goose','none']}


        # preallocation of fzp
        fzp_spec = np.zeros(2048)

    # going into the event building 
        for nevt, evt in enumerate(exp_run.events()):

            try:
                                
                build_time += (time.time() - build_tic)
                build_evts +=1
                if cnfg.rate_readback and build_evts%1000==0:    
                    print(f"build time = {int((10**3*(build_time/build_evts)))} ms rank {rank} ~")
                
                readin_tic = time.time()

                skip_q = False

                data = (
                    {}
                )  # preallocate dictionary that contains the single shot data that will get sent to 'event_processor' for further analysis and then 'event_handler' for plotting
                

                # Read the data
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
                    
                    readin_time +=0
                    readin_evts +=0

                    build_tic = time.time()
                    if cnfg.det_fail_readback:print(f'rank {rank} skipping shot {nevt}')
                    continue  # skip this shot


                readin_time += (time.time() - readin_tic)
                readin_evts +=1
                if cnfg.rate_readback and readin_evts%1000==0:    
                    print(f"read in time = {int((10**6*(readin_time/readin_evts)))} us ~ rank {rank} ")

                nevt_accum+=1

                
                ## PROCESSING DATA
                process_tic = time.time()
                data = evt_processor.process_smd_dict(data)
                # ... adding other stuff to the smd_dict
                data.update(
                    {
                        'nevt': nevt,
                        'nevt_accum': nevt_accum,
                        'timestamp': evt.timestamp,
                        'scan_val' : scan_val(evt),
                        'rank': rank
                    }
                )   

                ## ACCUMULATING DATA

                #... accumulate the scan value
                

                # ... accumulation of non-hsd data      
                [smd_dict_accum[data_str+'_data'].accumulate_data(data[data_str]) for data_str in data_to_accum] 
                
        
                # ... accumulation of hsd data, need to loop through the channels...
                if cnfg.perform_hf_q:

                    # ... gather hits per shot data
                    [smd_dict_accum_hsd['hits_per_shot_data'][chan].accumulate_data(len(times)) for chan,times in data['var_hsd_hf_times'].items()]

                    # ... gather data associated with hit finding ...
                    for key_str in ['hsd_fex_max','var_hsd_hf_heights']:                
                        for chan,vals in data[key_str].items():
                            smd_dict_accum_hsd[key_str+'_data'][chan].accumulate_data(vals)

                    
                    # ... accumulating spectra on the duck/goose event sequencing

                    if data['duck_q']:
                        evr_name = 'duck'
                    elif data['goose_q']:
                        evr_name = 'goose'
                    else:
                        evr_name = 'none'
                        
                    xgmd_duck_goose[evr_name]+=data['xgmd_energy']
                    evt_num_duck_goose[evr_name]+=1
                    [etof_accum_duck_goose[evr_name][chan].accumulate_data(times) for chan,times in data['var_hsd_hf_times'].items()]
                    [atm_snr_duck_goose[evr_name].accumulate_data(data['atm_esnr'])]

                fzp_spec+= data['fzp']

                scan_indx = np.digitize(data['scan_val'],binedges)-1
                if 0<=scan_indx<len(scan_counts):
                    scan_counts[scan_indx]+=1
                    for chan_i,chan in enumerate(cnfg.hsd_slct):
                        for t in data['var_hsd_hf_times_'+str(chan)]:
                            if 0<=t<59_400:
                                scan_spectra[scan_indx,t,chan_i] += 1
                else:
                    print(f" scan index {scan_indx} out of bounds for scan val {data['scan_val']} rank {rank} ~")



                process_time += (time.time() - process_tic)
                process_evts +=1
                if cnfg.rate_readback and process_evts%1000==0:    
                    print(f"process time = {int((10**6*(process_time/process_evts)))} us rank {rank} ~ ")


                ## CALLBACK DATA
                if nevt%cnfg.callback_rate==0:
                    data['scan_counts'] = scan_counts
                    data['scan_spectra'] = scan_spectra


                    data.update({

                        'gmd_spec' : smd_dict_accum['gmd_energy_data'].bin_data(),

                        'xgmd_spec' : smd_dict_accum['xgmd_energy_data'].bin_data(),
                        
                        'gmd_xgmd_spec' : smd_dict_accum['xgmd_energy_data'].bin_data(
                            data=smd_dict_accum['gmd_energy_data'].return_data(),
                            bins=smd_dict_accum['gmd_energy_data'].return_bins()),

                        'rank_spec' : smd_dict_accum['rank_data'].bin_data(),

                        'fzp_spec' : fzp_spec
                    })



                    data.update({'scan_val_spec': smd_dict_accum['scan_val_data'].bin_data()})


                    if cnfg.perform_ATM_q:

                        # single spectrum
                        [data.update({key_str+'_spec': smd_dict_accum[key_str+'_data'].bin_data()}) for key_str in ['atm_esnr','atm_eheight','atm_epos']]
                        
                        # spectrum correlatex with xgmd
                        data.update({

                        'atm_snr_xgmd_spec' : smd_dict_accum['atm_esnr_data'].bin_data(
                            data=smd_dict_accum['xgmd_energy_data'].return_data(),
                            bins=smd_dict_accum['xgmd_energy_data'].return_bins()),

                        'atm_eheight_xgmd_spec' : smd_dict_accum['atm_eheight_data'].bin_data(
                            data=smd_dict_accum['xgmd_energy_data'].return_data(),
                            bins=smd_dict_accum['xgmd_energy_data'].return_bins()),

                        })


                    if cnfg.perform_hf_q:

                        # single spectrum
                        for key_str in ['hits_per_shot','hsd_fex_max','var_hsd_hf_heights']:
                            data[key_str+'_spec'] = OrderedDict({key_chan: entry_chan.bin_data() for key_chan,entry_chan in smd_dict_accum_hsd[key_str + '_data'].items()}.items())

                        # spectrum correlated with something ...
                        hsd_hf,hsd_hits_per_shot_xgmd  ={},{}
                        
                        for (key,hf_times),hf_heights in zip(data["var_hsd_hf_times"].items(),data["var_hsd_hf_heights"].values()):
                            hsd_hf[key] = {"times": hf_times, 0: hf_heights}

                        for key_chan,entry_chan in smd_dict_accum_hsd['hits_per_shot_data'].items():
                            
                            hsd_hits_per_shot_xgmd[key_chan] = entry_chan.bin_data(
                                data=smd_dict_accum['xgmd_energy_data'].return_data(),
                                bins=smd_dict_accum['xgmd_energy_data'].return_bins())
                            
                        data.update({
                            "hsd_hf_hits_per_shot_xgmd":OrderedDict(hsd_hits_per_shot_xgmd.items()),
                            "hsd_hf": OrderedDict(sorted(hsd_hf.items())),
                            }) 

                        # spectrum sorted into the duck and goose shots ...

                        data.update({
                            'xgmd_duck_goose':    {evt_str: xgmd_duck_goose[evt_str]    for evt_str in ['duck','goose']},
                            'evt_num_duck_goose': {evt_str: evt_num_duck_goose[evt_str] for evt_str in ['duck','goose']},
                            'evr_duck_goose' : {evt_str: atm_snr_duck_goose[evt_str] for evt_str in ['duck','goose']}
                        })


                        duck_goose_spec_dummy = {}
                        for evt_str,evt_data in etof_accum_duck_goose.items():
                            duck_goose_spec_dummy[evt_str] = {}
                            for chan, accum_data in evt_data.items():
                                duck_goose_spec_dummy[evt_str][chan] = accum_data.bin_data()
                        data['etof_duck_goose_spec'] = OrderedDict(sorted(duck_goose_spec_dummy.items()))

                        atmsnr_duck_goose_spec_dummy = {}
                        for evt_str,evt_data in atm_snr_duck_goose.items():
                            atmsnr_duck_goose_spec_dummy[evt_str] = evt_data.bin_data()
                        data['atmsnr_duck_goose_spec'] = atmsnr_duck_goose_spec_dummy

                        for i in range(len(binedges)-1):
                            flag = (binedges[i]<=data['scan_val']) & (data['scan_val']<binedges[i+1])
                            indx = list(np.where(flag)[0])
                            # ragged_list = hit_list_slicer(accum_data[],hit_len,strt_indx, indx)

                        



                    # clear the data after binning ...

                    fzp_spec = np.zeros(2048)
                    scan_counts = np.zeros(len(binedges)-1,dtype=int)
                    scan_spectra = np.zeros((len(binedges)-1,59_400,len(cnfg.hsd_slct)),dtype=int)

                    # ... non-hsd data
                    for key,entry in smd_dict_accum.items():
                        entry.clear_data()

                    # ... non-hsd data (need to loop through channels)
                    if cnfg.perform_hf_q:

                        for evt_str,evt_data in etof_accum_duck_goose.items():
                            for chan, accum_data in evt_data.items():
                                accum_data.clear_data()

                        for key,entry in smd_dict_accum_hsd.items():
                            for key_chan,entry_chan in entry.items():
                                entry_chan.clear_data()

                        for evr_name in ['duck','goose']:
                            xgmd_duck_goose[evr_name]=0
                            evt_num_duck_goose[evr_name]=0

                        

                    callback_tic = time.time()

                    smd.event(evt, **data)

                    callback_time += (time.time()-callback_tic)
                    callback_evts +=1
                    if cnfg.rate_readback:                    
                        print(f" callback time = {int((10**6*(callback_time/callback_evts)))} us rank {rank} ~")

                build_tic = time.time()

            except Exception as e:

                print(e)
                sys.exit()
    toc = time.time()

    print(f"rank {rank} time with events and {size} cores: {toc-tic}")
