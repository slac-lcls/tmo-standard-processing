import numpy as np
import h5py

def check_bindet(opconfig, vars, bintype=None):
    '''
    Checks the bindet key of the opconfig and adds necessary variables to it if they are missing

    Inputs
        opconfig (dict): outer product configuration dictionary
        vars (list): list of variables you want to check they are in the opconfig['bindet'], and append if they are missing
        bintype (str, optional): str that will be appended to opconfig['bindet'] no matter what (default is None)

    Returns
        opconfig (dict): updated opconfig dictionary
    '''
    if bintype != None:
        if 'bindet' not in opconfig.keys():
            opconfig['bindet'] = [*vars, bintype]
        else:
            for var in vars:
                if var not in opconfig['bindet']:
                    opconfig['bindet'].append(var)
                opconfig['bindet'].append(bintype)
    else:
        if 'bindet' not in opconfig.keys():
            opconfig['bindet'] = [*vars]
        else:
            for var in vars:
                if var not in opconfig['bindet']:
                    opconfig['bindet'].append(var)

    return opconfig


#------------------------
#Finding BINEDGES
#------------------------

def prep_quantile_binedges(tabH5Fname, det, num_bins=10):
    '''
    Looks into the scantab for the detector type and quantile bins based on the distribution saved there

    Inputs
        tabH5Fname (list): List of path strings to the scantabs for the required runs
        det (str): Name of detector to be analyzed i.e., gmd_mj, xgmd_mj
        num_bins (int, optional): Number of quantile bins to divide into (default is 10)

    Returns
        binedges (list): list of bin edges
    '''
    if 'missing_scantab' in tabH5Fname:
        return 'missing_scantab'
    var_concat = np.array([])
    for run_path in tabH5Fname:
        with h5py.File(run_path) as fh:
            var_temp = fh[det][...]
            var_concat = np.concatenate([var_concat, var_temp])
    binedges = list(np.quantile(var_concat, np.linspace(0,1,num_bins+1)))
    return binedges

def prep_motor_binedges(tabH5Fname, name):
    '''
    Looks into the scantab for a motor and creates bins based on the motor set points

    Inputs
        tabH5Fname (list): List of path strings to the scantabs for the required runs
        name (str): Motor name

    Returns
        binedges (list): list of bin edges 
    '''
    if 'missing_scantab' in tabH5Fname:
        return 'missing_scantab'
    values_concat = np.array([])
    for run_path in tabH5Fname:
        with h5py.File(run_path) as fh:
            scan_tab = fh['tab'][...]
            det_names = fh['names'][...]
        det_names = [dname.decode('utf-8') for dname in det_names]
        if name not in det_names:
            raise ValueError(f'{name} not found in scantab names = [{det_names}]')
        col = det_names.index(name)
        values = scan_tab[:,col]
        values_concat = np.concatenate([values_concat, values])
    values_concat = np.sort(np.unique(values_concat))
    if len(values_concat) == 2:
        half_diff = (values_concat[1]-values_concat[0])/2
        binedges = np.array([values_concat[0]-half_diff, values_concat[0]+half_diff, values_concat[1]+half_diff])
    else:
        binedges = (values_concat[1:]+values_concat[:-1])/2
        b0 = binedges[0]*2-binedges[1]
        be = binedges[-1]*2-binedges[-2]
        binedges = np.concatenate([[b0], binedges, [be]])
    return binedges

def prep_manual_binedges(bin_info):
    '''
    Calculates binedges given a tuple (start, stop, num_bins)

    Inputs
        bin_info (tuple): of the form (start, stop, num_bins)

    Returns
        binedges (list): list of bin edges
    '''
    binedges = list(np.linspace(bin_info[0], bin_info[1], bin_info[2]+1))
    return binedges

def prep_goose_only_binedges():
    '''
    Prepares binedges if you are only parsing on event code

    Inputs
        None

    Returns
        binedges (list): list of bin edges
    '''
    b0, b1, n = 0.5, 1.5, 1
    binedges = ['goose'] + list(np.linspace(b0,b1,n+1))
    return binedges

def add_goose_single(binedges):
    '''
    Adds a single goose reference to the binedges

    Inputs
        binedges (list): List of binedges without goose bin

    Returns
        binedges (list): List of binedges with goose bin
    '''
    binedges = ['goose'] + list(binedges)
    return binedges

def add_goose_multiple(binedges):
    '''
    Adds a goose reference for every bin

    Inputs
        binedges (list): List of binedges without goose bins

    Returns
        binedges (list): List of binedges with goose bins
    '''
    binedges = [f'goose_{edge}' for edge in binedges]+list(binedges)
    return binedges
    
#------------------------
#binidx functions
#------------------------

