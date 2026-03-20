# Written by Jun Wang and Erik Isele
# 11/21/24

import os
import numpy as np
import pickle
import h5py
from matplotlib import pyplot as plt
from scipy.interpolate import RectBivariateSpline
from scipy.optimize import minimize
from scipy.interpolate import UnivariateSpline
from tmo_utils.mrco_t2e import MRCOT2P
import time

class StreakDiag():
    """
    Shared memory tool that stores accumulates streaked and unstreaked momenta distributions and
    estimates the streaking magnitude of the streaked distribution relative to the unstreaked one.
    """
    
    _DEFAULT_CALIB = os.path.join(os.path.dirname(__file__), 'calibration', 'mrco_calib_tmox101_205-213_simon_t0.h5')

    def __init__(self, v_ret, paxis, alpha_path=None, ks=np.linspace(0, 0.08, 8), verbose=False):
        if alpha_path is None:
            alpha_path = self._DEFAULT_CALIB
        """
        
        """
        self.verbose = verbose

        dtheta = 22.5
        self.theta_axis = np.arange(0, 360, dtheta).astype(int) # hardcoding this in since it's unlikely to change
        self.paxis = paxis
        self.eps = 1e-12

        self.goose_hist = np.zeros((len(paxis), len(self.theta_axis)))+self.eps
        self.log_goose_hist = np.zeros((len(self.theta_axis),len(paxis)))

        Pspec = [paxis[0], paxis[-1], len(paxis)]
        self.t2p = MRCOT2P(None, Pspec, v_ret, alpha_path) # Setting tof bins to None since 

        # Add versions of axis with extra bin for histogramming
        self.theta_axis_hist = np.arange(0, 360+dtheta, dtheta).astype(int)
        dpax = np.diff(paxis).mean()
        self.paxis_hist = np.arange(paxis[0], paxis[-1]+2*dpax, dpax)

        self.ks = ks # Axis to search for optimal streak amplitude
        dkappa = np.pi/8
        self.kappas = np.arange(0, 2*np.pi, dkappa)
        self.prob_mat = None
        self.log_prob_mat = None
        self.update_prob_mat(np.array([]),np.array([])) # Instantiate just using epsilon padding

    def boundpin_RectBivarSpl(self, prax, thetaax, intensity_p_theta):
        """
        Bivariate Spline function tailored for polar coordinates:
        * Theta dimension: Periodic boundary condition;
        * Pr dimension: pins at the boundary values;
        """
        thetaax_ext = np.append(thetaax, thetaax[0]+np.pi*2)
        I0_ext = np.concatenate([intensity_p_theta, intensity_p_theta[:,:1]], axis=1) # circ-pad along theta
        I0spl = RectBivariateSpline(prax, thetaax_ext, I0_ext, kx=1, ky=2)
        # val_p_underflow = intensity_p_theta[0].mean()
        # val_p_overflow = intensity_p_theta[-1].mean()
        val_p_underflow = UnivariateSpline(thetaax_ext, I0_ext[0], k=2,s=0)
        val_p_overflow = UnivariateSpline(thetaax_ext, I0_ext[-1], k=2,s=0)
        eps = min(intensity_p_theta[0].mean(), 
                  intensity_p_theta[-1].mean()) / 10
        def bp_spl(p, theta):
            orig = I0spl(p, theta, grid=False)
            mu, mo = (p<min(prax)), (p>max(prax))
            orig[mu] = val_p_underflow(theta[mu])
            orig[mo] = val_p_overflow(theta[mo])
            orig = np.maximum(orig, eps)
            return orig
        return bp_spl
    
    def update_prob_mat(self, theta_list, tof_list):
        ps_new = []
        thetas_new = []
        t0 = time.time()
        for theta in self.theta_axis:
            theta_filt = np.isclose(theta_list, theta)
            p = self.t2p.tof_vals_2_Pvals(tof_list[theta_filt], int(theta))
            ps_new.append(p)
            thetas_new.append(np.ones(len(p))*theta)
        t1 = time.time()
        print("update prob mat momentum conversion time: ", t1-t0)

        ps_new = np.concatenate(tuple(ps_new))
        theta_list = np.concatenate(tuple(thetas_new))


        hist_new,_,_ = np.histogram2d(ps_new, theta_list.astype(float), bins=[self.paxis_hist, self.theta_axis_hist])
        self.goose_hist += hist_new

        md0 = self.boundpin_RectBivarSpl(self.paxis, 
                            np.deg2rad(self.theta_axis), 
                            self.goose_hist)

        self.prob_mat = np.zeros((len(self.ks), len(self.paxis), len(self.theta_axis)))
        for i, k in enumerate(self.ks):
            for j, kappa in enumerate(self.kappas):
                tt, pp = np.meshgrid(self.theta_axis, self.paxis)
                pp, tt = self.displace(pp, np.deg2rad(tt), k, kappa)
                DI_theta_p = md0(pp.ravel(), tt.ravel()).reshape(tt.shape)
                self.prob_mat[i] += DI_theta_p

        if self.verbose:
            plt.figure()
            plt.pcolormesh(self.theta_axis, self.paxis, self.goose_hist)
            plt.xlabel('Angle (degrees)')
            plt.ylabel('Radial momentum (a.u.)')
            plt.colorbar()
            plt.show()

        if self.verbose:
            plt.figure()
            plt.pcolormesh(self.theta_axis, self.paxis, self.prob_mat[5]-self.prob_mat[0])
            plt.xlabel('Angle (degrees)')
            plt.ylabel('Radial momentum (atomic u.)')
            plt.colorbar()
            plt.show()

        self.log_prob_mat = np.log(self.prob_mat)
        
    def estimate_streak(self, theta_list, tof_list):
        ps_new = []
        thetas_new = []
        t0 = time.time()
        for theta in self.theta_axis:
            theta_filt = np.isclose(theta_list, theta)
            p = self.t2p.tof_vals_2_Pvals(tof_list[theta_filt], int(theta))
            ps_new.append(p)
            thetas_new.append(np.ones(len(p))*theta)
        t1 = time.time()
        print("estimate streak momentum conversion time: ", t1-t0)

        ps_new = np.concatenate(tuple(ps_new))
        theta_list = np.concatenate(tuple(thetas_new))
        
        hist,_,_ = np.histogram2d(ps_new, theta_list.astype(float), bins=[self.paxis_hist, self.theta_axis_hist])

        likely = (self.log_prob_mat*hist[None, :, :]).sum(axis=(1,2))

        if self.verbose:
            plt.figure()
            plt.plot(self.ks, likely)
            plt.xlabel('Streak magnitude (atomic u.)')
            plt.ylabel('Likelihood (arb. u.)')
            plt.show()
        
        fit_k = self.ks[np.argmax(likely)]
        return fit_k
        
    def displace(self, pr, theta, kamp, kappa):
        """ convert vector p to vector p-k in polar coordinates """
        qx = pr * np.cos(theta) - kamp * np.cos(kappa)
        qy = pr * np.sin(theta) - kamp * np.sin(kappa)
        q = np.hypot(qx, qy)
        theda = np.arctan2(qy, qx) % (2*np.pi)
        return q, theda

    def parse_tofhits(tof_hits, ports, mt2p):
        p_hits, theta_hits = [], []
        for tof_hit_port, port in zip(tof_hits, ports):
            tof_vals = tof_hit_port[tof_hit_port>0]
            p_vals = mt2p.tof_vals_2_Pvals(tof_vals, port)
            in_ROI = p_vals < mt2p.P_bins[-1] +mt2p.dP
            in_ROI = in_ROI & (p_vals > mt2p.P_bins[0])
            p_vals = p_vals[in_ROI]
            p_hits.extend(list(p_vals))
            theta_hits.extend([port]*len(p_vals))
        p_hits = np.asarray(p_hits)
        theta_hits = np.deg2rad(np.asarray(theta_hits))
        vecp_hits = [p_hits, theta_hits]
        return vecp_hits