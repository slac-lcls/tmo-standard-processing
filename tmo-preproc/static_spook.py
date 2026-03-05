import argparse
import ast
import h5py
import importlib
import sys
import time
import holoviews as hv
import panel as pn
import numpy as np

import matplotlib.pyplot as plt

from psana import DataSource

from spook import SpookLinSolve 

from configs.config_utils import *

sys.path.append('/sdf/data/lcls/ds/tmo/tmo100827624/results/tmo_utils')
from utils import downbinOM

sys.path.append('/sdf/group/lcls/ds/tools/smalldata_tools/pedplot/summaries/')
from summary_utils import prepareHtmlReport

hv.extension('bokeh')


parser = argparse.ArgumentParser(description='bin the data from the tabulated *.h5 datasets and bin according to the scan-tab (if it exists)')
parser.add_argument('-r', '--run', type=int, required=True, help='Run number')
parser.add_argument('-e', '--experiment', type=str, help=f'Experiment name', default='')
parser.add_argument('-c', '--config', type=str, help='Suffix for the config file to be read e.g., preproc_tab_config_suffix.py', default='')
ARGS = parser.parse_args()

gen_cnfg = importlib.import_module('configs.general_config')

endstation = gen_cnfg.endstation
exp = ARGS.experiment
run = ARGS.run

cnfg_path = gen_cnfg_name(endstation, ARGS.config)
cnfg = importlib.import_module(cnfg_path)


pageTitleFormat = f"{cnfg.suffix}/RUN{run:04d}_{cnfg.suffix}"
tabs = pn.Tabs([])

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


def spook_prelim(A,M,AtA,AtM, fzpdownbin=5,
                 meansub=True, fzp_slc=None):
    """ 
    Perform preliminary spooktroscopy on the contracted spectrum
    """    
    if meansub:
        CAM = op2cov(AtM, A,M)
        CAA = op2cov(AtA, A,A)
    else:
        CAM = AtM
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

spec_regnames = {'mbes': ['B', 'D'],
                 'mrco': ['K','L','M','N','O','P','Q','R','S','T','U','V','W','X','Y','Z']}


ds = DataSource()

with h5py.File(f'/sdf/data/lcls/ds/tmo/{exp}/scratch/op/run{run}_{cnfg.suffix}.h5')  as h5:

    for key in h5:
        print(key)

    FZPROI0 = h5["FZPcfg"].attrs["roi"][0]
    
    A = h5['A'][...]
    AtA = h5['AtA'][...]

    fzpaxis = np.arange(FZPROI0,FZPROI0+len(A[0]))
    
    etof_spectra = {X: h5[X][...] for X in spec_regnames[endstation] if X in h5}
    At_etof_spectra = {X: h5['At' + X][...] for X in spec_regnames[endstation] if X in h5}
    
    Ntot = h5['Ntot'][...]

    if 'BINEDGES' in h5:
        BINEDGES = h5['BINEDGES'][()]
        decoded_string = BINEDGES.decode('utf-8')
        list_values = ast.literal_eval(decoded_string)
        bin_edges = np.array(list_values[0],dtype = float)
        bins = 0.5*(bin_edges[:-1]+bin_edges[1:])

    for key in ['rej_binidx',
    'rej_dest',
    'rej_fzp',
    'rej_fzproi',
    'rej_gmd',
    'rej_imtt',
    'rej_xgmd']:
        print(key,h5[key][...])

    


    tof_bin = np.arange(*h5['MBEScfg'].attrs["roi"])*(168.353e-6)


etof_label = 'tof (us)'
piranha_axis_label = 'piranha axis (pixel)'
piranha_signal_label = 'piranaha intensity (adu / shot)'
scan_bin_label = cnfg.bin_type


A_mean = A.mean(axis=0)

if ARGS.config == 'FZP_CALIB':
    com_ngc = np.zeros(len(bins))

    for i in range(len(bins)):
        com_ngc[i] = np.sum(A[i]/np.sum(A[i])*fzpaxis)

    slope_ngc, intercept_ngc = np.polyfit(bins[3:-3], com_ngc[3:-3], 1,w = np.mean(A,1)[3:-3])

    cmap = plt.get_cmap('jet')
    colors_in_bin = [cmap(i / (A.shape[0] - 1)) for i in range(A.shape[0])]

    # Plot each spectrum
    curves = [
        hv.Curve((fzpaxis, y), kdims=['pixel'], vdims=['intensity']).opts(
            color=color_in_bin, line_alpha=0.5, line_width=1, tools=[]
        )
        for y,color_in_bin in zip(A,colors_in_bin)
    ]

    area = hv.Area((fzpaxis, A_mean), kdims=['x'], vdims=['y']).opts(
        fill_color='#808080', fill_alpha=0.5, line_alpha=0
    )
    mean_curve = hv.Curve((fzpaxis, A_mean), label='Mean').opts(
        color='#808080', line_width=2
    )

    # Combine everything and enable interactive tools
    spectra_per_bin_plot = (hv.Overlay(curves) * area * mean_curve ).opts(
        width=800, height=400,
        xlabel= piranha_axis_label, ylabel=piranha_signal_label,
        tools=['pan', 'wheel_zoom', 'box_zoom', 'reset', 'crosshair'],
        active_tools=['wheel_zoom'],
        title = 'FZP spectra vs. hw-Bin'
    )


    tabs.append(('spectra-per-bin ',spectra_per_bin_plot))


    FZPspec_vs_hwBin = hv.HeatMap((fzpaxis,bins,A),kdims=['pix', 'hw'] , vdims='intensity / shot').opts(
        ylabel = scan_bin_label,xlabel = piranha_axis_label,
        cmap='terrain',colorbar=True,
        width=500,
        tools=["hover"])

    disp_line = hv.Points((com_ngc,bins)).opts(color = 'r')

    fit_line = hv.Curve((slope_ngc*bins + intercept_ngc,bins)).opts(color = 'r')


    FZPspec_vs_hwBin_fit = (FZPspec_vs_hwBin*disp_line*fit_line).opts(title = f'FZP spectra vs. hw-Bin \n slope: {slope_ngc:.3f} pixels / eV')

    tabs.append(('FZPspec-vs-hwBin fit',FZPspec_vs_hwBin_fit))


