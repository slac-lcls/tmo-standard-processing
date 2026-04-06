import argparse,ast,h5py,importlib,math,sys,time

import holoviews as hv
import panel as pn
import numpy as np

import matplotlib.pyplot as plt

from psana import DataSource
from spook import SpookLinSolve 

from scipy.signal import find_peaks

sys.path.append('../..')
from configs.config_utils import *

sys.path.append('/sdf/data/lcls/ds/tmo/tmo100827624/results/tmo_utils')
from utils import downbinOM

sys.path.append('/sdf/group/lcls/ds/tools/smalldata_tools/pedplot/summaries/')
from summary_utils import prepareHtmlReport

hv.extension('bokeh')

"""
Functions for spooktroscopy
"""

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
    spk = SpookLinSolve(aOM @ CAM, aOM @ CAA @ aOM.T, mode='contracted')
    return spk, aslc

def read_bins_from_h5(h5):
    bin_edges = np.array([X for X in ast.literal_eval(h5['BINEDGES'][...][()].decode('utf-8'))[0] if type(X) is not str])
    return 0.5*(bin_edges[:-1]+bin_edges[1:])

def get_hsd_from_keymap(keymap):
    return {int(val[4:]):key for key,val in keymap.items() if val[0:3]=='hsd'}


"""
Functions for plotting
"""

def optimal_grid(n, max_cols=None):

    if n <= 0:
        return (0, 0)

    if max_cols is None:
        max_cols = n

    cols = min(max_cols, int(math.ceil(math.sqrt(n))))  # Start with a square-ish layout
    rows = int(math.ceil(n / cols))

    # Refine: Try to make it more square if possible without exceeding n
    while rows > cols and rows * (cols + 1) >= n and cols < max_cols:
        cols += 1
        rows = int(math.ceil(n / cols))

    return (rows, cols)


def spec_vs_bin_1D(X,spec_bins=None,scan_bins=None,
                   xdims='arb',ydims='arb',
                   xlabel = 'spectra bins',ylabel = 'scan bins',
                   title = 'spectra vs. scan bin',
                  panel_width = 800,panel_height=400):

    if spec_bins is None:
        spec_bins = np.arange(0,np.shape(X)[1])

    if scan_bins is None:
        spec_bins = np.arange(0,np.shape(X)[0])
        
    
    cmap = plt.get_cmap('jet')
    colors_in_bin = [cmap(i / (X.shape[0] - 1)) for i in range(X.shape[0])]

    curves = [
        hv.Curve((spec_bins, y), kdims=xdims, vdims=ydims).opts(
            color=color_in_bin, line_alpha=0.5, line_width=1, tools=[]
        )
        for y,color_in_bin in zip(X,colors_in_bin)
    ]

    area = hv.Area((spec_bins, X.mean(axis=0)), kdims=xdims, vdims=ydims).opts(
        fill_color='#808080', fill_alpha=0.5, line_alpha=0
    )
    
    mean_curve = hv.Curve((spec_bins, X.mean(axis=0)), label='Mean').opts(
        color='#808080', line_width=2
    )

    # Combine everything and enable interactive tools
    spectra_per_bin_plot = (hv.Overlay(curves) * area * mean_curve ).opts(
        width=panel_width, height=panel_height,
        xlabel= xlabel+'/'+xdims, ylabel=ylabel+'/'+ydims,
        tools=['pan', 'wheel_zoom', 'box_zoom', 'reset', 'crosshair'],
        active_tools=['wheel_zoom'],
        title = title
    )

    return spectra_per_bin_plot

