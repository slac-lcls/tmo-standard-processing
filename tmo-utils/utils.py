import h5py
import sys

import numpy as np

from numba import jit
from scipy.interpolate import interp1d

from mpi4py import MPI

comm = MPI.COMM_WORLD
rank = comm.Get_rank()
size = comm.Get_size()

def create_dummy_function(preallocated_value):
    """
    In the event that the detector that we want to call is not in the DAQ ~ but we want to proceed with the analysis, we will simply create a dummy
    function that can act as the exp.Detector('key') attributes.
    Whenever this attribute is called with the event generator ~ it will simply spit out the preallocated thing we wanted.
    """

    def dummy_function(*args, **kwargs):
        return preallocated_value

    return dummy_function


def DAQ_detector_checking(det_rollcall, exp_run,live_mode = True):


    # build list of tuples for the detectors in DAQ and the detectors you want to call for easy comparison ...

    # DAQ list ~ put the attribute into the key tuple
    det_standby = [
        key + tuple([att]) for key, value in exp_run.detinfo.items() for att in value
    ]

        # add any scan info to the det_standby list
    scaninfo = list(exp_run.scaninfo.items())

    for i in range(2, len(scaninfo)):
            # motor = list(run.scaninfo.items())[i][0][0]
        det_standby.append(scaninfo[i][0][0])
    print('scan variabeles not seen on rank',rank)
    # Call list ~ just get the keys that are tuples themselves in form ('detector', 'data format', 'parameter attribute')

    common = set(det_rollcall.keys()).intersection(
        set(det_standby)
    )  # returns keys that are in both list
    missing = set(det_rollcall.keys()).difference(
        set(det_standby)
    )  # returns keys that in call dictionary but are missing in the DAQ list

    print(f"In DAQ on rank {rank} \n"+"\n".join([f"\t{f}" for f in common]))
    for element in common:
        if type(element)==tuple:
            det_rollcall[element]["atts"] = getattr(
                getattr(
                    exp_run.Detector(element[0]), element[1]  # 'detector'
                ),  # 'data format'
                element[2],
            )  # 'parameter attribute'
        else:
            det_rollcall[element]["atts"] = exp_run.Detector(element)
        det_rollcall[element]["failed"] = 0
    print(f"Out of DAQ on rank {rank} \n"+"\n".join([f"\t{f}" for f in missing]))
    for element in missing:

        if det_rollcall[element]["break"] is False:

            print(
                "\t \t We decided we dont want this detector ~ we will preallocate every shot"
            )
            det_rollcall[element]["atts"] = create_dummy_function(
                det_rollcall[element]["preal"]
            )

        elif det_rollcall[element]["break"] is True:
            if live_mode:
                if rank == 0:
                    print(f"\t \t We decided we want this detector ~ so we are breaking")
                sys.exit()
            else:
                print('will not configure the data callback on server rank',rank)
                
        else:
            print(f"Something is wrong with prealocation flag in {element}")
    
    return det_rollcall


def fix_wf_baseline(hsd_in, bgfrom=500*64):
    hsd_out = np.copy(hsd_in)
    for i in range(4):
        hsd_out[i::4] -= hsd_out[bgfrom+i::4].mean()
    for i in (12, 13, 12+32, 12+32):
        hsd_out[i::64] -= hsd_out[bgfrom+i::64].mean()
    return hsd_out

def fix_wf_baseline_small_tof(hsd_in, bgend=500*64):
    '''Variation of fix_wf_baseline that does background subtraction using
    the early parts of the waveform'''
    hsd_out = np.copy(hsd_in)
    for i in range(4):
        hsd_out[i::4] -= hsd_out[i::bgend][::4].mean()
    for i in (12, 13, 12+32, 12+32):
        hsd_out[i::64] -= hsd_out[i::bgend][::64].mean()
    return hsd_out


