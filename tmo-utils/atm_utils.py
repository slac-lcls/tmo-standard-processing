import numpy as np
from scipy.signal import find_peaks
from scipy.ndimage import gaussian_filter1d

def gauss(kernel_half_width, gauss_sgm):
    # return a derivative of a gaussian filter
    # convolving this with the line profile detects the edge
    knL = kernel_half_width
    kn = np.exp(-0.5*((np.arange(-knL,knL)/gauss_sgm)**2))
    return kn/kn.sum() #np.convolve(kn, np.array([1,-1]), 'valid')
    
def diffgauss(kernel_half_width, gaussian_sigma):
    """
    Deprecated. Performance benchmark shows that
    smoothing with cached gaussian kernel and then np.diff is the most efficient way
    """
    axis = np.arange(-kernel_half_width,kernel_half_width)+0.5
    return -1*(axis/gaussian_sigma**2)*np.exp(-0.5*((axis/gaussian_sigma)**2))

def gauss_5sgm(gaussian_sigma):
    return gauss(5*gaussian_sigma, gaussian_sigma)
    
def det_atm_step(reflect_contrast, sm_kernel, polarity=1, roi_slc=None, 
                 debug=False, dead_rois=[]):
    knL = sm_kernel.size//2
    reflect_contrast = reflect_contrast.copy()
    origL = reflect_contrast.size
    pre = reflect_contrast[knL:0:-1]
    tmp_rc = np.concatenate([pre, reflect_contrast, np.flip(reflect_contrast[-knL:-1])]) # This is an extension, with mirroring extrapolation at both ends
    smsig = np.convolve(tmp_rc, sm_kernel, 'valid')
    for droi in dead_rois:
        d0, d1 = droi.start, droi.stop
        slope = (smsig[d1] - smsig[d0]) / (d1-d0)
        tmp_rc[d0+pre.size:d1+pre.size] = np.arange(0, d1-d0) * slope + smsig[d0]
    smsig = np.convolve(tmp_rc, sm_kernel, 'valid')
    # print(tmp_rc.shape, smsig.shape)
    dbsig = tmp_rc.copy()
    convolved = np.append(np.diff(smsig),0)
    convolved[~(np.isfinite(convolved))] = 0
    convolved *= polarity
    if roi_slc is not None:
        convolved = convolved[roi_slc]
    sus_pos, pr_dct = find_peaks(convolved, prominence=0.3*convolved.ptp())
    if sus_pos.size == 0:
        pos = np.argmax(convolved)
    elif sus_pos.size == 1:
        pos = sus_pos[0]
    else:
        pos = sus_pos[np.argmax(convolved[sus_pos])]
    if roi_slc is not None:
        if roi_slc.start is not None:
            pos += roi_slc.start
        tmp = np.zeros(origL)
        # breakpoint()
        tmp[roi_slc] = convolved
        convolved = tmp
    t_s = np.max([pos-knL,0])
    t_f = np.min([pos+knL+1,len(smsig)])
    step_size= smsig[t_s:t_f].ptp()
    if not debug:
        return pos, step_size
    return pos, step_size, convolved#, smsig


def cutoff_win(sig, level):
    if level is None:
        return slice(0, sig.size)
    thres = level * sig.ptp() + sig.min()
    abv_idc = np.where(sig>thres)[0]
    return slice(abv_idc[0], abv_idc[-1]+1)
    
def running_avg(old, new, rate=0.1):
    return (1-rate)*old+rate*new if (old is not None) else new


def is_ir_only_background(dest, evtcode, evt_mistime=None, evt_ir_on=None, 
                          atmsig_suffic=True, return_ir_on=False, verbose=False):
    """
    Determine whether a shot is IR background for ATM or not
    logic:  (dest!=4 or is_mistimed) and laserON
    where laserON:bool is determined by two factors:
        a. if evt_ir_on is not None: the event code evtcode[evt_ir_on]
        and b. apparent judgement result: atmsig_suffic:bool
    """
    ir_only = (dest!=4)
    ir_only = ir_only or (evt_mistime is not None and evtcode[evt_mistime]>0.5)
    ir_on = True
    if evt_ir_on is not None:
        ir_on = evtcode[evt_ir_on]>0.5
    ir_on = ir_on and atmsig_suffic
    ir_only = ir_only and ir_on
    if verbose:
        print(f"dest={dest}, goose={evtcode[evt_mistime]}, IRon={evtcode[evt_ir_on]}, atmsig_suffic={atmsig_suffic}", end='\t')
        print(f"is_bg={ir_only}, ir_on={ir_on}")
    if return_ir_on:
        return ir_only, ir_on
    return ir_only