tof_eKE_spec_ = pn.Tabs([])
for X, X_spec in etof_spectra.items():

    tof_eKE_spec_.append((X,
        hv.Curve((tof_bin,np.einsum('i,ij->j',Ntot,X_spec)/Ntot.sum()))
    ))
tabs.append(('tof-eKE-spec',tof_eKE_spec_))

if scan_bin_label is not None:

    tofSpec_vs_Bin = pn.Tabs([])

    for X, X_spec in etof_spectra.items():
        
        tofSpec_vs_Bin.append((X,
            hv.HeatMap((tof_bin,bins,X_spec),kdims=['tof', 'au'] , vdims='counts / shot').opts(
            ylabel = scan_bin_label,xlabel = etof_label,
            title = f'electron spectrum {X} vs. {scan_bin_label}',
            cmap='terrain',colorbar=True,
        width=500,
        tools=["hover"])))

    tabs.append(('tofSpec-vs-Bin',tofSpec_vs_Bin))


aslc = zoominFZP(A.mean(0), np.exp(-2))
aOM = downbinOM(fzpaxis[aslc].size, 5)
fzpaxis_db = fzpaxis[aslc]@aOM.T


X0_spectra = {}
for (X, X_spec),AtX_spec in zip(etof_spectra.items(),At_etof_spectra.values()):

    spk = spook_prelim(np.einsum('i,ij->j',Ntot,A)/Ntot.sum(),
                    np.einsum('i,ij->j',Ntot,X_spec)/Ntot.sum(),
                    np.einsum('i,ijk->jk', Ntot, AtA)/Ntot.sum(),
                    np.einsum('i,ijk->jk', Ntot, AtX_spec)/Ntot.sum(), 
                    fzpdownbin=5,meansub=True, fzp_slc=aslc)
    X0_spectra[X] = spk[0].getXopt(lsmooth=(0,0))

X0_map = pn.Tabs([])

for X, X0 in X0_spectra.items():
    X0_map.append((X,
    hv.HeatMap((tof_bin,fzpaxis_db,X0),kdims=['tof', 'pixel'] , vdims='X0').opts(
    ylabel = 'fzp pixel',xlabel = 'tof (us)',
    title = f"Electron spectrum + FZP correlation {X} \n Unregularized Regression",
    cmap='terrain',colorbar=True,
    width=500,
    tools=["hover"])))

tabs.append(('espec-fzpCorr-unreg',X0_map))

mean_curve = hv.Curve((fzpaxis, A.mean(axis=0)), kdims=['pixel'], vdims=['inensity']).opts(
    color='navy', line_width=1,tools=["hover"], hover_mode="vline",alpha=0.5,
    xlabel=piranha_axis_label, ylabel=piranha_signal_label,
    )

vlines = hv.Overlay([
    hv.VLine(a + FZPROI0).opts(color='grey', line_dash='dashed')
    for a in [aslc.start, aslc.stop]
    ])


absorption_spectrum_curves = pn.Tabs([])

for X, X0 in X0_spectra.items():
    X0_curve = hv.Curve((fzpaxis_db,
                        X0.sum(axis=1)),
                        kdims=['pixel'], vdims=['X0']).opts(
                        tools=["hover"], hover_mode="vline",
                        line_width=5,
                        xlabel=piranha_axis_label, ylabel='X0')

    absorption_spectrum_curve = (mean_curve*X0_curve*vlines ).opts(
    title='Absorption spectrum '+X + ' unregularized',
    width=800, height=400,
    tools=['pan', 'wheel_zoom', 'box_zoom', 'reset', 'crosshair'],
    active_tools=['wheel_zoom'],
    multi_y=True
    )
    absorption_spectrum_curves.append((X,absorption_spectrum_curve))

tabs.append(('total absorption unregularzied',absorption_spectrum_curves))


prepareHtmlReport(tabs, exp,run, pageTitleFormat)
