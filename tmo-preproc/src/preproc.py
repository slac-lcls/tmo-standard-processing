import numpy as np
import psana as ps
import sys
import os
os.environ['PS_SRV_NODES'] = '1' #added for SLURM

# test

from mpi4py import MPI
comm = MPI.COMM_WORLD
rank = comm.Get_rank()
size = comm.Get_size()

from scipy.ndimage.filters import gaussian_filter
from scipy.signal import medfilt

exp = 'tmoly7220' # changeme
run_number = int(sys.argv[1])
preprocessed_folder = '/reg/d/psdm/tmo/%s/scratch/preproc/v5/' % exp #changeme
filename = preprocessed_folder+'run%d.h5' % run_number #changeme

# if (os.path.isfile(filename) or os.path.isfile(filename.split('.')[0]+'_part0.h5')):
#     raise ValueError('h5 files for run %d already exist! check folder: %s'%(run_number, preprocessed_folder))
#     #not sure which one to check for so check for both

ds = ps.DataSource(exp=exp, run=run_number)
smd = ds.smalldata(filename=filename)

update = 50 # Print update (per core)
default_val = -9999.0

######### MBES preproc settings ##########
MBESslice_t1_inner, MBESslice_t2_inner = 6, 7 #upper and lower bounds in us
MBESslice_t1_outer, MBESslice_t2_outer = 0.2, 1.2 #upper and lower bounds in us

chan_inner = 3
chan_outer = 5

ts1 = None # for scipy peak finding


########## FZP preproc settings ########
roi_fzp = (418,442) # ROI, in pix, for MFL FZP spectrometer
im_fzp_dark = np.loadtxt('/reg/d/psdm/tmo/tmoly7220/results/Greg/dark_opal.txt').astype(np.float32)

############ hit finder settings ###############

maxhits=1000 # for number of electron hits

############ deconvolution peak finder #########

sys.path.append('/reg/neh/home/tdd14/TMO/MBES/')
from FFT_peakfinder_v2 import peakfindFFT, fix_wf_baseline

raw_resp_inner=np.load('/reg/neh/home/tdd14/TMO/MBES/raw_resp_inner.npy')

hf_fft_threshold_inner = 5.5
hf_fft_raw_resp_inner = raw_resp_inner
hf_fft_deadtime_inner = 5
hf_fft_nskip_inner=20
hf_scp_height_inner = 15

hf_fft_threshold_outer = 3.7
hf_fft_raw_resp_outer = raw_resp_inner
hf_fft_deadtime_outer = 25
hf_fft_nskip_outer = 20
hf_scp_height_outer = 50

####### scipy hit finder #################
from scipy.signal import find_peaks

hf_scp_prominence_inner = 22
hf_scp_prominence_outer = 30

#########################################################################

Nfound = np.array([0])
Nbad = np.array([0])
times = None
roi_fzp = slice( min(roi_fzp[0], roi_fzp[1]), max(roi_fzp[0], roi_fzp[1]) ) 

