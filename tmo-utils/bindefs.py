import numpy as np
import h5py

def prep_gmd_binedges(tabH5Fname,num_bins=9):
    if tabH5Fname=='missing_scantab':
        return "missing_scantab"
    with h5py.File(tabH5Fname) as fh:
        gmd_mj = fh["gmd_mj"][...]
    binedges = list(np.quantile(gmd_mj,np.linspace(0,1,num_bins)))
    return binedges

def calc_gmd_binidx(bindet, evt, binedges,det):
    '''
    Function calculates bin index which is used to 
    sort data for binning. Must be customized for each 
    binning application.

    Parameters
    ---------------
    bindet:
    evt: 
    binedges: 
    det: either the gmd or the xgmd
    
    Return
    ---------------
    binidx: 
    '''
    val = bindet[det].raw.milliJoulesPerPulse(evt)
    if val is None:
        return None
    binidx = np.digitize(val, binedges)-1
    return binidx


def get_scan_binedges(tabH5Fname, name): 
    with h5py.File(tabH5Fname) as fh:
        print('keys in scantab:')
        for key in fh:
            print(key)
        scan_tab = fh["tab"][...]
        det_names = fh['names'][...]
    det_names = [dname.decode("utf-8") for dname in det_names]
    if name not in det_names:
        raise ValueError(f"{name} not found in scantab names = [{det_names}]")
    col = det_names.index(name)
    values = scan_tab[:,col]
    values = np.sort(np.unique(values))
    binedges = (values[1:] + values[:-1])/2
    b0 = binedges[0]*2 - binedges[1]
    be = binedges[-1]*2 - binedges[-2]
    binedges = np.concatenate([[b0], binedges, [be]])
    return binedges

def prep_gslxt_binedges(tabH5Fname):
    if tabH5Fname=='missing_scantab':
        return "missing_scantab"
    binedges = get_scan_binedges(tabH5Fname, 'lxt_ttc')
    binedges = ['goose']+list(binedges)
    return binedges

def prep_gslxt_multi_binedges(tabH5Fname):
    if tabH5Fname=='missing_scantab':
        return "missing_scantab"
    binedges = get_scan_binedges(tabH5Fname, 'lxt_ttc')
    binedges = list(binedges)*2
    return binedges

def prep_gsmotor_binedges(tabH5Fname,motor_name):
    if tabH5Fname=='missing_scantab':
        return "missing_scantab"
    binedges = get_scan_binedges(tabH5Fname, motor_name)
    binedges = ['goose']+list(binedges)
    return binedges


def calc_gslxt_binidx(bindet, evt, binedges):
    '''
    Function calculates bin index which is used to 
    sort data for binning. Must be customized for each 
    binning application.

    Parameters
    ---------------
    bindet:
    evt: 
    binedges: 
    
    Return
    ---------------
    binidx: 
    '''
    goose_code = 281 # change me
    # Don't worry, this whole function def will be saved into the h5 if this function is used
    evtcodes = bindet["timing"].raw.eventcodes(evt)
    if evtcodes is None:
        return None
    if evtcodes[goose_code] > 0.5: # mistimed shot
        return 0
    val = bindet["lxt_ttc"](evt).squeeze()
    if val is None:
        return None
    binidx = np.digitize(val, binedges[1:])
    return binidx


def calc_gslxt_atm_binidx(bindet, evt, binedges,atm_jitter):
    '''
    Function calculates bin index which is used to 
    sort data for binning. Must be customized for each 
    binning application.

    Parameters
    ---------------
    bindet:
    evt: 
    binedges: 
    
    Return
    ---------------
    binidx: 
    '''
    goose_code = 281 # change me
    # Don't worry, this whole function def will be saved into the h5 if this function is used
    evtcodes = bindet["timing"].raw.eventcodes(evt)
    if evtcodes is None:
        return None
    if evtcodes[goose_code] > 0.5: # mistimed shot
        return 0
    val = bindet["lxt_ttc"](evt).squeeze()+atm_jitter
    if val is None:
        return None
    binidx = np.digitize(val, binedges[1:])
    return binidx

def calc_gslxt_multi_binidx(bindet, evt, binedges):
    '''
    Function calculates bin index which is used to 
    sort data for binning. Must be customized for each 
    binning application.

    Parameters
    ---------------
    bindet:
    evt: 
    binedges: 
    
    Return
    ---------------
    binidx: 
    '''
    goose_code = 281 # change me
    # Don't worry, this whole function def will be saved into the h5 if this function is used
    evtcodes = bindet["timing"].raw.eventcodes(evt)
    if evtcodes is None:
        return None
    if evtcodes[goose_code] > 0.5: # mistimed shot
        evr_indx = 0
    else:
        evr_indx = int(len(binedges)/2)
    val = bindet["lxt_ttc"](evt).squeeze()
    if val is None:
        return None
    binidx = np.digitize(val, binedges[:int(len(binedges)/2)])
    binidx=binidx+evr_indx
    return binidx-1


def calc_gsmotor_binidx(bindet, evt, binedges,motor_name):
    '''
    Function calculates bin index which is used to 
    sort data for binning. Must be customized for each 
    binning application.

    Parameters
    ---------------
    bindet:
    evt: 
    binedges: 
    
    Return
    ---------------
    binidx: 
    '''
    goose_code = 281 # change me
    # Don't worry, this whole function def will be saved into the h5 if this function is used
    evtcodes = bindet["timing"].raw.eventcodes(evt)
    if evtcodes is None:
        return None
    if evtcodes[goose_code] > 0.5: # mistimed shot
        print("goose")
        return 0
    print('Not goose')
    val = bindet[motor_name](evt).squeeze()
    if val is None:
        return None
    binidx = np.digitize(val, binedges[1:])
    return binidx


def calc_static_binidx(bindet, evt,BINEDGES):
    '''
    Function calculates bin index which is used to 
    sort data for binning. Must be customized for each 
    binning application.

    Parameters
    ---------------
    bindet:
    evt: 
    binedges: 

    Return
    ---------------
    binidx: 
    '''
    goose_code = 281 # change me
    # Don't worry, this whole function def will be saved into the h5 if this function is used
    evtcodes = bindet["timing"].raw.eventcodes(evt)
    if evtcodes is None:
        return None
    if evtcodes[goose_code] > 0.5: # mistimed shot
        return 0
    else:
        return 1


def get_bindet(run, opconfig):
    bindet = {}
    for ky in opconfig["bindet"]:
        print(ky)
        bindet[ky] = run.Detector(ky)
    return bindet