@jit(nopython=True)
def interp_val2vec(bevals, beaxis):
    """
    Generate discretized representation of a linear interpolation operator from a Uniform 1D Grid of BE to a 2D Grid of (omega, KE).
    Variable transform: BE = KE - omega, the sign convention is transparent to interp_val2vec.
    Linear interpolation operator: function_of_BE -> function_of_(omega, KE)
    
    Parameters
    ----------
    bevals : 2darray shape = (Nw, NKE)
             BE values on the output-space 2D grid spanned by the omega and KE axes, where Nw = #photon energy bins, NKE = #KE bins. 
    beaxis : the input-space BE axis. Must be a uniformly-sampled, ascending 1D axis.
    Return
    ----------
    3darray shape = (Nw, NKE, beaxis.size)
             Representation of the linear interpolation operator.
    Notes
    ----------
    How to import:  from tmo_utils.utils import interp_val2vec
        tmo_utils is available via pip install (editable install) and no sys.path manipulation is needed.
    """
    bevals_orig = bevals.shape
    dbe = beaxis[1:] - beaxis[:-1]
    assert (dbe>0).all(), "beaxis must be ascending"
    out = np.zeros((bevals.size, beaxis.size), dtype='d')
    idx = np.arange(beaxis.size)
    for b, beval in enumerate(bevals.ravel()):
        dbval = beval-beaxis # delta b value = difference of a 2D grid point from the input-space BE axis
        i0 = idx[dbval>0]    # indices of the dbval>0 segment on the input-space BE axis
        if i0.size == 0:     # no input-space point is dbval>0 (i.e. the current beval <= beaxis[0])
            continue         #    out of scope, skipping
        i0 = i0[-1]          # Index of maximum input-space BE grid-point that is < the current beval
        if i0==beaxis.size-1: 
            continue         #    out of scope, skipping
        # Found i0 s.t.  beaxis[i0] < beval <= beaxis[i0+1]
        out[b, i0:i0+2] = np.array([beaxis[i0+1]-beval, beval-beaxis[i0]])/np.ptp(beaxis[i0:i0+2])
    return out.reshape((*bevals_orig,-1))


