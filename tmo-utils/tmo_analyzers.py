import numpy as np
from collections import OrderedDict

from abc import ABC, abstractmethod

import scipy.optimize as spo
from scipy.ndimage.filters import gaussian_filter
from scipy.ndimage import convolve1d
import os
import sys

sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
          "..")
          )

from tmo_utils.atm_utils import gauss, det_atm_step
from tmo_utils.tmo_ana_tools import fzp_analyze_v2, rm_period_pattern
from tmo_utils.tmo_ana_tools import FEXpad_peaks2hits, fzp_analyze_v2, cfd_calc

from tmo_utils.mrco_t2e import MRCOT2E, MRCOT2P


class ATMAnalyzer:
    """
    Analyzer for the Arrival Time Monitor
    
    Parameters:
    -----------
    gauss_sgm:int      Sigma of the Gaussian-blurring kernel
    dark_baseline:[int|float]  A lower bound of dark baseline, i.e. when IR is off. 
    roll_rate:float
    edge_rising:bool   Polarity of the edge of interest. Is it a rising edge?
    roi:slice          Region of interest for edge-finding. Only for edge-finding. The returned reflectivity contrast is still in full measured range
    evt_mistime:int    indicates mistimed or not
    evt_IRon:int       indicates IR intensity on/off, rather than on-time or mistimed
    min_xgmd:float     Minimal xgmd to regard x-ray as ON
    ROI_IRcutoff:float  Quantile of the cutoff threshold relative to the peak-to-peak range of the
                        IR-only background. Below this cutoff threshold, we no longer regard the pixels
                        as illuminated by the IR beam.
    dead_roi: list      A list of 2-tuples specifying the dead regions
    """
    
    def __init__(self, gauss_sgm, dark_baseline, roll_rate=0.1,
                 edge_rising=True, roi=slice(None),
                 evt_mistime=None, evt_IRon=None, min_xgmd=0, 
                 ROI_IRcutoff=0.05, dead_roi=[]):
        
        self._gauss_sgm = gauss_sgm
        self._dark = dark_baseline
        self.__bg = None # Profile of the incident IR
        self._sm_kernel = gauss(5*gauss_sgm, gauss_sgm)
        self.roi = roi
        self._polarity = 1 if edge_rising else -1
        self._epsIR = 2 
        # Single shot Pirahna has a noise level of 2 rms, thus the denominator in reflectivity contrast is clipped at 2 from below
        self.roll_rate = roll_rate
        
        # Event codes. Leave as None if don't care or not enabled
        self._evt_mistime = evt_mistime
        self._evt_IRon  = evt_IRon
        self._min_xgmd = min_xgmd
        
        # noise profile
        self.__noise_meansq_x = None
        self.__bg_count = 0
        self._IRcutoff = ROI_IRcutoff
        

        # exclusion regions
        self.dead_roi = [slice(*d) for d in dead_roi]
        
    def is_background(self, xrayON, evtcode, xgmd=None, im=None):
        """
        Determine whether a shot is IR background for ATM or not
        logic:  ((not xrayON) or is_mistimed) and laserON
        where laserON:bool is determined by two conditions:
            1. if self._evt_IRon is provided: evtcode[evt_ir_on] indicates condition 1 is satisfied
            AND 2. if im is provided: the average IR profile > 0.2x the average background. If the background has never been seen yet, then condition 2 is also satisfied.
        """
        if xgmd is not None:
            xrayON = xrayON and xgmd>self._min_xgmd
        ir_only = (not xrayON)
        if self._evt_mistime is not None:
            is_goose = evtcode[self._evt_mistime] > 0.5
            ir_only = ir_only or is_goose
        laserON = True # first assume the IR laser is ON
        # Condition 1
        if self._evt_IRon is not None: # if this is provided, check the event code
            laserON = evtcode[self._evt_IRon] > 0.5
        # Condition 2
        if im is not None and self.__bg is not None:
            laserBright = im[self.roi].mean() - self._dark > 0.2 * (self.__bg[self.roi].mean() - self._dark)
            laserON = laserON and laserBright 
        return ir_only and laserON

    def update_background(self, im, along_w_noise=True):
        if along_w_noise:
            self.update_noise_profile(im)
        if self.__bg is None:
            self.__bg = im.astype('d')
            return
        rate = max(self.roll_rate, 1.0/(self.__bg_count+1))
        self.__bg *= 1-rate
        self.__bg += im * rate
        self.__bg_count += 1
        return

    def analyze(self, im):
        """
        Analyze the atm image

        Parameters:
        ------------
        im: int, Image to analyze
        """
        Rc = self.calc_Rc(im)    
        edge_pos, edge_h = self.detect_edge(Rc)
        #TODO: add SNR calc
        edge_snr = edge_h / self.local_noise(edge_pos)
        return edge_pos, edge_h, edge_snr, Rc
    
    def calc_Rc(self, im):
        """
        Calculate the 1D reflectivity contrast
        """
        if self.__bg is None:
            return np.ones_like(im.astype('d'))
        reflection = np.maximum(im.astype('d') - self._dark, 0)
        incidence = np.maximum(self.__bg - self._dark, self._epsIR)
        return reflection / incidence
    
    def detect_edge(self, Rc):
        """
        Wrapper of function det_atm_step
        Parameter
        ------------
        Rc: 1D reflectivity contrast
        """
        edge_pos, edge_h = det_atm_step(Rc, self._sm_kernel, 
                                        self._polarity, self.roi, 
                                        debug=False, dead_rois=self.dead_roi)
        return edge_pos, edge_h

    def local_noise(self, position):
        pround = int(np.round(position))
        return np.sqrt(self.__noise_meansq_x[pround])
        
    def update_noise_profile(self, im):
        Rc = self.calc_Rc(im)
        nois = Rc - convolve1d(Rc, self._sm_kernel, mode='reflect')
        rate = max(self.roll_rate, 1.0/(self.__bg_count+1))
        new_profile = convolve1d(nois**2, 
                                 self._sm_kernel[::2], 
                                 mode='reflect') 
        if self.__bg is None:
            self.__noise_meansq_x = new_profile
            return
        self.__noise_meansq_x *= 1-rate
        self.__noise_meansq_x += new_profile * rate
        return

    def identify_roi(self, ROI_IRcutoff:float=None):
        """
        Identify edge-finding ROI according to a relative cutoff on the IR
        ROI_IRcutoff:float, quantile of the cutoff threshold relative to the peak-to-peak range of the
                         IR-only background
                         Below this cutoff threshold, we no longer regard the pixels
                         as illuminated by the IR beam.
        This method does NOT update self.roi, but only return the identified ROI
        Return
        ------
        roi:slice, a slice object spanning over all illuminated pixels. This range may also include pixels below the threshold, when the IR profile is highly non-uniform.
        """
        if self.__bg is None:
            return slice(None)
        if ROI_IRcutoff is not None:
            self._IRcutoff = ROI_IRcutoff
        IRonly = convolve1d(self.__bg - self._dark, 
                             self._sm_kernel[::2], mode='reflect') 
        IRonly = np.maximum(IRonly, 0)
        thres = self._IRcutoff * IRonly.ptp() + IRonly.min()
        # The threshold needs to be >= the noise in the Rc * epsilon
        ref_noise = self._epsIR * self.noise_x + IRonly.min()
        thres = np.maximum(ref_noise, thres)
        abv_idc = np.where(IRonly>thres)[0]
        if abv_idc.size < 2:
            raise RuntimeError(f"Threshold too high: Less than 2 pixel exceeds the thres. ptp(IRonly)={IRonly.ptp()}. Reduce ROI_IRcutoff when creating atm_analyzer.")
        return slice(abv_idc[0], abv_idc[-1]+1)
    
    @property
    def bg(self):
        return self.__bg

    @property
    def bg_count(self):
        return self.__bg_count

    @property
    def noise_x(self):
        if self.__noise_meansq_x is None:
            return 0
        return np.sqrt(self.__noise_meansq_x)

    @property
    def dark(self):
        return self._dark

    def set_bg(self, bg=None, noise2_x=None):
        """
        Hard reset of the IRonly background and the noise.
        Useful in post analysis, e.g. preview a small amount of shots to provide a stable background, such that the early few hundreds of shots are processed accurately as well.
        """
        self.__bg = bg
        self.__noise_meansq_x = noise2_x
        self.__bg_count = 0
        return
        
    @property
    def export_state(self,):
        roi_explicit = [self.roi.start, self.roi.stop]
        if roi_explicit[0] is None:
            roi_explicit[0] = 0
        if roi_explicit[1] is None:
            if self.bg is not None:
                roi_explicit[1] = self.bg.size
            else:
                roi_explicit[1] = 2048
        out = dict(gsgm=self._gauss_sgm, dark=self._dark, 
                   polarity=self._polarity,
                   smknl=self._sm_kernel, xgmd_min=self._min_xgmd,
                   bg_rollrate=self.roll_rate, roi=roi_explicit,
                   bg=self.bg, noise_rms=self.noise_x,
                   efinder_IRcutoff=self._IRcutoff,
                   dead_roi=[(d.start,d.stop) for d in self.dead_roi])
        return out
                   