def spec_vs_bin_2D(X,spec_bins,
                   scan_bins,
                   xdims='arb_x.',ydims='arb_y.', i_dims = 'arb_i.',
                   xlabel = 'spectra bins',ylabel = 'scan bins',
                   title = 'spectra vs. scan bin',
                  panel_width=500,
                  symmetrize = False):
    if symmetrize:
        # Calculate symmetric limits around zero
        vmax = max(abs(X.min()), abs(X.max()))
        clim = (-vmax, vmax)
        cmap = 'seismic'
    else:
        clim = (None,None)
        cmap= 'terrain'
    
    spec_vs_bin_heatmap = hv.HeatMap((spec_bins,scan_bins,X),
                            kdims=[xdims,ydims] , vdims=i_dims).opts(
                            ylabel = ylabel+'/'+xdims,xlabel = xlabel+'/'+ydims,
                            title=title,
                            cmap=cmap,colorbar=True,
                            width=panel_width,
                            clim=clim,  # Symmetric around zero
                            symmetric=symmetrize,
                            tools=["hover"])

    return spec_vs_bin_heatmap



def spec_2D(X, spec_bins,
            scan_bins,
            xdims='arb_x.', ydims='arb_y.', i_dims='arb_i.',
            xlabel='spectra bins', ylabel='scan bins',
            title='spectra vs. scan bin',
            panel_width=500,
           symmetrize = False):
    
    if symmetrize:
        vmax = max(abs(X.min()), abs(X.max()))
        clim = (-vmax, vmax)
        cmap = 'seismic'
    else:
        clim = (None,None)
        cmap= 'terrain'
        
    spec_2D = hv.QuadMesh((spec_bins, scan_bins, X)).opts(
                              ylabel=ylabel + '/' + xdims,
                              xlabel=xlabel + '/' + ydims,
                              title=title,
                              cmap=cmap,
                              colorbar=True,
                            clim=clim,  # Symmetric around zero
                            symmetric=symmetrize,
                              width=panel_width,
                          )
    
    return spec_2D


class tof_spectrum:

    """
    Plot the electron spectrum for each tof
    """
    
    def __init__(self,h5_file,cnfg):

        self.h5_file = h5_file
        self._load_data()

        self.xdims = 'us'
        self.xlabel = 'tof bin'
        
        self.ydims = 'arb.'
        self.ylabel = cnfg.bin_type
        

    def _load_data(self):
        with h5py.File(self.h5_file) as h5:

            self.hsd_keys = get_hsd_from_keymap(opconfig['keymap'])
            self.etof_spectra = {H: h5[X][...] for H,X in self.hsd_keys.items()}
            
            self.Ntot = h5['Ntot'][...]

            self.tof_bin = np.arange(*h5['MBEScfg'].attrs["roi"])*(168.353e-6)


    def plot_spectra(self):

        spectra_curves = pn.Tabs([])
        for X, X0 in self.etof_spectra.items():
    
            X0_curve = hv.Curve((self.tof_bin,
                                np.einsum('i,ij->j',self.Ntot,X0)/self.Ntot.sum()),
                                kdims=self.xdims, vdims='arb.').opts(
                                tools=["hover"], hover_mode="vline",
                                line_width=1,
                                xlabel=self.xlabel, ylabel='Hits / Shot',shared_axes=False)

            spectra_curves.append((str(X),X0_curve))

        return spectra_curves