# #####################################################
for run in ds.runs():
    
    # detectors - epics defined below
    for det_i in run.detinfo:
        print(det_i[0])
        exec("%s = run.Detector('%s')" % (det_i[0], det_i[0]))
    
    if hasattr(run, 'epicsinfo'):
        epics_strs = [item[0] for item in run.epicsinfo.keys()][1:] # first one is weird
        epics_detectors = [run.Detector(item) for item in epics_strs]

    for nevent, event in enumerate(run.events()):
        
        if nevent%update==0: print("Event number: %d, Valid shots: %d" % (nevent, Nfound))
            
        data = {'epics_'+epic_str: epic_det(event) for epic_str, epic_det in zip(epics_strs, epics_detectors)}
        
        if any(type(val) not in [int, float] for val in data.values()):
            print("Bad EPICS: %d" % nevent)
            Nbad += 1
            continue
        hsd_data = hsd.raw.waveforms(event)
        if hsd_data is None:
            print("Bad HSD: %d" % nevent)
            Nbad += 1
            continue
        im_fzp = tmo_fzpopal.raw.image(event)
        if im_fzp is None:
            print("Bad FZP: %d" % nevent)
            Nbad += 1
            continue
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
        
        bad = False
        for (detname, method), attribs in run.detinfo.items():
            if bad: break
            if (detname not in ['timing', 'hsd', 'epicsinfo', 'xtcav']) and not (detname=='tmo_fzpopal' and method=='raw'): #xtcav added 20210510
                for attrib in attribs:
                    val = getattr(getattr(locals()[detname], method), attrib)(event)
                    if val is None:
                        if detname in ['ebeam', 'gmd', 'xgmd'] and evrs[161]: # BYKIK gives None for these, but we still want to process the shots
                            val = default_val
                        else:
                            bad = True
                            print("Bad %s: %d" % (detname, nevent))
                            Nbad += 1
                            break
                    data[detname+'_'+attrib] = val
        if bad:
            continue
        
        # get MBES waveform data
        if times is None:
            times = hsd_data[chan_inner]['times'] * 1e6 # times will be same for all  channels
            MBESslice_i1_inner, MBESslice_i2_inner = np.argmin(abs(MBESslice_t1_inner-times)), np.argmin(abs(MBESslice_t2_inner-times))
            MBESslice_i1_outer, MBESslice_i2_outer = np.argmin(abs(MBESslice_t1_outer-times)), np.argmin(abs(MBESslice_t2_outer-times))
        
        wf_MBES_inner = hsd_data[chan_inner][0].astype('float')
        wf_MBES_inner = fix_wf_baseline(wf_MBES_inner)
            
        wf_MBES_outer = hsd_data[chan_outer][0].astype('float')
        wf_MBES_outer = fix_wf_baseline(wf_MBES_outer)
            
        data['MBES_wf_inner'] = wf_MBES_inner[MBESslice_i1_inner: MBESslice_i2_inner+1].copy()
        data['MBES_wf_outer'] = wf_MBES_outer[MBESslice_i1_outer: MBESslice_i2_outer+1].copy()

        # now run hit finder on MBES waveform - inner anode
        tpk_inner, Ipk_inner = peakfindFFT(wf_MBES_inner, threshold=hf_fft_threshold_inner, raw_resp=hf_fft_raw_resp_inner, deadtime=hf_fft_deadtime_inner, nskip=hf_fft_nskip_inner)[:,1].astype(int), np.zeros(maxhits)
        tpk_inner = tpk_inner[tpk_inner<len(times)]
        if len(tpk_inner)>maxhits:
            print('Warning! Number of peaks on inner anode (%i) exceeds \'maxhits\' (%i)' % (len(tpk_inner), maxhits))
            data['pks_MBES_inner_t_fft'] = times[tpk_inner[:maxhits]].copy() # in us
        else:
            tpk_inner_times = np.ones(maxhits) * default_val
            if len(tpk_inner)>0:
                tpk_inner_times[:len(tpk_inner)] = times[tpk_inner]
                data['pks_MBES_inner_t_fft'] = tpk_inner_times.copy() #in us
            
        data['pks_MBES_inner_I_fft'] = Ipk_inner.copy()
        
        ######### scipy find peaks algorithm, from Xiang - inner anode #######
        
        #wf_mcp1_inner = -hsd_data[chan_inner][0].astype(float)

        pks1_inner,prop1_inner = find_peaks(wf_MBES_inner, prominence = hf_scp_prominence_inner, height=hf_scp_height_inner)
        npks1_inner = min(len(pks1_inner),maxhits)
        tpks1_inner = np.ones(maxhits) * default_val
        hpks1_inner = np.ones(maxhits) * default_val
        if npks1_inner>0:
            tpks1_inner[:npks1_inner]  = times[pks1_inner][:npks1_inner] 
            hpks1_inner[:npks1_inner]  = prop1_inner['prominences'][:npks1_inner] 
            
        data['pks_MBES_inner_n_scp'] = npks1_inner
        data['pks_MBES_inner_t_scp'] = tpks1_inner
        data['pks_MBES_inner_h_scp'] = hpks1_inner
        
        #########################################################
        
        
        # now run hit finder on MBES waveform - outer anode
        tpk_outer, Ipk_outer = peakfindFFT(wf_MBES_outer, threshold=hf_fft_threshold_outer, raw_resp=hf_fft_raw_resp_outer, deadtime=hf_fft_deadtime_outer, nskip=hf_fft_nskip_outer)[:,1].astype(int), np.zeros(maxhits)
        tpk_outer = tpk_outer[tpk_outer<len(times)]
        if len(tpk_outer)>maxhits:
            print('Warning! Number of peaks on outer anode (%i) exceeds \'maxhits\' (%i)' % (len(tpk_outer), maxhits))
            data['pks_MBES_outer_t_fft'] = times[tpk_outer[:maxhits]].copy() # in us
        else:
            tpk_outer_times = np.ones(maxhits) * default_val
            if len(tpk_outer)>0:
                tpk_outer_times[:len(tpk_outer)] = times[tpk_outer]
                data['pks_MBES_outer_t_fft'] = tpk_outer_times.copy() #in us
            
        data['pks_MBES_outer_I_fft'] = Ipk_outer.copy()
        
        ######### scipy find peaks algorithm, from Xiang - outer anode #######
        
        wf_mcp1_outer = -hsd_data[chan_outer][0].astype(float)

        pks1_outer,prop1_outer = find_peaks(wf_MBES_outer, prominence = hf_scp_prominence_outer, height=hf_scp_height_outer)
        npks1_outer = min(len(pks1_outer),maxhits)
        tpks1_outer = np.ones(maxhits) * default_val
        hpks1_outer = np.ones(maxhits) * default_val
        if npks1_outer>0:
            tpks1_outer[:npks1_outer]  = times[pks1_outer][:npks1_outer] 
            hpks1_outer[:npks1_outer]  = prop1_outer['prominences'][:npks1_outer] 
            
        data['pks_MBES_outer_n_scp'] = npks1_outer
        data['pks_MBES_outer_t_scp'] = tpks1_outer
        data['pks_MBES_outer_h_scp'] = hpks1_outer
        
        #########################################################
    
        # FZP spectrum 
        data['fzp'] = im_fzp[roi_fzp, :].mean(0)
        
        im_fzp = im_fzp[roi_fzp, :] - im_fzp_dark[roi_fzp, :]
        im_fzp = medfilt(im_fzp, kernel_size = 5)
        im_fzp[im_fzp < 3] = 0

        data['fzp_proc'] = im_fzp.mean(0)
        
        #########################################################
        
        valid_data = True
        for key, val in data.items():
            if (type(val) not in [int, float]) and (not hasattr(val, 'dtype')):
                print("Bad data:", key)
                valid_data = False
                break
        
        if valid_data:
            smd.event(event, **data)
            Nfound += 1
        else:
            Nbad += 1
            continue
        
