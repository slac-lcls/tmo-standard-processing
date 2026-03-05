import h5py
import sys

import numpy as np

from numba import jit
from scipy.interpolate import interp1d

from mpi4py import MPI
from math import log, ceil, floor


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

    try:
        # add any scan info to the det_standby list
        scaninfo = list(exp_run.scaninfo.items())

        for i in range(2, len(scaninfo)):
            # motor = list(run.scaninfo.items())[i][0][0]
            det_standby.append(scaninfo[i][0][0])
    except:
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
        Doesn't work? 
            1. Make sure a copy of the tmo-utils repo exists in one of the paths in sys.path. e.g. sys.path.append('/sdf/data/lcls/ds/tmo/tmol1045823/results/')
            2. Make sure that copy has a sym link named tmo_utils or has been renamed to tmo_utils.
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
        out[b, i0:i0+2] = np.array([beaxis[i0+1]-beval, beval-beaxis[i0]])/beaxis[i0:i0+2].ptp()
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
        Doesn't work? 
            1. Make sure a copy of the tmo-utils repo exists in one of the paths in sys.path. e.g. sys.path.append('/sdf/data/lcls/ds/tmo/tmol1045823/results/')
            2. Make sure that copy has a sym link named tmo_utils or has been renamed to tmo_utils.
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