class FZP_vs_bin_plot:
    """
    For workflow where we want to calibrate the FZP spectrometer
    Looks at the FZP piranha spectrum at each bin of hf_w
    """

    def __init__(self,h5_file,cnfg):

        self.h5_file = h5_file
        self._load_data()

        self.xdims = 'pixel'
        self.xlabel = 'piranha axis'
        
        self.ydims = 'eV'
        self.ylabel = cnfg.bin_type
        

    def _load_data(self):
        with h5py.File(self.h5_file) as h5:
            self.fzpaxis = np.arange(*h5["FZPcfg"].attrs["roi"])
            self.A = h5['A'][...]
            self.bins = read_bins_from_h5(h5)
        
    def spec_vs_bin_1D(self):
        
        return spec_vs_bin_1D(self.A,
                              self.fzpaxis,
                              self.bins,
                              xlabel = self.xlabel,
                              xdims=self.xdims,
                              ylabel = self.ylabel,
                              ydims=self.ydims,
                              title = 'FZP spectra vs. scan bin')


    def spec_vs_bin_2D(self):
        
        FZPspec_vs_hwBin =  spec_vs_bin_2D(self.A,
                self.fzpaxis,
                self.bins,
                xdims=self.xdims,ydims=self.ydims, i_dims = 'arb_i.',
                   xlabel = 'spectra bins',ylabel = 'scan bins',
                   title = 'FZP spectra vs. scan bin')
        
        com_ngc = [np.sum(a/np.sum(a)*self.fzpaxis) for a in self.A]
    
        slope_ngc, intercept_ngc = np.polyfit(self.bins[3:-3], com_ngc[3:-3], 1,w = np.mean(self.A,1)[3:-3])
    
        disp_line = hv.Points((com_ngc,self.bins)).opts(color = 'r')
    
        fit_line = hv.Curve((slope_ngc*self.bins + intercept_ngc,self.bins)).opts(color = 'r')
    
    
        FZPspec_vs_hwBin_fit_plot = (FZPspec_vs_hwBin*disp_line*fit_line).opts(title = f'FZP spectra vs. hw-Bin \n slope: {slope_ngc:.3f} pixels / eV')
    
        return FZPspec_vs_hwBin_fit_plot


class Spook_2D_plot(tof_spectrum):
    """
    Perform 2D spooktroscopy
    Calculate and plot the response function
    Plot the total absorption
    """
    def __init__(self,h5_file,cnfg):

        self.h5_file = h5_file
        self._load_data()
        self.build_X0_spectra()

        self.xdims = 'us'
        self.xlabel = 'tof bin'
        
        self.ydims = 'pixel'
        self.ylabel = 'piranha axis'
        

    def _load_data(self):
        with h5py.File(self.h5_file) as h5:

            self.fzp_ROI = h5["FZPcfg"].attrs["roi"]
            self.fzpaxis = np.arange(*self.fzp_ROI)
            self.A = h5['A'][...]
            self.AtA = h5['AtA'][...]
            self.hsd_keys = get_hsd_from_keymap(opconfig['keymap'])
            self.etof_spectra = {H: h5[X][...] for H,X in self.hsd_keys.items()}
            self.At_etof_spectra = {H: h5['At'+X][...] for H,X in self.hsd_keys.items()}

            self.Ntot = h5['Ntot'][...]

            self.tof_bin = np.arange(*h5['MBEScfg'].attrs["roi"])*(168.353e-6)
        
    def build_X0_spectra(self):
        
        self.aslc = zoominFZP(self.A.mean(0), np.exp(-2))
        self.aOM = downbinOM(self.fzpaxis[self.aslc].size, 5)
        self.fzpaxis_db = self.fzpaxis[self.aslc]@self.aOM.T

        self.X0_spectra = {}
        for (X, X_spec),AtX_spec in zip(self.etof_spectra.items(),self.At_etof_spectra.values()):
    
            spk = spook_prelim(np.einsum('i,ij->j',self.Ntot,self.A)/self.Ntot.sum(),
                            np.einsum('i,ij->j',self.Ntot,X_spec)/self.Ntot.sum(),
                            np.einsum('i,ijk->jk', self.Ntot, self.AtA)/self.Ntot.sum(),
                            np.einsum('i,ijk->jk', self.Ntot, AtX_spec)/self.Ntot.sum(), 
                            fzpdownbin=5,meansub=True, fzp_slc=self.aslc)
            self.X0_spectra[X] = spk[0].getXopt(lsmooth=(0,0))

    
    def spook_2D_plot(self):

        X0_map = pn.Tabs([])

        for X, X_spec in self.X0_spectra.items():
            X_fig =  spec_vs_bin_2D(X_spec,
                self.tof_bin,
                self.fzpaxis_db,
                xdims=self.xdims,ydims=self.ydims, i_dims = 'arb_i.',
                   xlabel = 'eToF ',ylabel = 'fzp pixel').opts(title = str(X))

            X0_map.append((str(X),X_fig))

        return X0_map

    def spook_1D_plot(self):


        mean_curve = hv.Curve((self.fzpaxis, self.A.mean(axis=0)), kdims=self.xdims, vdims='adu.').opts(
                color='navy', line_width=1,tools=["hover"], hover_mode="vline",alpha=0.5,
                xlabel=self.xlabel, ylabel='FZP signal / arb_i.',
                )
        
        vlines = hv.Overlay([
            hv.VLine(a + self.fzp_ROI[0]).opts(color='grey', line_dash='dashed')
            for a in [self.aslc.start, self.aslc.stop]
            ])


        absorption_spectrum_curves = pn.Tabs([])
        
        for X, X0 in self.X0_spectra.items():
            

            X0_curve = hv.Curve((self.fzpaxis_db,
                                X0.sum(axis=1)),
                                kdims=self.xdims, vdims='arb.').opts(
                                tools=["hover"], hover_mode="vline",
                                line_width=5,
                                xlabel=self.ylabel, ylabel=str(X))
        
            absorption_spectrum_curve = (mean_curve*X0_curve*vlines ).opts(
                title='Absorption spectrum '+str(X) + ' unregularized',
                width=800, height=400,
                tools=['pan', 'wheel_zoom', 'box_zoom', 'reset', 'crosshair'],
                active_tools=['wheel_zoom'],
                multi_y=True
                )
            absorption_spectrum_curves.append((str(X),absorption_spectrum_curve))

        return absorption_spectrum_curves