def est_slope(rc, ep, sgm, polarity=1):
    smdiff = gaussian_filter1d(rc, sgm, order=1) * polarity
    win0 = max(int(ep-3*sgm), 0)
    win1 = min(int(ep+3*sgm)+1, smdiff.size)
    return smdiff[win0:win1].max()


def accumulate_init_bg(atm_analyzer, Nmin_bg, expname, runnum, comm, ps, targ_dest=4, verbose=False, atm_piranha_name='tmo_atmpiranha', live_mode=False):
    """
    Accumulate an initial background and noise profile to stabilize the ATM analyzer.
    To avoid confusion with the psana DataSource in the main loop, inside this function a local variable ds_temp:psana.DataSource is created,
    to preview the first few thousands shots. After this function, this local ds_temp will be released.

    Parameters
    ----------
    atm_analyzer
    Nmin_bg: minimal number of shots in a single process. Not all processes see shots
    expname:
    runnum:
    comm: [MPI comm | None] set None if not using MPI.
    ps: a reference to the psana package.
    targ_dest: destination code of the current hutch. TMO=4. Set -1 if don't care or for data acquired before upgrading to LCLS-II.
    verbose:
    atm_piranha_name: name of atm piranha detector, default is pre run 25 name
    live_mode: if True, read from FFB live data stream
    """
    rank = 0
    if comm is not None:
        rank = comm.Get_rank()
    device = [atm_piranha_name, 'timing', "xgmd"]
    max_events = Nmin_bg * 100 # the duck/goose ratio is usually <100
    if comm is not None:
        max_events = max_events*(comm.Get_size())
    if verbose and rank==0: print("Initing local ds", end='...', flush=True)
    if live_mode:
        ds_temp = ps.DataSource(exp=expname, run=runnum,
                       detectors=device, max_events=max_events,
                       live=True, dir=f"/sdf/data/lcls/drpsrcf/ffb/tmo/{expname}/xtc"
                       )
    else:
        ds_temp = ps.DataSource(exp=expname, run=runnum,
                       detectors=device, max_events=max_events,
                       )
    if verbose and rank==0: print("Done!",flush=True)
    atm_analyzer.set_bg() # reset to None
    for run in ds_temp.runs():
        atmpir = run.Detector(atm_piranha_name)
        evr = run.Detector('timing')
        xgmdr = run.Detector("xgmd")
        if verbose: print(f"rank={rank} start accumulating initial background for ATM analyzer", flush=True)
        for nev, evt in enumerate(run.events()):
            if atm_analyzer.bg_count >= Nmin_bg:
                continue
            if targ_dest >= 0:
                dest = evr.raw.destination(evt)
            else:
                dest = targ_dest
            evtcode = evr.raw.eventcodes(evt)
            xgmd = xgmdr.raw.milliJoulesPerPulse(evt)
            if (evtcode is None) or (dest is None):
                continue
            # xgmd is None is fine, especially when the destination is switching 
            # if verbose: print(rank, nev, f"dest={dest}, xgmd={xgmd}mJ", end='\r')
            is_bg = atm_analyzer.is_background(dest==targ_dest, evtcode, xgmd=xgmd)
            if not is_bg:
                continue
            ## Read out the atm image ONLY if a shot is possibly a background shot
            atmp = atmpir.raw.raw(evt)
            if atmp is None:
                continue
            # Now that the atm image is read out, check again
            ir_suffice = atm_analyzer.is_background(dest==targ_dest, evtcode, im=atmp, xgmd=xgmd)
            if not ir_suffice:
                continue
            atm_analyzer.update_background(atmp)
            # if verbose: print(f"rank={rank} Nbg={Nbg[0]} nevt={nev}")
    Nbg = np.array([atm_analyzer.bg_count])
    bgavg = atm_analyzer.bg
    noise = atm_analyzer.noise_x
    if Nbg == 0:
        bgavg = np.zeros(2048)
        noise = np.zeros(2048)
    if comm is None: # single 
        # atm_analyzer.set_bg(bgavg, noise**2) # no need, bc already there
        return bgavg, noise, Nbg
    bgavg_tot = np.zeros_like(bgavg)
    noise2_tot = np.zeros_like(noise)
    Nbg_tot = np.zeros_like(Nbg)
    bgavg *= Nbg
    noise2 = (noise ** 2) * Nbg
    if verbose and rank==0: print("All-reducing...", end='\t')
    comm.Allreduce(bgavg, bgavg_tot)
    comm.Allreduce(noise2, noise2_tot)
    comm.Allreduce(Nbg, Nbg_tot)
    Nbg_tot = max(Nbg_tot[0],1)
    bgavg_tot /= Nbg_tot
    noise2_tot /= Nbg_tot
    # unify the initial background and noise profile to the combined average (across multiple cores)
    atm_analyzer.set_bg(bgavg_tot, noise2_tot)
    if verbose and rank==0: print("Done!")
    return bgavg_tot, noise2_tot, Nbg_tot

