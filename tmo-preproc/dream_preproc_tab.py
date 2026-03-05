import numpy as np
import psana as ps
import sys
import os
os.environ['PS_SRV_NODES'] = '5'
os.environ['PS_EB_NODES'] = '12'
import argparse
import time
# sys.path.append('/sdf/home/i/isele/shared/utils') # Load FZP com finder
# import fzp_ana

from mpi4py import MPI
comm = MPI.COMM_WORLD
rank = comm.Get_rank()
size = comm.Get_size()

mode = os.environ.get('PS_PARALLEL', 'mpi')
if rank==0: print("mode: ", mode)

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
from tmo_utils.tmo_analyzers import ATMAnalyzer, FZPAnalyzer
from tmo_utils.atm_utils import accumulate_init_bg
from tmo_utils.utils import fix_wf_baseline
from tmo_utils.tmo_ana_tools import fzp_analyze_v2
from tmo_utils import tmo_ana_tools

def tripico(xArray):
    xFirstSlice = []
    xSecondSlice = []
    xThirdSlice = []
    start2 = 1
    start3 = 2
    for i in xArray:
        for j in xArray[start2:]:
            for k in xArray[start3:]:
                xFirstSlice.append(i)
                xSecondSlice.append(j)
                xThirdSlice.append(k)
            start3 = start3+1
        start2 = start2 + 1 
    return np.array(xFirstSlice), np.array(xSecondSlice), np.array(xThirdSlice)

if rank == 0:
    print('Size: {0}'.format(size))
    print('{0} loading data'.format(rank))
else:
    print('{0} loading data'.format(rank))

from scipy.signal import find_peaks

parser = argparse.ArgumentParser(description='Preprocessing Tabulation Application')
parser.add_argument('-r', '--run', type=int, required=True, help='Run number')
parser.add_argument('-w', '--save_waveform', action='store_true', help="Flag to save full waveforms.", default=False)
ARGS = parser.parse_args()

exp = 'tmo101347725' # changeme
version = 'v1' # changeme
preprocessed_folder = '/sdf/data/lcls/ds/tmo/{}/scratch/preproc/{}/'.format(exp, version) 
filename = preprocessed_folder+'run{}_{}_pad_test.h5'.format(ARGS.run, version)
# ds instantiation migrated to right before the event loop, to accommodate ATM bg initialization


if int(exp[-2:])>=25:
    atm_name = "atm_piranha_ip1"
    fzp_name = "fzp_piranha"
else:
    atm_name = "tmo_atmpiranha" 
    fzp_name = "tmo_fzppiranha"



tmo_dest = 4
Nfound = 0
Nbad = 0
times = None




update = 50 # Print update (per core)
default_val = -9999.0

HSD_TS = np.arange(0,59400) * 1.6826923076923078e-10

##########################################
Nfound = 0
Nbad = 0
times = None
# #####################################################
print('making data source: rank',rank)
ds = ps.DataSource(exp=exp, run=ARGS.run)#,live=False,dir=f"/sdf/data/lcls/drpsrcf/ffb/tmo/{exp}/xtc")
print('making small data: rank',rank)
smd = ds.smalldata(filename=filename, batch_size=100)

for run in ds.runs():

    
    for keys in run.detinfo.keys():
        print('detinfo key:', keys)

    # detectors - epics defined below
    timing = run.Detector("timing")


    record_lmcp = True
    try:
        lmcp = run.Detector('dream_hsd_lmcp')
    except:
        record_lmcp = False

    record_lu = False
    try:
        lu = run.Detector('dream_hsd_lu')
    except:
        record_lu = False

    record_lv = False
    try:
        lv = run.Detector('dream_hsd_lv')
    except:
        record_lv = False

    record_lw = False
    try:
        lw = run.Detector('dream_hsd_lw')
    except:
        record_lw = False

    # print('itof bool:', record_itof)

    record_xgmd = True
    try:
        xgmd = run.Detector("xgmd")
    except:
        record_xgmd = False

    record_gmd = True
    try:
        gmd = run.Detector("gmd")
    except:
        record_gmd = False

    record_scan = True
    try:
        scaninfo = list(run.scaninfo.items())
        if len(scaninfo) < 3:
            record_scan = False
        else:
            scan_vars = {}
            for i in np.arange(2, len(scaninfo)):
                motor = list(run.scaninfo.items())[i][0][0]
                scan_vars[motor] = run.Detector(motor)
    except:
        record_scan = False

    # print('Recording scan: ', record_scan)
    
    for nevent, event in enumerate(run.events()):

        if nevent%1000==0: print("nevent: {}, {}".format(nevent, time.time()))

        data = {}
        
        # data = {'epics_'+epic_str: epic_det(event) for epic_str, epic_det in zip(epics_strs, epics_detectors)}
        
        if record_lmcp:
            # lmcp_waveform = lmcp.raw.padded(event)
            FEX_peaks = lmcp.raw.peaks(event)
            if FEX_peaks is not None:
                tpk = tmo_ana_tools.FEX_peaks2hits(FEX_peaks, 0, height=50, prominence=50, baseline=16384.0, ret_heights=False,flip_polarity = True)
                data['var_lmcp_pk'] = np.array(tpk)
                if len(tpk)>3:
                    t1,t2,t3 = tripico(np.array(tpk))
                    data['var_t1'] = t1
                    data['var_t2'] = t2
                    data['var_t3'] = t3
                    
            else:
                print('bad lmcp event:', nevent)
                Nbad +=1
                continue
        
            if record_xgmd:
                xgmd_data = xgmd.raw.milliJoulesPerPulse(event)
                if xgmd_data is None:
                    print('broken xgmd')
                    Nbad +=1
                    continue
                else:
                    data['xgmd'] = xgmd_data
            
            if record_gmd:
                gmd_data = gmd.raw.milliJoulesPerPulse(event)
                if gmd_data is None:
                    print('broken gmd')
                    Nbad +=1
                    continue
                else:
                    data['gmd'] = gmd_data
                    

        evrs = timing.raw.eventcodes(event)
        if evrs is None:
            print("Bad EVRs: %d" % nevent)
            Nbad += 1
            continue
        evrs = np.array(evrs)
        if evrs.dtype == int:
            data['evrs'] = evrs.copy()
        else:
            print("Bad EVRs: %d" % nevent)
            Nbad += 1
            continue

        dest = timing.raw.destination(event)
        if dest is None:
            print("Bad dest: %d" % nevent)
            Nbad += 1
            continue
        data['destination'] = dest
                
        if nevent%update==0: print(f"Rank: {rank}  Event number: {nevent}")

        bad = False
        if bad:
            continue
        if record_scan:
            for key in scan_vars.keys():
                data[key] = scan_vars[key](event)
        
        valid_data = True
        for key, val in data.items():
            if key=='gmd' or key=='xgmd': continue # Skip GMD for this shift
            if (type(val) not in [int, float]) and (not hasattr(val, 'dtype')):
                print("Bad data:", key)
                valid_data = False
                break

        t1 = time.time()
            
        if valid_data:
            smd.event(event, **data)
            Nfound += 1
        else:
            print("Bad data, skipping event: %d" % nevent)
            Nbad += 1
            continue
if smd.summary:
    Nbad = smd.sum(Nbad)
    Nfound = smd.sum(Nfound)
    summary_info = {} # a nested dictionary that will be flattened within smd.save_summary 
    # if record_scan: 
    smd.save_summary(summary_info, Nfound=Nfound, Nbad=Nbad, 
                     )
    
smd.done()
