experiment = 'tmol1034324'  # CHANGE ME ~ points to certain directories
RES_DIR = f"/sdf/data/lcls/ds/tmo/{experiment}/scratch/op"

import h5py
import numpy as np
from matplotlib import pyplot as plt
import ast
plt.rcParams["image.cmap"]='jet'

import sys
from tqdm import tqdm
from matplotlib import colors as mcolor


sys.path.append(f"/sdf/data/lcls/ds/tmo/tmol1034324/results/tmo_utils")
from mbes_t2e import *

from utils import interp_wKE2BE,downbinOM

from spook import SpookPosL1, SpookLinSolve 


# !!!!!!!!!!!!!!!!!!!!!!!!!!  VERY IMPORTANT !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!

# if you cannot import these packages you may need to install: "https://pypi.org/project/FDGI/"

# IN A TERMINAL :
# pip install FDGI==0.9.4
# NOTE: there's some incompatiability issues with the most recent version of FDGI (requiring python 3.10.0+)
# so for right now, use version 0.9.4 of the FDGI package

# !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!


def op2cov(atb, a, b, Ntot=None):
    """
    Calculate covariance matrix of photon-electron spectrum outer product
    """
    return atb - a[:,None] * b[None,:]

def zoominFZP(avg_spec, cutoff=np.exp(-1)):
    """
    Determine an ROI for the FZP spectrum
    """
    win = np.where(avg_spec > avg_spec.max() * cutoff)[0]
    return slice(win[0], win[-1]+1)


def spook_prelim(A,M,AtA,AtM, T2E_OM, fzpdownbin=5,
                 meansub=True, fzp_slc=None):
    """ 
    Perform preliminary spooktroscopy on the contracted spectrum
    """    
    if meansub:
        CAM = op2cov(AtM, A,M) @ T2E_OM.T
        CAA = op2cov(AtA, A,A)
    else:
        CAM = AtM @ T2E_OM.T
        CAA = AtA
    if isinstance(fzp_slc, slice):
        aslc = fzp_slc
    elif isinstance(fzp_slc, float):
        aslc = zoominFZP(A, fzp_slc)
    else:
        aslc = slice(None)
    CAM, CAA = CAM[aslc], CAA[aslc, aslc]
    aOM = downbinOM(CAA.shape[0], fzpdownbin)
    # print(aOM.shape, CAA.shape)
    # spk = SpookPosL1(CAB[aslc], CAA[aslc, aslc], mode='contracted')
    spk = SpookLinSolve(aOM @ CAM, aOM @ CAA @ aOM.T, mode='contracted')
    return spk, aslc

PCMcfg = dict(rasterized=True, lw=0)
def showres(spk, aslc, lsp, lsm=None, pmsh_kw={}):
    Xo = spk.getXopt(lsp, lsm)
    plt.figure()
    Eslc = slice(None)
    fzpaxis = np.arange(2048)[aslc] + FZPROI0
    aOM = downbinOM(fzpaxis.size, 5)
    fzpaxis = aOM @ fzpaxis
    plt.pcolormesh(Eaxis[Eslc], fzpaxis, Xo[:,Eslc], **pmsh_kw,
                   **PCMcfg)
    plt.xlabel("eKE [eV]")
    plt.ylabel("$\hbar\omega$ [FZPpx]")
    plt.colorbar(orientation='horizontal')
    plt.tight_layout()



runnum = 161

with h5py.File(f"{RES_DIR}/run{runnum}.h5") as fh:
    print('Keys in *.h5 file : ')
    for key in fh:
        print(f'\t {key}')
    A = np.array(fh['A'])   # photon energy spectrum at each scan bin
    AtA = np.array(fh['AtA']) # photon energy outer product spectrum at each scan bin
    AtB = np.array(fh['AtB']) # photon energy and electron spectrum inner product spectrum at each scan bin
    AtD = np.array(fh['AtD']) # photon energy and electron spectrum outer product spectrum at each scan bin
    B = np.array(fh['B']) # electron spectrum  at each scan bin (inner anode)
    D = np.array(fh['D']) # electron spectrum  at each scan bin (outer anode)
    F = np.array(fh['F']) # ion spectrum  at each scan bin (outer anode)
    FZPROI0 = fh["FZPcfg"].attrs["roi"][0] # FZP ROI (pixel range) from the Outer-product accumulator routine
    MBESROI = fh["MBEScfg"].attrs.get("roi", np.array([0,59400])) # MBES ROI (hsd digitizer bin) from the Outer-product accumulator routine
    Ntot = np.array(fh['Ntot'])

print(Ntot)
#     BINEDGES = fh['BINEDGES'][()]
#     op_keymap = dict(fh['op_keymap']) 


# decoded_string = BINEDGES.decode('utf-8')
# list_values = ast.literal_eval(decoded_string)
# delays = np.array(list_values[1:],dtype = float)*10**12



R = 280# Retardation value ~ use a positive value:
t0_pt = 0.208925  # 'prompt time' for energy calibration KE ~ 1/(tof-t0_pt)

prm = make_T2E_coeff(R, t0_pt)
eng_prm = [0,600-250,800];  # [minimum energy eKE, maximum eKE, number of bins]
tof_bin = np.arange(*MBESROI)*(168.353*10**-6);
T2E_OM, Eng, Eaxis = calc_overlap(tof_bin,prm,eng_prm)

Eaxis += R



plt.figure()
plt.subplot(2,1,1)
plt.plot(tof_bin,D)
plt.xlabel('eToF / us')

plt.subplot(2,1,2)
plt.plot(Eaxis,D@T2E_OM.T)
plt.xlabel('eKE / eV')
plt.tight_layout()
plt.savefig('tof_spectrum {0}.png'.format(runnum))



plt.figure()
plt.plot(np.arange(FZPROI0,FZPROI0+A.shape), A)
aslc = zoominFZP(A, np.exp(-2))
for a in [aslc.start, aslc.stop]:
    plt.axvline(a+FZPROI0, c='grey',ls='--')
plt.title('Photon Spectrum')
plt.xlabel('pixel')
plt.savefig('photon_spectrum{0}.png'.format(runnum))



spk = spook_prelim(A,D,AtA,AtD, T2E_OM, fzpdownbin=5,meansub=True, fzp_slc=aslc)

X0 = spk[0].getXopt()


fzpaxis = np.arange(2048)[aslc] + FZPROI0
aOM = downbinOM(fzpaxis.size, 5)
fzpaxis = aOM @ fzpaxis

plt.figure()
plt.pcolormesh(Eaxis,fzpaxis,X0)
plt.xlim([np.min(Eaxis),600])
plt.xlabel('eKE / eV')
plt.ylabel('FZP / pixel')
plt.title(f'Run = {runnum}')
plt.savefig('FDGI_recon_{0}.png'.format(runnum))