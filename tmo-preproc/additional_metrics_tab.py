import sys
import os
import importlib
import argparse

import numpy as np
import psana as ps

from mpi4py import MPI

gen_cnfg = importlib.import_module('configs.general_config')

sys.path.append(gen_cnfg.folder_path)
from tmo_utils.tmo_analyzers import EventProcessor

os.environ['PS_SRV_NODES'] = str(gen_cnfg.PS_SRV_NODES)
os.environ['PS_EB_NODES'] = str(gen_cnfg.PS_EB_NODES)

comm = MPI.COMM_WORLD
rank = comm.Get_rank()
size = comm.Get_size()

mode = os.environ.get('PS_PARALLEL', 'mpi')
if rank==0: print("mode: ", mode)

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

if rank == 0:
    print(f'Writing general config file:\n----------')
    with open(gen_cnfg.__file__, 'r') as f:
        gen_cnfg_txt = f.read()
        print(gen_cnfg_txt)
    print(f'----------\nFinish writing general config file\n')
else:
    with open(gen_cnfg.__file__, 'r') as f:
        gen_cnfg_txt = f.read()

exp = gen_cnfg.EXPNAME # changeme
out_folder = f'/sdf/data/lcls/ds/tmo/{exp}/scratch/additional_metrics/'

if int(exp[-2:]) >= 25:
    fzp_det_name = 'fzp_piranha'
else:
    fzp_det_name = 'tmo_fzppiranha' 

if os.path.isdir(out_folder):
    if rank==0:
        print('preprocessed_folder exists: ', out_folder)

else:
    if rank==0:
        print('preprocessed_folder does not exist, creating: ', out_folder)

    os.makedirs(out_folder)

filename = out_folder+f'run{ARGS.run}.h5'

if gen_cnfg.xleap:
    FZProi = gen_cnfg.FZP_roi
    fzpaxis = np.arange(FZProi[0], FZProi[1]+1)
    mean_edges = (fzpaxis[:-1] + fzpaxis[1:])/2
    mean_edges = np.concatenate([np.array([mean_edges[0]-1]), mean_edges, np.array([mean_edges[-1]+1])])
    stdev_edges = np.arange(-0.5, 151,1)
    r2_edges = np.arange(-0.02,1.02,0.02)
    means = np.zeros(mean_edges.shape[0]-1)
    stdevs = np.zeros(stdev_edges.shape[0]-1)
    r2s = np.zeros(r2_edges.shape[0]-1)

if gen_cnfg.laser:
    laser_edges_0 = np.arange(gen_cnfg.laser_roi_0[0], gen_cnfg.laser_roi_0[1]+gen_cnfg.laser_roi_0[2], gen_cnfg.laser_roi_0[2])
    laser_edges_2 = np.arange(gen_cnfg.laser_roi_2[0], gen_cnfg.laser_roi_2[1]+gen_cnfg.laser_roi_2[2], gen_cnfg.laser_roi_2[2])
    laser_intensity_0 = np.zeros(laser_edges_0.shape[0]-1)
    laser_intensity_2 = np.zeros(laser_edges_2.shape[0]-1)


print('making data source: rank',rank)
if gen_cnfg.live_mode:
    print('live mode activated')
    ds = ps.DataSource(exp=exp, run=ARGS.run,live=True,dir=f"/sdf/data/lcls/drpsrcf/ffb/tmo/{exp}/xtc",**gen_cnfg.PSDSkwargs)
else:
    print('reading from offline mode')
    ds = ps.DataSource(exp=exp, run=ARGS.run,**gen_cnfg.PSDSkwargs)
print('making small data: rank',rank)
smd = ds.smalldata(filename=filename, batch_size=1000)