class FZP_spectrum:

    def __init__(self,h5_file,cnfg):

        self.h5_file = h5_file
        self._load_data()

        self.xdims = 'pixel'
        self.xlabel = 'piranha axis'
        
        self.ydims = 'adu.'
        self.ylabel = 'intensity'

    def _load_data(self):
        with h5py.File(self.h5_file) as h5:

            self.fzp_ROI = h5["FZPcfg"].attrs["roi"]
            self.fzpaxis = np.arange(*self.fzp_ROI)
            self.A = h5['A'][...]
            self.bins = read_bins_from_h5(h5)

    def plot_spectra(self):

        A_curve = hv.Curve((self.fzpaxis,self.A.mean(0)),
                                kdims=self.xdims, vdims='arb.').opts(
                                tools=["hover"], hover_mode="vline",
                                line_width=1,
                                xlabel=self.xlabel, ylabel=self.ylabel,shared_axes=False)

        return A_curve


class mrco_laser_only(tof_spectrum):

    """

    Plot the electron spectrum for each port at each scan bin
    Plot the total yield in each port at each scan bin
    
    """
    
    def __init__(self,h5_file,cnfg):

        super().__init__(h5_file,cnfg)

        self._load_bins()
    
    def _load_bins(self):
        with h5py.File(self.h5_file) as h5:
            for keys in h5.keys():
                print(keys)
            self.bins = read_bins_from_h5(h5)

    def port_counts_per_bin(self):
        
        X = np.array([np.sum(v,1) for v in self.etof_spectra.values()]).T
                
        hsd_names = np.array(list(self.hsd_keys.keys()))
        print(hsd_names)
        port_counts_per_bin_map = spec_vs_bin_2D(X,hsd_names,
                   self.bins,
                   xdims='arb.',ydims='degree', i_dims = 'count / shot',
                   xlabel = 'port angle',ylabel = 'scan bins',
                   title = 'total count in port vs. scan bin',panel_width=500)
        

        return port_counts_per_bin_map.opts(shared_axes=False)


