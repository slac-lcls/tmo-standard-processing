import numpy as np
from collections import OrderedDict

from abc import ABC, abstractmethod

import scipy.optimize as spo
from scipy.ndimage.filters import gaussian_filter
from scipy.ndimage import convolve1d

from .atm_utils import gauss, det_atm_step
from .tmo_ana_tools import fzp_analyze_v2, rm_period_pattern
from .tmo_ana_tools import FEXpad_peaks2hits, fzp_analyze_v2, cfd_calc

from .mrco_t2e import MRCOT2E, MRCOT2P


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
                   
class FZPAnalyzer:
    """
    Analyzer for FZP X-ray spectrometer
    """
    def __init__(self, margin, pattern_period=8, midpoint=1024,
                 roi=slice(None), hwhm=200):
        if isinstance(roi, slice):
            self.roi = roi
        elif len(roi) >= 2:
            self.roi = slice(roi[0], roi[-1])
        else:
            raise ValueError(f"{roi} cannot be parsed as an ROI")
        self._pperiod = pattern_period
        self._margin = (margin // pattern_period) * pattern_period
        self._midpoint = midpoint
        self._com_hwhm = hwhm

    def rm_pattern(self, raw_spec, inplace=True):
        """
        Parameters
        ----------
        raw_spec: np.1darray must be raw and full, with dark regions on both ends
        inplace:bool 
        """
        spec = raw_spec
        marg = self._margin
        midpoint = self._midpoint
        half1 = rm_period_pattern(spec[:midpoint], spec[:marg], self._pperiod, inplace=inplace)
        half2 = rm_period_pattern(spec[midpoint:], spec[midpoint*2-marg:], self._pperiod, inplace=inplace)
        if not inplace:
            return np.concatenate([half1, half2])
        return spec

    def calc_com(self, spec):
        spec_copy = spec.copy()[self.roi]
        spec_copy = spec_copy.reshape(-1, spec_copy.shape[-1])
        _, _, _, fzp_com_pix, _ = fzp_analyze_v2(spec_copy, hwhm=self._com_hwhm)
        return fzp_com_pix + self.roi.start

    @property
    def export_state(self,):
        roi_explicit = [self.roi.start, self.roi.stop]
        if roi_explicit[0] is None:
            roi_explicit[0] = 0
        if roi_explicit[1] is None:
            roi_explicit[1] = 2* self._midpoint
        out = dict(roi=roi_explicit)
        for attrname in ["_pperiod", "_margin", "_midpoint", "_com_hwhm"]:
            ky = attrname.strip("_")
            out[ky] = getattr(self, attrname)
        return out


class Timing():
    def __init__(self, run):
        self.det = run.Detector('timing')

    def get_data(self, event):
        data_dict=OrderedDict()
        data_dict['event_codes']=self.det.raw.eventcodes(event)
        data_dict['destination']=self.det.raw.destination(event)
        return data_dict

# class GasDet():
#     def __init__(self, run, epics=True, corr_list=100, bins=None):
#         self.gmd = run.Detector('gmd')
#         self.xgmd = run.Detector('xgmd')
#         self._gmd_list = np.zeros(corr_list)
#         self._xgmd_list = np.zeros(corr_list)
#         self._nevent = 0
#         self._epics = epics
#         if epics:
#             self.gmd_avg = run.Detector('gmd_AvgPulseIntensity')
#             self.xgmd_avg = run.Detector('xgmd_AvgPulseIntensity')
#             self._gmd_avg_list = np.zeros(corr_list)
#             self._xgmd_avg_list = np.zeros(corr_list)
        
#         self._bins = bins
#         if bins is not None:
#             self.gmd_hist = np.zeros_like(bins)
        
#     def get_data(self, event):
#         gmd_data = self.gmd.raw.milliJoulesPerPulse(event)
#         xgmd_data = self.xgmd.raw.milliJoulesPerPulse(event)
#         self._gmd_list[self._nevent] = gmd_data
#         self._xgmd_list[self._nevent] = xgmd_data        

#         if self._epics: 
#             gmd_avg = self.gmd_avg(event)
#             xgmd_avg = self.xgmd_avg(event)
#             self._gmd_avg_list[self._nevent] = gmd_avg_data
#             self._xgmd_avg_list[self._nevent] = xgmd_avg_data
#         else:
#             gmd_avg = None
#             xgmd_avg = None
        
#         self._nevent = (self._event + 1) % 100

#         if self._bins is not None:
#             gmd_bin = digitize(gmd_data, self._bins)
#             self.gmd_hist[gmd_bin]+=1
#         else:
#             gmd_bin = 0;
            
#         return gmd_data, xgmd_data, gmd_avg, xgmd_avg, gmd_bin
        
#     def corrcoef(self, type):
#         match type:
#             case 'gx':
#                 out = np.corrcoef(self._gmd_list, self._xgmd_list)
#             case 'gga':
#                 out = np.corrcoef(self._gmd_list, self._gmd_avg_list)
#             case 'gxa':
#                 out = np.corrcoef(self._gmd_list, self._xgmd__avg_list)
#             case 'xga':
#                 out = np.corrcoef(self._xgmd_list, self._gmd__avg_list)
#             case 'xxa':
#                 out = np.corrcoef(self._xgmd_list, self._xgmd_avg_list)
#             case 'gaxa':
#                 out = np.corrcoef(self._gmd_avg_list, self._xgmd_avg_list)
#             case _:
#                 out = None
                
#         return out



class EventProcessor():

    '''
    Generalized event processor that wraps utilities for ATM, FZP, and Padded Fex hit finding algorithm analysis
    '''

    def __init__(
        self,
        atm_analyzer,
        hsd_hf_analyzers,
        tmo_dest,
        duck_seq,
        goose_seq,
        perform_ATM_q,
        perform_hf_q,
        perform_fzp_cc_q = True,
        fft_roi = slice(None),
        perform_fzp_fft = False,
        perform_fzp_autocorr = False,
        perform_tptc_conversion = False,
        tptc_cnfg = None,
        process_wav8 = False,
        wav8_hsd_slct = None,
        hsd_slct = None

    ):

        self.atm_analyzer = atm_analyzer
        self.hsd_hf_analyzers = hsd_hf_analyzers
        self.tmo_dest = tmo_dest

        self.perform_ATM_q = perform_ATM_q
        self.perform_hf_q = perform_hf_q

        self.duck_seq = duck_seq
        self.goose_seq = goose_seq

        self.fzp_ana = FZPAnalyzer(margin=200, pattern_period=8, midpoint=1024,
                      roi=(0, 2043), hwhm=0)
        
        self.fft_roi = fft_roi

        self.perform_fzp_cc_q = perform_fzp_cc_q 
        self.perform_fzp_fft = perform_fzp_fft
        self.perform_fzp_autocorr = perform_fzp_autocorr

        self.perform_tptc_conversion = perform_tptc_conversion
        self.tptc_cnfg = tptc_cnfg

        self.process_wav8 = process_wav8
        self.wav8_hsd_slct = wav8_hsd_slct
        self.hsd_slct = hsd_slct
        
        if perform_tptc_conversion:
            conv_matrix = np.array([[1,1],[tptc_cnfg['m_pu'], tptc_cnfg['m_pr']]])
            self.tptc_inv = np.linalg.inv(conv_matrix)


    def process_smd_dict(self, data):


        xrays_on_q = np.bool_(all([data[codes[0]][codes[1]] if codes[0]=="evr" else data[codes[0]]==codes[1] for codes in self.tmo_dest]))

        # FZP analysis
        if self.perform_fzp_cc_q:
            data['fzp'] = self.fzp_ana.rm_pattern(data['fzp'].astype(np.float32), inplace=True)

        # ATM analysis

        if self.perform_ATM_q:
            
            data["imtt"] = data["imtt"].astype(float)

            if self.atm_analyzer.bg is None:
                epos, eheight, esnr, r_contra = -1, -1, -1, -1*np.ones_like(data["imtt"])
            else:
                epos, eheight, esnr, r_contra = self.atm_analyzer.analyze(data["imtt"])
            
            is_bg = self.atm_analyzer.is_background(xrays_on_q, data['evr'], im=data["imtt"])

            if is_bg:
                if np.sum(data["imtt"])> 0:
                    if self.atm_analyzer.bg is None:
                        print("ATM background initialized")

                    self.atm_analyzer.update_background(data["imtt"])

                    
                    if (1 / (self.atm_analyzer.bg_count + 1) < self.atm_analyzer.roll_rate):
                        self.atm_analyzer.roi = self.atm_analyzer.identify_roi()

            r_contra_filt = gaussian_filter(r_contra, 3)

            data.update(
                {
                    "atm_epos": epos,
                    "atm_eheight": eheight,
                    "atm_esnr": esnr,
                    "atm_r_contra": r_contra,
                    "atm_r_contra_filt": r_contra_filt,
                    "atm_is_bg": is_bg,
                    "atm_bkg": self.atm_analyzer.bg,
                    "atm_r_contra_mean": r_contra[self.atm_analyzer.roi].mean()
                }
            )

        
        
        duck_q = np.bool_(all([data[codes[0]][codes[1]] if codes[0]=="evr" else data[codes[0]]==codes[1] for codes in self.duck_seq]))
        goose_q = np.bool_(all([data[codes[0]][codes[1]] if codes[0]=="evr" else data[codes[0]]==codes[1] for codes in self.goose_seq]))
        
        # remove the hsd channels that are not in the hsd_chans list
        if self.hsd_slct:

            rm_chans = set(data["hsd_padded"].keys()).difference(self.hsd_slct)
            data["hsd_padded"] = OrderedDict(
              (k, v) for k, v in data["hsd_padded"].items() if k not in rm_chans
            )

        if self.perform_hf_q:
            # hsd_hf = dict()
            hsd_hf_times,hsd_hf_heights, hsd_fex_max = dict(),dict(),dict()

            for key,vals in data["hsd_padded"].items():


                tpk,prp,wf_processed = self.hsd_hf_analyzers(vals)
                
                data["hsd_padded"][key][0] = wf_processed
                hsd_fex_max[key] = np.max(data["hsd_padded"][key][0])
                hsd_hf_times[key] = tpk
                hsd_hf_heights[key] = prp['peak_heights']

                data.update({"hsd_fex_max_"+str(key): hsd_fex_max[key]})
                data.update({"var_hsd_hf_times_"+str(key): hsd_hf_times[key]})
                data.update({"var_hsd_hf_heights_"+str(key): hsd_hf_heights[key]})
                data.update({"hsd_padded_"+str(key): data["hsd_padded"][key][0]})

            data.update(
                {
                    "var_hsd_hf_times" : hsd_hf_times,
                    "var_hsd_hf_heights" : hsd_hf_heights,
                    "hsd_fex_max" : hsd_fex_max
                             })        


        data.update(
            {
                "duck_q" : duck_q,
                "goose_q" : goose_q
            }
        )

        if 'gmd_energy' in data.keys():
            data.update(
                {
                    "gmd_energy": data["gmd_energy"]*1000.0,
                }
            )

        if 'xgmd_energy' in data.keys():
            data.update(
                {
                    "xgmd_energy": data["xgmd_energy"]*1000.0,
                }
            )

        if self.process_wav8:

            for chan in self.wav8_hsd_slct:

                data["wav8"][chan] = data["wav8"][chan] - np.min(data["wav8"][chan])
                data.update({"wav8_wf_"+str(chan): data["wav8"][chan]})
                data.update({"wav8_zc_"+str(chan): cfd_calc(data["wav8"][chan])})
                data.update({"wav8_pk_"+str(chan): np.argmax(data["wav8"][chan])})

        if self.perform_fzp_fft:
            data['fzp_fft'] = np.abs(np.fft.rfft(data['fzp'][self.fft_roi]))
            data['fzp_fft_sq'] = data['fzp_fft']**2

        if self.perform_fzp_autocorr:
            data['fzp_autocorr'] = np.correlate(data['fzp'][self.fft_roi], data['fzp'][self.fft_roi], mode='same')

        if self.perform_tptc_conversion:
            data['xgmd_e'] = data['xgmd_e1'] + data['xgmd_e2']
            gmd_xgmd = np.array([data['gmd_e'], data['xgmd_e']])
            pump_probe = self.tptc_inv @ gmd_xgmd
            data['tptc_1'] = pump_probe[0]
            data['tptc_2'] = pump_probe[1]

        return data


class AccumulateData():

    def __init__(self,edges):

        self.edges = edges
        self.bins = 0.5*(edges[:-1]+edges[1:])
        
        self.data = np.array([])
        # self.data_dist = np.zeros_like(self.bins)
    
    def accumulate_data(self,new_data):

        self.data = np.append(self.data,new_data)


    def return_data(self):

        return self.data

    def return_bins(self):

        return self.bins

    

    def bin_data(self,data=None,bins=None):
        
        if bins is None and data is None: # bin the data on the original bins
            bins = self.bins
            data = self.data
            accum = 1
            data_dist = np.zeros_like(bins)
            np.add.at(data_dist, np.digitize(data, bins)-1, accum)

            return {'bins': bins, 0: data_dist}
        
        else: # bin the data on another metric for correlation
            accum = self.data
            data_dist = np.zeros_like(bins)
            data_dist_bins = np.zeros_like(bins)
            np.add.at(data_dist, np.digitize(data, bins)-1, accum)
            np.add.at(data_dist_bins, np.digitize(data, bins)-1,1)

            return {'bins': bins, 0: data_dist, 1: data_dist_bins}

    def clear_data(self):

        self.data = np.array([])

class StreakBase(ABC):
    '''
    Abstract class for streak finding, cannot be instantiated directly

    Creating a new child class is easy, you just need to initialize this parent class by running super().__init__(rej_tofs=rej_tofs, tof_cents=tof_cents, t0s=t0s), then you need to include a streak_single method.
    The streak single method needs to take an s and cut_frac argument, which will then call the parse_hit parent method. From there you can make it do whatever it needs to.
    '''
    def __init__(self, rej_tofs:list, tof_cents:np.ndarray, t0s:np.ndarray):
        self.rej_tofs = rej_tofs
        self.tof_cents = tof_cents
        self.__t0s = t0s
        self.__t0_inds = [np.argwhere(self.__t0s[i] == self.tof_cents) for i in range(len(self.__t0s))]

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


    @property
    def t0s(self):
        return self.__t0s

    @t0s.setter
    def t0s(self, val:np.ndarray):
        '''
        Setter for t0s that adjusts the inds accordingly
        '''
        self.__t0_inds = [np.argwhere(val[i] == self.tof_cents) for i in range(len(val))]
        self.__t0s = val


class StreakRiver(StreakBase):
    '''
    Streak Finder class utilizing River's streak finder procedure. Briefly, streaking angles and amplitudes are used to apply a momentum kick to an unstreaked distribution and the residual with the experimental data is minimized.
    '''
    def __init__(self, spline, pspec:list, pROI:tuple, R, rej_tofs:list, tof_cents:np.ndarray, t0s:np.ndarray, alpha_path=None):
        super().__init__(rej_tofs=rej_tofs, tof_cents=tof_cents, t0s=t0s)
        self.spline = spline
        self.pspec = pspec
        self.pROI = pROI
        self.__R = R
        if alpha_path is None:
            alpha_path = MRCOT2E._DEFAULT_CALIB
        self.alpha = alpha_path

        self.tof_left_bin = self.tof_cents - 0.5*np.diff(self.tof_cents)[0]
        self.T2P_attr = MRCOT2P(self.tof_left_bin, self.pspec, self.__R, self.alpha)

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
                                bounds = ((0,0.08), (-2*np.pi*0, 2*np.pi)), method='nelder-mead')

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