for run in ds.runs():
    try: 
        evt_processor = EventProcessor(
            None,
            None,
            None,
            None,
            tmo_dest=4,
            perform_ATM_q=False,
            perform_hf_q=False,
            duck_seq=gen_cnfg.duck_seq,
            goose_seq = gen_cnfg.goose_seq,
            perform_fzp_cc_q=False#True
        )
    except:
        print('evt_processor not seen on rank',rank)

    print(f'stepping into experiment on rank {rank}/{size}')

    #fzpr = run.Detector(fzp_det_name)
    evr = run.Detector("timing")
    gmdr = run.Detector("gmd")
    xgmdr = run.Detector("xgmd")

    for nev, evt in enumerate(run.events()):
        gmd = gmdr.raw.milliJoulesPerPulse(evt)

        if gmd is None:
            print("Bad GMD: %d" % nev)
            continue

        xgmd = xgmdr.raw.milliJoulesPerPulse(evt)

        if xgmd is None:
            print("Bad XGMD: %d" % nev)
            continue
        
        #fzpspec = fzpr.raw.raw(evt)

        #if fzpspec is None:
        #    print('Bad FZP: %d' % nev)
        #    continue
        
        dest = evr.raw.destination(evt)

        if dest is None:
            print('Bad Destination: %d' % nev)
            continue

        evt_codes = evr.raw.eventcodes(evt)

        evt_data = {#'fzp': fzpspec,
                    'gmd_energy': gmd,
                    'xgmd_energy': xgmd,
                    'dest': dest,
                    'evr': evt_codes}

        evt_data = evt_processor.process_smd_dict(evt_data)

        if gen_cnfg.xleap:
            fzp = evt_data['fzp']
            pxs = np.arange(2048)
            msk = fzp > np.max(fzp)*0.1
            pxs_msk = pxs[msk]
            mskd_fzp = fzp[msk]
            mskd_sum = np.sum(mskd_fzp)
            fzp_sum = np.sum(fzp)
            mean = np.average(pxs[msk], weights=mskd_fzp)
            stdev = np.sqrt(np.sum(mskd_fzp*(pxs_msk/mskd_sum-mean)**2)/(2048-1)/mskd_sum)

            A = fzp_sum/np.sqrt(2*np.pi*stdev**2)
            gauss = A*np.exp(-1*(pxs-mean)**2/2/stdev**2)

            SSresid = np.sum((fzp-gauss)**2)
            SStot = np.sum((fzp-fzp_sum)**2)

            r2 = 1-SSresid/SStot

            means[np.digitize(mean, mean_edges)-1] += 1
            stdevs[np.digitize(stdev, stdev_edges)-1] += 1
            r2s[np.digitize(r2, r2_edges)-1] += 1

        if gen_cnfg.laser:
            if gen_cnfg.endstation == 'dream':
                wav8 = run.Detector('laser_wav8_ip2')
            else:
                wav8 = run.Detector('laser_wav8_ip1')

            wav8_wf_2 = wav8.raw.raw_all(evt)[2]
            wav8_wf_0 = wav8.raw.raw_all(evt)[0]
            laser_intensity_0_temp = np.max(wav8_wf_0) - np.min(wav8_wf_0)
            laser_intensity_2_temp = np.max(wav8_wf_2) - np.min(wav8_wf_2)
            laser_intensity_0[np.digitize(laser_intensity_0_temp, laser_edges_0)-1] += 1
            laser_intensity_2[np.digitize(laser_intensity_2_temp, laser_edges_2)-1] += 1

if smd.summary:
    print('Creating Summary')
    summary_info = {}
    if gen_cnfg.xleap:
        summary_info['means'] = smd.sum(means)
        summary_info['stdevs'] = smd.sum(stdevs)
        summary_info['r2s'] = smd.sum(r2s)
        summary_info['mean_edges'] = mean_edges
        summary_info['stdev_edges'] = stdev_edges
        summary_info['r2s_edges'] = r2_edges
    if gen_cnfg.laser:
        summary_info['laser_intensity_0'] = smd.sum(laser_intensity_0)
        summary_info['laser_intensity_2'] = smd.sum(laser_intensity_2)
        summary_info['laser_edges_0'] = laser_edges_0
        summary_info['laser_edges_2'] = laser_edges_2
    summary_info['gen_cnfg'] = np.array(gen_cnfg_txt.encode('utf-8'), dtype='S')
    smd.save_summary(summary_info)

smd.done()