def downbinOM(n_in: int, d: int):
    n_out = (n_in + d-1) // d
    om = np.zeros((n_out, n_in))
    for r in range(0, n_in, d):
        select = slice(r, min(r+d, n_in))
        om[r//d, select] = 1/(select.stop - select.start)
    return om

def interp_wKE2BE(phkemap, phaxis, keaxis, beaxis):
    """
    Affine transform a map of (w,KE) to (w, BE=KE-w), with linear interpolation.

    Notes
    ----------
    How to import:  from tmo_utils.utils import interp_wKE2BE
        tmo_utils is available via pip install (editable install) and no sys.path manipulation is needed.
    """
    out = np.zeros((phaxis.size, beaxis.size))
    for w, ph in enumerate(phaxis):
        itp = interp1d(keaxis-ph, phkemap[w], 
                       bounds_error=False, fill_value=np.nan)
        out[w] = itp(beaxis)
    return out


def atomic_mass(atom):
    # Same atomic_mass function from the previous conversion
    atomic_masses = {
        'H': 1.00782503223,
        'D': 2.01410177812,
        'He': 4.00260325413,
        'Li': 7.0160034366,
        'C': 12.0,
        'C13': 13.003355,
        'N': 14.00307400443,
        'O': 15.994914619,
        'F': 18.99840316273,
        'Ne': 19.9924401762,
        'Ne21': 20.993846685,
        'Ne22': 21.991385114,
        'S': 31.9720711744,
        'Cl': 34.968852682,
        'Ar': 39.9623831237,
        'Br79': 78.9183376,
        'Br81': 80.9162906,
        'I': 126.9044719,
    }

    if atom not in atomic_masses:
        raise ValueError(f'The input atom {atom} is not contained in the database')

    return atomic_masses[atom]


def get_m_q(Frag):
    """
    Determines the mass of a fragment from a list of atom symbols, their quantities, and charge.

    Parameters:
    Frag (list): A list containing alternating atom symbols and their quantities, followed by the charge.

    Returns:
    tuple: (mass_total, charge, name)
    """
    
    # Determining mass of fragment
    da_length = len(Frag)
    mass = [0] * ((da_length - 1) // 2)
    name = ''
    
    for k in range(da_length - 1):
        val = Frag[k]
        if k % 2 == 0:  # Even indices (0, 2, 4, ...) correspond to atom symbols
            mass[k // 2] = atomic_mass(val)
            name += val
        else:  # Odd indices (1, 3, 5, ...) correspond to quantities
            mass[k // 2] *= val
            if val > 1:
                name += f"_{{{val}}}"
    
    q1 = Frag[-1]  # The charge is the last element in the list
    charge1 = str(q1)

    m1 = sum(mass) * 1822.89 - q1
    
    if q1 > 1:
        name += f"^{{{charge1}+}}"
    else:
        name += "^{{+}}"

    return m1, q1, name


"""
Experiment configuration based on experiment version.

Version history:
- Exp 25+: Changed detector names from tmo_* prefix to new naming scheme
           Added ATM motor configuration logic
- Exp 26+: Changed GMD readout from milliJoulesPerPulse to energy
           Changed tmo_dest from ("dest", 4) to ("evr", 136)
           Changed tmo_dest_init_bkg from 4 to -1
"""

from dataclasses import dataclass
from typing import List, Tuple, Optional


@dataclass
class RunDetectorNameConfig:
    """Configuration settings that vary by experiment version."""
    # Detector names
    fzp_det_name: str
    atm_piranha_name: str
    atm_opal_name: str
    
    # Motor configuration
    ATM_motor: str
    
    # GMD and destination settings
    gmd_readout: str
    tmo_dest: List[Tuple[str, int]]
    tmo_dest_init_bkg: int


def get_run_detector_name_config(exp_name: str, gen_cnfg=None) -> RunDetectorNameConfig:
    """
    Get experiment-specific configuration based on experiment name.
    
    Args:
        exp_name: Experiment name string (last 2 characters should be the version number)
        gen_cnfg: General configuration object (optional, needed for ATM motor logic)
        
    Returns:
        ExperimentConfig: Configuration object with all experiment-specific settings
        
    Raises:
        ValueError: If exp_name format is invalid
    """
    if not exp_name or len(exp_name) < 2:
        raise ValueError(f"Invalid experiment name: {exp_name}")
    
    try:
        exp_number = int(exp_name[-2:])
    except ValueError:
        raise ValueError(f"Cannot parse experiment number from: {exp_name}")
    
    # Detector names (changed in exp 25+)
    if exp_number >= 25:
        fzp_det_name = "fzp_piranha"
        atm_piranha_name = "atm_piranha_ip1"
        atm_opal_name = "atm_opal_ip1"
    else:
        fzp_det_name = "tmo_fzppiranha"
        atm_piranha_name = "tmo_atmpiranha"
        atm_opal_name = "tmo_atmopal"
    
    # ATM motor configuration (exp 25+ has special logic)
    if exp_number >= 25 and gen_cnfg is not None:
        if gen_cnfg.ATM_motor == 'lxt_ttc':
            if hasattr(gen_cnfg, 'endstation') and gen_cnfg.endstation == 'dream':
                ATM_motor = 'lxt_ttc_ip2'
            else:
                ATM_motor = 'lxt_ttc_ip1'
        else:
            ATM_motor = gen_cnfg.ATM_motor
    elif gen_cnfg is not None:
        ATM_motor = gen_cnfg.ATM_motor
    else:
        # Default fallback if gen_cnfg not provided
        ATM_motor = None
    
    # GMD and destination configuration (changed in exp 26+)
    if exp_number >= 26:
        gmd_readout = "energy"
        tmo_dest = [("evr", 136)]
        tmo_dest_init_bkg = -1
    else:
        gmd_readout = "milliJoulesPerPulse"
        tmo_dest = [("dest", 4)]
        tmo_dest_init_bkg = 4
    
    return RunDetectorNameConfig(
        fzp_det_name=fzp_det_name,
        atm_piranha_name=atm_piranha_name,
        atm_opal_name=atm_opal_name,
        ATM_motor=ATM_motor,
        gmd_readout=gmd_readout,
        tmo_dest=tmo_dest,
        tmo_dest_init_bkg=tmo_dest_init_bkg
    )



def build_det_rollcall(detector_selection,endstation,gmd_readout,atm_piranha_name,fzp_name,hsd_slct,wav8_hsd_slct):

    HSD_BIN = 10**-6 / 59_400
    hsd_preal_dict = {
        key: {"times": np.arange(0, 59_400) * HSD_BIN, 0: np.zeros(59_400)}
        for key in hsd_slct
    }

    wav8_preal_dict = {key: np.arange((256)) for key in wav8_hsd_slct}

    if endstation == "dream":
        ip = "ip2"
    else:
        ip = "ip1"

    
    det_method_map = {
            "hsd_raw": {
                "name": (endstation + "_hsd", "raw", "raw"),
                "preal": hsd_preal_dict,
            },
            "hsd_padded": {
                "name": (endstation + "_hsd", "raw", "padded"),
                "preal": hsd_preal_dict,
            },
            "evr" : {
                "name": ("timing", "raw", "eventcodes"),
                "preal": [-1] * 288,
            },
            "xgmd_energy": {
                "name":  ("xgmd", "raw", gmd_readout),
                "preal": -1,
            },
            "xgmd_e1" : {
                "name": ("xgmd", "raw", "RMS_E1"),
                "preal": -1,
            },
            "xgmd_e2" : {
                "name": ("xgmd", "raw", "RMS_E2"),
                "preal": -1,
            },
            "gmd_energy" : {
                "name": ("gmd", "raw", gmd_readout),
                "preal": -1,
            },
            "gmd_e" : {
                "name": ("gmd", "raw", "RMS_E1"),
                "preal": -1,
            },
            "dest": 
                {"name": ("timing", "raw", "destination") , "break": True, "preal": -1},
            "imtt": {
                "name": (atm_piranha_name, "raw", "raw"),
                "preal": np.zeros((2048)),
            },
            "fzp" : {
                "name": (fzp_name, "raw", "raw"),
                "preal": np.zeros((2048)),
            },
            "wav8": {
                "name": (f"laser_wav8_{ip}", "raw", "raw_all"),
                "preal": wav8_preal_dict,
            }
        }


    det_rollcall = {}

    for det_ in detector_selection:

        if type(det_) is tuple:

            det_key = det_[0]
            break_q = det_[1]

        else:

            det_key = det_
            break_q = True

        det_method = det_method_map[det_key]['name']

        det_rollcall[det_method] = det_method_map[det_key]

        det_rollcall[det_method].update({'break' : break_q, 'name' : det_key})

    return det_rollcall

def det_evt_readout(det_rollcall,nevt,evt,det_fail_readback = False):
    data = {}

    for det_atts in det_rollcall.values():
        value = det_atts["atts"](evt)

        if (value is None) and (
            det_atts["break"]
        ):  # shot will be skipped ~ important data returned None
            if det_fail_readback:
                print(
                    "critical failed detector {0} on shot {1} : detector failed number {2}".format(
                        det_atts["name"], nevt, det_atts["failed"]
                    )
                )
            det_atts["failed"] += 1
            return None
        elif (value is None) and (
            not det_atts["break"]
        ):  # data will be preallocated ~ unimportant detector returned None
            data[det_atts["name"]] = det_atts["preal"]
            if det_fail_readback:
                print(
                    "unimportant failed detector {0} on shot {1}, detector failed number {2}".format(
                        det_atts["name"], nevt, det_atts["failed"]
                    )
                )
            det_atts["failed"] += 1

        else:
            data[det_atts["name"]] = value

    return data

def val2hsd(val, rnd = 'floor', dt = 168.353e-12):
    '''
    Transform a tof in us, s, or hsd indices to hsd indices

    Inputs
        val (float | int): value to convert to hsd index must be of type us, s, or hsd index
        rnd (str, optional): either 'floor' or 'ceil' whether to round down or up on the hsd index (default is 'floor')
        dt (float, optional): value of an hsd bin in s (default is 168.353e-12)
        
    Returns
        val (int): hsd index
    '''

    #us -> hsd
    if (np.max(val) < 10.1) and (np.max(val) > 1e-3):
        if rnd == 'floor':
            return int(np.floor(val/dt))
        elif rnd == 'ceil':
            return int(np.ceil(val/dt))
    #s -> hsd
    elif (np.max(val) < 10.1) and (np.max(val) < 1e-3):
        if rnd == 'floor':
            return int(np.floor(val/dt/1e-6))
        elif rnd == 'ceil':
            return int(np.ceil(val/dt/1e-6))
    #hsd -> hsd
    else:
        return val


def val2s(val, dt=168.353e-12):
    '''
    Transform a tof in us, s, or hsd indices to s

    Inputs
        val (float | int): value to convert to s must be of type us, s, or hsd index
        dt (float, optional): value of an hsd bin in s (default is 168.353e-12)

    Returns
        val (float): tof in s
    '''

    dt *= 1e6

    #us -> s
    if (np.max(val) < 10.1) and (np.max(val) > 1e-3):
        return val/1e6
    #s -> s
    elif (np.max(val) < 10.1) and (np.max(val) < 1e-3):
        return val
    #hsd -> s
    else:
        return val*dt/1e6

def downbin_full(matrix_array, Ntot, axis=0):
    '''
    Along a specified axis combine all bins weighted by number of shots

    Inputs
        matrix_array (np.ndarray): array to integrate over
        Ntot (np.ndarray): number of shots in each bin
        axis (int | tuple, optional): axis to perform operation over (default is 0)

    Returns
        np.ndarray: new matrix
        np.ndarray: new Ntot
    '''
    # if len(np.array(axis)) == 0:
    #     return matrix_array, Ntot
    shape_diff = len(matrix_array.shape) - len(Ntot.shape)
    diff_tuple = tuple(slice(None) for i in range(len(Ntot.shape))) + tuple(np.newaxis for i in range(shape_diff))
    Ntot_new = Ntot[diff_tuple]
    Ntot_sum = np.sum(Ntot_new,axis=axis)
    return np.sum(matrix_array*Ntot_new, axis=axis)/np.sum(Ntot_new,axis=axis), np.expand_dims(Ntot_sum, axis=axis)