if smd.summary:
    Nbad = smd.sum(Nbad)
    Nfound = smd.sum(Nfound)
    smd.save_summary(Nfound=Nfound, Nbad=Nbad, MBESslice_t1_inner=MBESslice_t1_inner, MBESslice_t2_inner=MBESslice_t2_inner, MBESslice_t1_outer=MBESslice_t1_outer, MBESslice_t2_outer=MBESslice_t2_outer, hf_fft_threshold_inner = hf_fft_threshold_inner, hf_fft_raw_resp_inner = hf_fft_raw_resp_inner, hf_fft_deadtime_inner = hf_fft_deadtime_inner, hf_fft_nskip_inner = hf_fft_nskip_inner, hf_fft_threshold_outer = hf_fft_threshold_outer , hf_fft_raw_resp_outer = hf_fft_raw_resp_outer, hf_fft_deadtime_outer = hf_fft_deadtime_outer, hf_fft_nskip_outer = hf_fft_nskip_outer, hf_scp_prominence_inner = hf_scp_prominence_inner, hf_scp_prominence_outer = hf_scp_prominence_outer, hf_scp_height_outer = hf_scp_height_outer, hf_scp_height_inner = hf_scp_height_inner, roi_fzp_start = roi_fzp.start, roi_fzp_stop = roi_fzp.stop)

    
smd.done()
    
#if rank == (size - 1):
#    perms = '444' # fo-fo-fo
#    for f in [filename.split('.')[0]+'_part0.h5', filename]:
#        os.chmod(f, int(perms, base=8))