class MRCOStreakBase(ABC):
    '''
    Abstract class for streak finding, cannot be instantiated directly

    Creating a new child class is easy, you just need to initialize this parent class by running super().__init__(rej_tofs=rej_tofs, tof_cents=tof_cents, t0s=t0s), then you need to include a streak_single method.
    The streak single method needs to take an s and cut_frac argument, which will then call the parse_hit parent method. From there you can make it do whatever it needs to.
    '''
    def __init__(self, rej_tofs:list, tof_cents:np.ndarray):
        self.rej_tofs = rej_tofs
        self.tof_cents = tof_cents
        # self.__t0s = t0s
        # self.__t0_inds = [np.argwhere(self.__t0s[i] == self.tof_cents) for i in range(len(self.__t0s))]

        self.tofs = np.array([i for i in np.arange(0, 360, 22.5).astype(int) if i not in self.rej_tofs])
        self.rads = np.deg2rad(self.tofs)

    def parse_hit(self, s:list[np.ndarray], roi:tuple, cut_frac:float=0.1) -> tuple[np.ndarray, np.ndarray]:
        '''
        Takes a shot and rearranges arrays into hits and theta arrays (flattens arrays) then throws out outliers based on the cut_frac

        Inputs
            s (list of np.arrays): list (number of not rejected ToFs) of time arrays corresponding to a given shot
            roi (tuple): tuple corresponding to appropriate roi
            cut_frac (float): fraction of outlier shots to throw away

        Returns
            p_hits (np.array): array of surviving hits
            theta_hits (np.array): tofs corresponding to p_hits
        '''

        #Instantiate output arrays
        p_hits, theta_hits = [], []

        #Create hit and theta arrays by filtering on ROI in shot
        for i, rad in enumerate(self.rads):
            hits = s[i][(s[i] > roi[0]) & (s[i] < roi[-1])]
            p_hits += list(hits)
            theta_hits += [rad for j in hits]

        p_hits = np.array(p_hits)
        theta_hits = np.array(theta_hits)

        #Make sure array isn't empty
        if p_hits.shape[0] == 0:
            return np.array([]), np.array([])

        #Throw out outliers based on cut_frac
        distances = np.zeros_like(p_hits)

        for i, uth in enumerate(self.rads):
            idx = theta_hits == uth

            #Can't take mean of empty slice so need to skip if empty
            if p_hits[idx].shape[0] != 0:
                pmean = np.mean(p_hits[idx])
                distances[idx] = abs(p_hits[idx] - pmean)
            else:
                continue

        npart = int(cut_frac*len(p_hits))
        idx_keep = np.argsort(distances)[:-npart]

        return p_hits[idx_keep], theta_hits[idx_keep]

    @abstractmethod
    def streak_single(self, **args):
        '''
        Placeholder streak finder method for child classes
        '''
        raise NotImplementedError('Need to instantiate a child class')


    # @property
    # def t0s(self):
    #     return self.__t0s

    # @t0s.setter
    # def t0s(self, val:np.ndarray):
    #     '''
    #     Setter for t0s that adjusts the inds accordingly
    #     '''
    #     self.__t0_inds = [np.argwhere(val[i] == self.tof_cents) for i in range(len(val))]
    #     self.__t0s = val