class streaking_mrco:

    """

    Determine and plot the prompt times t0
    Plot the t0 corrected spectrum
    Plot each port tof spectrum against each scan bin
    Plot angle resolved tof spectrum at each scan bin w/ and w/o goose subtraction
    Plot the angle integrated tof spectrum w/ and w/o goose subtraction
    
    """
    
    def __init__(self,h5_file,cnfg):

        self.h5_file = h5_file
        self._load_data()

        self.xdims = 'us'
        self.xlabel = 'tof bin'
        
        self.ydims = 'sec'
        self.ylabel = cnfg.bin_type

        self.mrco_ports = np.linspace(0,360*15/16,16,dtype=int)
        self.ports_to_combine = self.mrco_ports
        
    def _get_roll_shift(self,t0_value):
        """Calculate bins to shift for t0 alignment for a certain spectrum."""
        return -np.argmin(np.abs(self.tof_bin - t0_value))
        
    def _load_data(self,prompt_height_guess=0.0001):
        with h5py.File(self.h5_file) as h5:

            self.Ntot = h5['Ntot'][...]
            self.goose_indices = range(0,len(self.Ntot)//2)
            self.duck_indices = range(len(self.Ntot)//2+1,len(self.Ntot))
            
            self.hsd_keys = get_hsd_from_keymap(opconfig['keymap'])
            print(self.hsd_keys)
            self.etof_spectra_goose = {H: h5[X][self.goose_indices] for H,X in self.hsd_keys.items()}
            self.etof_spectra = {H: h5[X][self.duck_indices] for H,X in self.hsd_keys.items()}

            self.tof_bin = np.arange(*h5['MBEScfg'].attrs["roi"])*(168.353e-6)

            self.I_goose = h5['I'][self.goose_indices]
            self.I = h5['I'][self.duck_indices]

            self.J_goose = h5['J'][self.goose_indices]
            self.J = h5['J'][self.duck_indices]
            
            self.bins = read_bins_from_h5(h5)

        self.optimal_grid_val = optimal_grid(len(self.bins))
        
        self.t0_pts = {
            X: self.tof_bin[find_peaks(X0.mean(0), height=prompt_height_guess)[0][0]]
            for X, X0 in self.etof_spectra_goose.items()
        }

       # Roll the spectra:
        self.etof_spectra_roll_goose = {
            X: np.roll(X0, self._get_roll_shift(self.t0_pts[X]))
            for X, X0 in self.etof_spectra_goose.items()
        }
        
        self.etof_spectra_roll = {
            X: np.roll(X0, self._get_roll_shift(self.t0_pts[X]))
            for X, X0 in self.etof_spectra.items()
        }

    
    def plot_prompt(self):
        
        spectra_curves = pn.Tabs([])

        for X,X0 in self.etof_spectra_goose.items():
            
            X0_curve = hv.Curve((self.tof_bin,
                    X0.sum(axis=0)),
                    kdims=self.xdims, vdims='hits / shot').opts(
                    tools=["hover"], hover_mode="vline",
                    line_width=1,
                    xlabel=self.xlabel, ylabel='hits / shot')
            t0_line = hv.Overlay([hv.VLine(self.t0_pts[X]).opts(color='grey', line_dash='dashed')])

            spectra_curves.append((str(X),X0_curve*t0_line))
        
        return spectra_curves

    def plot_roll_check(self,
                        ports_to_combine = np.linspace(0,360*15/16,16,dtype=int)):

        self.ports_to_combine = ports_to_combine

        unrolled = np.array([self.etof_spectra_goose[H].mean(0) for H in self.ports_to_combine])
        rolled = np.array([self.etof_spectra_roll_goose[H].mean(0) for H in self.ports_to_combine])

        
        unroll_roll_compare = [spec_2D(X, self.tof_bin, self.ports_to_combine, title=ttl)
                               for X, ttl in zip([unrolled, rolled], ['Unrolled', 'Rolled'])]
        

        average_roll_plot = spec_vs_bin_1D(rolled,spec_bins=self.tof_bin,scan_bins=self.ports_to_combine,
                   xdims='us',ydims='hits/shot',
                   xlabel = 'tof',ylabel = 'hits/shot',
                   title = 'spectra over ports',
                  panel_width = 800,panel_height=400)
        
        return pn.Tabs(
                ('Port Spectra Roll', hv.Layout(unroll_roll_compare).cols(1).opts(shared_axes=True)),
                ('Integrated over ports', average_roll_plot))

    def port_spectra_vs_scan_subtracted(self):
        scan_vs_spectra_each_port = pn.Tabs([])
        
        for ((port,X),(port,X_goose)) in zip(self.etof_spectra_roll.items(),self.etof_spectra_roll_goose.items()):
            
            scan_vs_spectra_each_port_i = spec_vs_bin_2D(X/self.J-X_goose/self.J_goose,
                               self.tof_bin,
                               self.bins,
                               xdims=self.xdims,ydims=self.ydims, i_dims = 'hits/shot',
                               xlabel = self.xlabel,ylabel = self.ylabel,
                                symmetrize=True,
                               title = str(port))
            scan_vs_spectra_each_port.append((str(port),scan_vs_spectra_each_port_i))

        return scan_vs_spectra_each_port

    def port_spectra_each_scan_bin(self):
                
        
        spectra_each_bin = []
        spectra_subtracted_each_bin = []
        spectra_port_int_each_bin = []


        duck = np.transpose([self.etof_spectra_roll[H] 
                             for H in self.ports_to_combine],axes=(1,0,2))/self.J[:,None]
        goose = np.transpose([self.etof_spectra_roll_goose[H] 
                              for H in self.ports_to_combine],axes=(1,0,2))/self.J_goose[:,None]
        
        for duck_i,goose_i,bin_i in zip(duck,goose,self.bins):
            
            spectra_at_bin_i = spec_2D(duck_i,
                   self.tof_bin,
                   self.ports_to_combine,
                   xdims=self.xdims,ydims=self.ydims, i_dims = 'hits/shot',
                   xlabel = self.xlabel,ylabel = self.ylabel,
                    symmetrize=False,
                   title = str(bin_i))
            spectra_each_bin.append(spectra_at_bin_i)

            spectra_subtracted_at_bin_i = spec_2D(duck_i-goose_i,
                   self.tof_bin,
                   self.ports_to_combine,
                   xdims=self.xdims,ydims=self.ydims, i_dims = 'hits/shot',
                   xlabel = self.xlabel,ylabel = self.ylabel,
                    symmetrize=True,
                   title = str(bin_i))
            spectra_subtracted_each_bin.append(spectra_subtracted_at_bin_i)
            
        spectra_each_bin_panel = hv.Layout(spectra_each_bin).cols(self.optimal_grid_val[1])
        spectra_subtracted_each_bin_panel = hv.Layout(spectra_subtracted_each_bin).cols(self.optimal_grid_val[1])
        
        return pn.Tabs(('spectra each scan bin',spectra_each_bin_panel),
                       (('spectra subtracted each scan bin',spectra_subtracted_each_bin_panel)),
                      )
        
    def integrated_port_spectra_vs_scan_subtracted(self):
        
        duck = np.array([self.etof_spectra_roll[X] 
                         for X in self.ports_to_combine]).mean(axis=0)/self.J;
        goose = np.array([self.etof_spectra_roll_goose[X] 
                          for X in self.ports_to_combine]).mean(axis=0)/self.J_goose;
        
        duck_goose_subtracted_spectra_per_bin = []
        for duck_i,goose_i,bin_i in zip(duck,goose,self.bins):
            duck_goose_sub_curve_i = hv.Overlay([hv.Curve((self.tof_bin, y)).opts(
                xlabel=self.xlabel + '/' + self.xdims,
                ylabel= 'Counts / XGMD mJ',
                title = str(bin_i)) 
                                 for y in [duck_i, goose_i, 10*(duck_i - goose_i)]])
            duck_goose_subtracted_spectra_per_bin.append(duck_goose_sub_curve_i)
        
        return hv.Layout(duck_goose_subtracted_spectra_per_bin).cols(self.optimal_grid_val[1])


class streaking_msc(streaking_mrco):

    """

    Inherets everything from the MRCO streaking
    Plot the mean FZP spectrum
    Plot the FZP spectrum at each bin w/ and w/o goose subtraction

    """
    

    def __init__(self,h5_file,config):

        super().__init__(h5_file,config)

        self._load_data_A()
        
        self.xdims_piranha = 'pixel'
        self.xlabel_piranha = 'piranha axis'

        self.idims_piranha = 'adu.'
        self.ilabel_piranha = 'intensity'

    

    def _load_data_A(self):

        with h5py.File(h5_file) as h5:
            
            self.fzp_ROI = h5["FZPcfg"].attrs["roi"]
            self.fzpaxis = np.arange(*self.fzp_ROI)
            self.A_goose = h5['A'][self.goose_indices]
            self.A = h5['A'][self.duck_indices]

    def plot_average_goose_fzp(self):
        
        fzp_plot = hv.Curve((
            self.fzpaxis,
            self.A_goose.mean(0))).opts(xlabel = 'piranha axis / pixel',
                                                 ylabel = 'intensity / adu.',
                                                 title = 'average goose FZP piranha spectrum',
                                                 color = 'gray',
                                                 tools = ['hover'])
        return fzp_plot


    def plot_fzp_vs_scan_bin(self):

        
        fzp_spectrum_vs_scan_bin_plot = spec_vs_bin_2D(self.A/self.J,
                   self.fzpaxis,
                   self.bins,
               xdims=self.ydims,ydims=self.xdims_piranha, i_dims = self.idims_piranha,
               xlabel = self.xlabel_piranha,ylabel = self.ylabel,
               title = 'FZP spectrum at each bin'
                             )
        
        fzp_spectrum_vs_scan_bin_difference_plot = spec_vs_bin_2D(self.A/self.J-self.A_goose/self.J_goose,
                   self.fzpaxis,
                   self.bins,
               xdims=self.ydims,ydims=self.xdims_piranha, i_dims = self.idims_piranha,
               xlabel = self.xlabel_piranha,ylabel = self.ylabel,
               title = 'FZP spectrum at each bin goose subtracted',
                symmetrize=True
                             )

        return pn.Tabs(('fzp spectrum vs scan bin',fzp_spectrum_vs_scan_bin_plot),('fzp spectrum vs scan bin difference',fzp_spectrum_vs_scan_bin_difference_plot))

    def plot_fzp_at_each_scan_bin(self):
        
        fzp_spectra_at_each_bin = []
        
        for duck_i,goose_i,bin_i in zip(self.A/self.J,self.A_goose/self.J_goose,self.bins):
                    duck_goose_sub_curve_i = hv.Overlay([hv.Curve((self.fzpaxis, y)).opts(
                        xlabel=self.xlabel_piranha + '/' + self.xdims_piranha,
                        ylabel= 'Signal / XGMD mJ',
                        title = str(bin_i)) 
                                         for y in [duck_i, goose_i, 10*(duck_i - goose_i)]])
                    fzp_spectra_at_each_bin.append(duck_goose_sub_curve_i)
        
        fzp_spectra_at_each_bin_panel = hv.Layout(fzp_spectra_at_each_bin).cols(self.optimal_grid_val[1])

        return fzp_spectra_at_each_bin_panel



if __name__ == '__main__':

    parser = argparse.ArgumentParser(description='bin the data from the tabulated *.h5 datasets and bin according to the scan-tab (if it exists)')
    
    arguments = [
    {'flags': ['-r', '--run'], 'type': int, 'required': True, 
     'help': 'Run number'},
    {'flags': ['-e', '--experiment'], 'type': str, 
     'help': 'Experiment name', 'default': ''},
    {'flags': ['-c', '--config'], 'type': str, 
     'help': 'Suffix for the config file to be read e.g., preproc_tab_config_suffix.py', 
     'default': ''},
    ]
    
    for arg in arguments:
        flags = arg.pop('flags')
        parser.add_argument(*flags, **arg)
        
    ARGS = parser.parse_args()
    
    gen_cnfg = importlib.import_module('configs.general_config')
    
    endstation = gen_cnfg.endstation
    exp = ARGS.experiment
    run = ARGS.run
    
    cnfg_path = gen_cnfg_name('op',endstation, ARGS.config)
    cnfg = importlib.import_module(cnfg_path)
    opconfig = prepare_op_config(cnfg.detector_selection,cnfg.hsd_slct,cnfg.reg_selection)
    h5_file = f'/sdf/data/lcls/ds/tmo/{exp}/scratch/op/run{run}_{cnfg.suffix}.h5'

    
    pageTitleFormat = f"{cnfg.suffix}/RUN{run:04d}_{cnfg.suffix}"
    tabs = pn.Tabs([])

    if ARGS.config=='fzp_calib':

        tof_spectrum = tof_spectrum(h5_file,cnfg)

        FZP_spectrum = FZP_spectrum(h5_file,cnfg)

        tabs.extend([
            ('etof spectra per port', tof_spectrum.plot_spectra()),
            ('fzp spectra', FZP_spectrum.plot_spectra())
        ])

    if ARGS.config=='streaking_msc':

        StreakingMSC = streaking_msc(h5_file,cnfg)
        
        prompt_plot = StreakingMSC.plot_prompt()
        
        align_t0_plot = StreakingMSC.plot_roll_check(ports_to_combine=np.setdiff1d(np.linspace(0,360*15/16,16,dtype=int),[0,90,180,270]))
        
        port_spectra_vs_scan_subtracted_plot = StreakingMSC.port_spectra_vs_scan_subtracted()
        
        port_spectra_each_scan_bin_plot = StreakingMSC.port_spectra_each_scan_bin()
        
        integrated_port_spectra_vs_scan_subtracted_plot = StreakingMSC.integrated_port_spectra_vs_scan_subtracted()

        tabs.extend([
            ('prompt',prompt_plot),
            ('align t0 ', align_t0_plot),
            ('port spectra vs scan subtracted',port_spectra_vs_scan_subtracted_plot),
            ('port spectra each scan bin',port_spectra_each_scan_bin_plot),
            ('integrated port_spectra vs scan subtracted plot',integrated_port_spectra_vs_scan_subtracted_plot)
        ])
    
    if ARGS.config=='las_scan':

        print('laser only scan')
        
        MRCoLasOnly = mrco_laser_only(h5_file,cnfg)

        spectra_plot = MRCoLasOnly.plot_spectra()

        port_counts_per_bin_plot = MRCoLasOnly.port_counts_per_bin()

        tabs.extend([
            ('spectra per port', spectra_plot),
            ('port counts per bin', port_counts_per_bin_plot)
        ])

    if ARGS.config=='static_spook':

        print('static spooktroscopy')

        Spook2D = Spook_2D_plot(h5_file,cnfg)

        spectra_plot = Spook2D.plot_spectra()
        spook_2D_plot = Spook2D.spook_2D_plot()
        spook_1D_plot = Spook2D.spook_1D_plot()

        tabs.extend([
            ('spectra per port', spectra_plot),
            ('Spook 2D', spook_2D_plot),
            ('Spook 1D', spook_1D_plot)
        ])

    prepareHtmlReport(tabs, exp,run, pageTitleFormat)
