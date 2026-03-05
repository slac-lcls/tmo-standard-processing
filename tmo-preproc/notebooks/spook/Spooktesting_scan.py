experiment = 'tmol1034324'  # CHANGE ME ~ points to certain directories
RES_DIR = f"/sdf/data/lcls/ds/tmo/{experiment}/scratch/op"

import h5py
import numpy as np
from matplotlib import pyplot as plt
import ast
plt.rcParams["image.cmap"]='jet'

import os
import sys
from tqdm import tqdm
from matplotlib import colors as mcolor


sys.path.append(f"/sdf/data/lcls/ds/tmo/{experiment}/results/tmo_utils")
from mbes_t2e import *

from utils import interp_wKE2BE,downbinOM

from spook import SpookPosL1, SpookLinSolve 

sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
from kborne_utils import *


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


runnum = 134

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
    BINEDGES = fh['BINEDGES'][()]
    op_keymap = dict(fh['op_keymap']) 


decoded_string = BINEDGES.decode('utf-8')
list_values = ast.literal_eval(decoded_string)
bins = np.array(list_values[1:],dtype = float)
print(Ntot)
#     BINEDGES = fh['BINEDGES'][()]
#     op_keymap = dict(fh['op_keymap']) 


# decoded_string = BINEDGES.decode('utf-8')
# list_values = ast.literal_eval(decoded_string)
# delays = np.array(list_values[1:],dtype = float)*10**12


fzpaxis = np.arange(FZPROI0,FZPROI0+A[0].shape)

plt.plot(fzpaxis, A.sum(0))
aslc = zoominFZP(A.sum(0), np.exp(-0.75))
for a in [aslc.start, aslc.stop]:
    plt.axvline(a+FZPROI0, c='grey',ls='--')
plt.title('Photon Spectrum')
plt.xlabel('pixel')
plt.savefig('A_val_{0}.png'.format(runnum))

R = 160# Retardation value ~ use a positive value:
t0_pt = 0.208925  # 'prompt time' for energy calibration KE ~ 1/(tof-t0_pt)

prm = make_T2E_coeff(R, t0_pt)
eng_prm = [0,750-160,500];  # [minimum energy eKE, maximum eKE, number of bins]
tof_bin = np.arange(*MBESROI)*(168.353*10**-6);
T2E_OM, Eng, Eaxis = calc_overlap(tof_bin,prm,eng_prm)

Eaxis += R



fzpaxis = np.arange(2048)[aslc] + FZPROI0
aOM = downbinOM(fzpaxis.size, 5)
fzpaxis = aOM @ fzpaxis



X0_list = np.zeros((len(bins),len(fzpaxis),len(Eaxis)))

for indx in range(len(bins)):
    print(indx)
    spk = spook_prelim(A[indx],D[indx],AtA[indx],AtD[indx], T2E_OM, fzpdownbin=5,meansub=True, fzp_slc=aslc)
    X0_list[indx] = spk[0].getXopt()

np.savez('/sdf/scratch/lcls/ds/tmo/tmol1034324/scratch/kborne/{0}.npz'.format(runnum),X0_list=X0_list,fzpaxis=fzpaxis,Eaxis=Eaxis,bins=bins)
print('done')