def calc_binidx(bindet, evt, binedges, det, atm_jitter=0, tptcs=None):
    '''
    Determines the bin index for binedges without goose

    Inputs
        bindet (run.Detector): detector object for this type of binning
        evt (psana event): event information for the detector
        binedges (list): list of bin edges
        det (str): detector name

    Returns
        binidx (int): digitized bin index
    '''
    if 'gmd' in det:
        if det == 'xgmd_e1':
            val = bindet[det].raw.RMS_E1(evt)
        elif det == 'xgmd_e2':
            val = bindet[det].raw.RMS_E2(evt)
        elif det == 'xgmd_e':
            val = bindet[det].raw.RMS_E1(evt) + bindet[det].raw.RMS_E2(evt)
        elif det == 'gmd_e':
            val = bindet[det].raw.RMS_E1(evt)
        else:
            val = bindet[det].raw.milliJoulesPerPulse(evt)
    elif 'tptc' in det:
        tptc_ind = int(det.split('_')[-1]) - 1
        val = tptcs[tptc_ind]
    elif 'wav8' in det:
        wav8_chan = det.split('_')[-1]
        wav8 = bindet[det].raw.raw_all(evt)[int(wav8_chan)]
        val = np.max(wav8) - np.min(wav8)
    else:
        val = bindet[det](evt)
    if isinstance(val, np.ndarray):
        val = val.squeeze() + atm_jitter
    if val is None:
        return None
    binidx = np.digitize(val, binedges[1:])
    return binidx

def calc_goose_single_binidx(bindet, evt, binedges, det, goose_code, atm_jitter=0, tptcs=None):
    '''
    Determines the bin index for binedges with a single goose reference

    Inputs
        bindet (run.Detector): detector object for this type of binning
        evt (psana event): event information for the detector
        binedges (list): list of bin edges
        det (str): detector name
        goose_code (int): event code for laser mistimed
        atm_jitter (float, optional): if atm correction is being applied, adds atm jitter to the value (default is 0)

    Returns
        binidx (int): digitized bin index
    '''
    evtcodes = bindet['timing'].raw.eventcodes(evt)
    if evtcodes is None:
        return None
    if evtcodes[goose_code] > 0.5:
        return 0
    if 'gmd' in det:
        if det == 'xgmd_e1':
            val = bindet[det].raw.RMS_E1(evt)
        elif det == 'xgmd_e2':
            val = bindet[det].raw.RMS_E2(evt)
        elif det == 'xgmd_e':
            val = bindet[det].raw.RMS_E1(evt) + bindet[det].raw.RMS_E2(evt)
        elif det == 'gmd_e':
            val = bindet[det].raw.RMS_E1(evt)
        else:
            val = bindet[det].raw.milliJoulesPerPulse(evt)
    elif 'tptc' in det:
        tptc_ind = int(det.split('_')[-1]) - 1
        val = tptcs[tptc_ind]
    elif 'wav8' in det:
        wav8_chan = det.split('_')[-1]
        wav8 = bindet[det].raw.raw_all(evt)[int(wav8_chan)]
        val = np.max(wav8) - np.min(wav8)
    else:
        val = bindet[det](evt)
    if isinstance(val, np.ndarray):
        val = val.squeeze() + atm_jitter
    if val is None:
        return None
    binidx = np.digitize(val, binedges[1:])
    return binidx

def calc_goose_multiple_binidx(bindet, evt, binedges, det, goose_code, atm_jitter=0, tptcs=None):
    '''
    Determines the bin index for binedges with a goose reference at each point

    Inputs
        bindet (run.Detector): detector object for this type of binning
        evt (psana event): event information for the detector
        binedges (list): list of bin edges
        det (str): detector name
        goose_code (int): event code for laser mistimed
        atm_jitter (float, optional): if atm correction is being applied, adds atm jitter to the value (default is 0)

    Returns
        binidx (int): digitized bin index
    '''
    evtcodes = bindet['timing'].raw.eventcodes(evt)
    if evtcodes is None:
        return None
    if evtcodes[goose_code] > 0.5:
        evr_indx = 0
    else:
        evr_indx = int(len(binedges)/2)
    if 'gmd' in det:
        if det == 'xgmd_e1':
            val = bindet[det].raw.RMS_E1(evt)
        elif det == 'xgmd_e2':
            val = bindet[det].raw.RMS_E2(evt)
        elif det == 'xgmd_e':
            val = bindet[det].raw.RMS_E1(evt) + bindet[det].raw.RMS_E2(evt)
        elif det == 'gmd_e':
            val = bindet[det].raw.RMS_E1(evt)
        else:
            val = bindet[det].raw.milliJoulesPerPulse(evt)

    elif 'tptc' in det:
        tptc_ind = int(det.split('_')[-1]) - 1
        val = tptcs[tptc_ind]
    elif 'wav8' in det:
        wav8_chan = det.split('_')[-1]
        wav8 = bindet[det].raw.raw_all(evt)[int(wav8_chan)]
        val = np.max(wav8) - np.min(wav8)
    else:
        val = bindet[det](evt)
    if isinstance(val, np.ndarray):
        val = val.squeeze() + atm_jitter
    if val is None:
        return None
    binidx = np.digitize(val, binedges[int(len(binedges)/2):])
    if (binidx - 1 < 0) or (binidx - 1 > int(len(binedges))/2-2):
        return -1
    else:
        binidx = binidx + evr_indx
        return binidx-1

def calc_goose_only_binidx(bindet, evt, binedges, goose_code, atm_jitter=0, tptcs=None):
    '''
    Determines the bin index for binedges with only binning on goose

    Inputs
        bindet (run.Detector): detector object for this type of binning
        evt (psana event): event information for the detector
        goose_code (int): event code for laser mistimed

    Returns
        binidx (int): digitized bin index
    '''
    evtcodes = bindet['timing'].raw.eventcodes(evt)
    if evtcodes is None:
        return None
    if evtcodes[goose_code] > 0.5:
        return 0
    else:
        return 1