def accumulate_init_bg_opal(atm_analyzer, Nmin_bg, expname, runnum, comm, ps, targ_dest=4, verbose=False):
    """
    Accumulate an initial background and noise profile for the ATM analyzer.
    Specific to atm opal.
    To avoid confusion, inside this function a temporary ps DataSource is created as a local variable,
    to preview just the first few thousands shots. After this function, this local ds_temp will be released.
    """
    rank = comm.Get_rank()
    device = ["tmo_atmopal", 'timing', "xgmd"]
    max_events = Nmin_bg * 100 * 1000 # the duck/goose ratio is usually <100 #Added extra 1000 in hopes of having enough opal shots.
    if comm is not None:
        max_events = max_events*(comm.Get_size())
    if verbose and rank==0: print("Initing local ds", end='...', flush=True)
    ds_temp = ps.DataSource(exp=expname, run=runnum, 
                       detectors=device, max_events=max_events,
                       )
    if verbose and rank==0: print("Done!",flush=True)
    atm_analyzer.set_bg() # reset to None
    for run in ds_temp.runs():
        atmopal = run.Detector("tmo_atmopal")
        evr = run.Detector('timing')
        xgmdr = run.Detector("xgmd")
        if verbose: print(f"rank={rank} start accumulating initial background for ATM analyzer", flush=True)
        for nev, evt in enumerate(run.events()):
            if atm_analyzer.bg_count >= Nmin_bg:
                continue
            dest = evr.raw.destination(evt)
            evtcode = evr.raw.eventcodes(evt)
            xgmd = xgmdr.raw.milliJoulesPerPulse(evt)
            if (evtcode is None) or (dest is None):
                continue
            # xgmd is None is fine, especially when the destination is switching 
            # if verbose: print(rank, nev, f"dest={dest}, xgmd={xgmd}mJ", end='\r')
            is_bg = atm_analyzer.is_background(dest==targ_dest, evtcode, xgmd=xgmd)
            if not is_bg:
                continue
            ## Read out the atm image ONLY if a shot is possibly a background shot
            atmp = atmopal.raw.raw(evt)
            if atmp is None:
                continue
            atmp = atmp[663:740].sum(axis=0)
            # Now that the atm image is read out, check again
            ir_suffice = atm_analyzer.is_background(dest==targ_dest, evtcode, im=atmp, xgmd=xgmd)
            if not ir_suffice:
                continue
            atm_analyzer.update_background(atmp)
            # if verbose: print(f"rank={rank} Nbg={Nbg[0]} nevt={nev}")
    Nbg = np.array([atm_analyzer.bg_count])
    bgavg = atm_analyzer.bg
    noise = atm_analyzer.noise_x
    if Nbg == 0:
        bgavg = np.zeros(2048)
        noise = np.zeros(2048)
    if comm is None: # single 
        # atm_analyzer.set_bg(bgavg, noise**2) # no need, bc already there
        return bgavg, noise, Nbg
    bgavg_tot = np.zeros_like(bgavg)
    noise2_tot = np.zeros_like(noise)
    Nbg_tot = np.zeros_like(Nbg)
    bgavg *= Nbg
    noise2 = (noise ** 2) * Nbg
    if verbose and rank==0: print("All-reducing...", end='\t')
    comm.Allreduce(bgavg, bgavg_tot)
    comm.Allreduce(noise2, noise2_tot)
    comm.Allreduce(Nbg, Nbg_tot)
    Nbg_tot = max(Nbg_tot[0],1)
    bgavg_tot /= Nbg_tot
    noise2_tot /= Nbg_tot
    # unify the initial background and noise profile to the combined average (across multiple cores)
    atm_analyzer.set_bg(bgavg_tot, noise2_tot)
    if verbose and rank==0: print("Done!")
    return bgavg_tot, noise2_tot, Nbg_tot