class StreakRiver(MRCOStreakBase):
    '''
    Streak Finder class utilizing River's streak finder procedure. Briefly, streaking angles and amplitudes are used to apply a momentum kick to an unstreaked distribution and the residual with the experimental data is minimized.
    '''
    def __init__(self, spline, pspec:list, pROI:tuple, R, rej_tofs:list, tof_cents:np.ndarray, t0_path:str, alpha_path=None):
        super().__init__(rej_tofs=rej_tofs, tof_cents=tof_cents)
        self.spline = spline
        self.pspec = pspec
        self.pROI = pROI
        self.__R = R
        if alpha_path is None:
            alpha_path = MRCOT2E._DEFAULT_CALIB
        self.alpha = alpha_path

        self.tof_left_bin = self.tof_cents - 0.5*np.diff(self.tof_cents)[0]
        self.T2P_attr = MRCOT2P(self.tof_left_bin, self.pspec, self.__R, self.alpha, t0_path=t0_path)

        self.__streaked_photoline = lambda th, p, kamp, kangle: self.spline.ev(th, p-kamp*np.cos(th-kangle))

    def T2P_single(self, times:np.ndarray, tof:int) -> np.ndarray:
        '''
        Convert a single shot to momentum

        Inputs
            times (np.array): array of time of flights to be converted
            tof (int): tof from which you are converting data

        Returns
            np.array: momentum values
        '''
        return self.T2P_attr.tof_vals_2_Pvals(times, tof, self.__R)

    def streak_single(self, s:list[np.ndarray], cut_frac:float=0.1, conv2p:bool=False, min_hits:int=15) -> tuple[float, float, float, float]:
        '''
        Single shot Streak Finder using River's method

        Inputs
            s (list of np.arrays): list (number of not rejected ToFs) of time arrays corresponding to a given shot
            cut_frac (float, optional): fraction of shots to reject as outliers (default is 0.1)
            conv2p(bool, optional): if True then converts s to momentum (default is False)
            min_hits (int, optional): must have greater than this number of hits across all ToFs, otherwise returns 0 (default is 15)

        Returns
            float: streaking amplitude
            float: streaking angle
            float: not implemented
            float: not implemented
        '''

        #Convert to momentum if you aren't looking at tabulated data
        if conv2p:
            s = [self.T2P_single(s[i], tof) for i, tof in enumerate(self.tofs)]

        #parse the hits by selecting your ROI and rejecting outliers
        ps, ths = self.parse_hit(s, self.pROI, cut_frac)

        #Check for minimum number of counts
        if (len(ps) > min_hits):
            #Optimization routine
            loss_func = lambda inputs: -np.mean(np.sort(self.__streaked_photoline(ths, ps, *inputs)))
            soln = spo.minimize(loss_func, x0 = [0.01, np.random.uniform(-2*np.pi*0, 2*np.pi, 1)[0]],
                                bounds = ((0,0.2), (-2*np.pi*0, 2*np.pi)), method='nelder-mead')

            return *soln.x, 0.0, 0.0
        else:
            return 0.0, 0.0, 0.0, 0.0

    @property
    def R(self):
        return self.__R

    @R.setter
    def R(self, val):
        print(f'Changing Retardation from {self.__R} to {val}')
        self.T2P_attr = MRCOT2P(self.tof_left_bin, self.pspec, val, self.alpha)
        self.__R = val
        print('Removing Momenta Array')
        self._StreakingArray = None
