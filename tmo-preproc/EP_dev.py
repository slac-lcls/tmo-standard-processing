import numpy as np
import psana as ps
import scipy.signal as sps

from collections import OrderedDict
from abc import ABC, abstractmethod

from scipy.ndimage import gaussian_filter

import sys
import os

sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
          "..")
          )

from tmo_utils.tmo_analyzers import ATMAnalyzer

class AnalyzerBase(ABC):
    def __init__(self, psana_method, padding, break_bool):
        if not(isinstance(psana_method, list)):
            self.method = [psana_method]
            self.padding = [padding]
            self.break_bool = [break_bool]
        else:
            self.method = psana_method
            self.padding = padding
            self.break_bool = break_bool

    def check_damage(self, evt):
        output_list = []
        
        for method, break_bool, padding in zip(self.method, self.padding, self.break_bool):
            if isinstance(method(evt), type(None)):
                if break_bool:
                    output_list.append(None)
                else:
                    output_list.append(padding)
            else:
                output_list.append(method(evt))

        if None in [isinstance(i, type(None)) for i in output_list]:
            return None
        elif len(output_list) == 1:
            return output_list[0]
        else:
            return output_list

    @abstractmethod
    def process(self, evt):
        raise NotImplementedError('You need to create a process method')

    @property
    @abstractmethod
    def cnfg(self):
        raise NotImplementedError('You need to define a cnfg property')

class Timing_Analyzer(AnalyzerBase):
    def __init__(self,
                 #necessary arguments for instantiation: psana run object and det key name and whether to break
                 run, key,
                 #optional arguments
                 evrs = None, break_bool = True):

        #define config to be possibly called later
        self.__cnfg = {'key':key, 'break_bool':break_bool, 'evrs':evrs, 'analyzer':'Timing_Analyzer'}

        #save necessary parameters 
        self.key = key
        self.evrs = evrs

        if (self.key == 'eventcodes') and (self.evrs == None):
            raise ValueError('You need to specify what event codes to print')

        if self.key == 'eventcodes':
            self.preal = np.ones(288)*-1
        elif self.key == 'destination':
            self.preal = -1
        
        #Initialize psana detector
        psana_method = getattr(run.Detector('timing').raw, self.key)

        #Initialize base class with the psana methods
        super().__init__(psana_method, self.preal, break_bool)

    def process(self, evt):
        #instantiate data dictionary
        output_dict = {}

        #check the damage
        vals = self.check_damage(evt)

        #process event codes or destination
        if self.key == 'eventcodes':
            for evr in self.evrs:
                output_dict.update({'evr_'+str(evr): vals[evr]})
        elif self.key == 'destination':
            output_dict.update({'dest': vals})

        return output_dict

    @property
    def cnfg(self):
        return self.__cnfg  
        
class GMD_Analyzer(AnalyzerBase):
    def __init__(self, 
                 #necessary arguments for instantiation: psana run object and the dets key name and whether to break
                 run, key, 
                 #optional arguments
                 scale=1, break_bool=True):

        #define config to be possibly called later
        self.__cnfg = {'key':key, 'scale':scale, 'break_bool':break_bool, 'analyzer':'GMD_Analyzer'}

        #save necessary parameters
        self.key = key
        self.scale = scale
        self.preal = -1

        #parse key name
        det_name = key

        #check that the detector exists in DAQ ## ADD IN ALL ANALYZER CLASSES
        if det_name not in [i[0] for i in run.detinfo.keys()]:
            raise KeyError(f'{det_name}: detector not found in DAQ')

        #Get the right attribute to pull depending on run
        if int(run.expt[-2:]) >= 26:
            gmd_readout = 'energy'
        else:
            gmd_readout = 'milliJoulesPerPulse'

        #Initialize psana detector
        psana_method = getattr(run.Detector(det_name).raw, gmd_readout)

        #Initialize base class with the psana methods
        super().__init__(psana_method, self.preal, break_bool)

    def process(self, evt):
        #instantiate our output dictionary
        output_dict = {}

        #check the damage
        val = self.check_damage(evt)

        #if damaged and break_bool, then return None
        if val == None:
            return None

        #Find GMD
        output_dict.update({self.key: self.scale * val})

        return output_dict

    @property
    def cnfg(self):
        return self.__cnfg    
        
class scan_Analyzer(AnalyzerBase):
    
    def __init__(self,
                 run,key,
                 break_bool = True):

        self.key = key

        psana_methods,preal,break_bool = [],[],[]
        scaninfo = list(run.scaninfo.items())
        for i in range(2, len(scaninfo)):
            psana_methods.append(run.Detector(scaninfo[i][0][0]))
            preal.append(np.nan)
            break_bool.append(True)


        super().__init__(psana_methods, 
                         preal, 
                         break_bool)
    
    def process(self, evt):
        
        output_dict = {}

        detector_readout_values = self.check_damage(evt)

        if isinstance(detector_readout_values,type(None)):
            return None

        if not isinstance(detector_readout_values,type(list)):
            detector_readout_values = [detector_readout_values]

        for n,val in enumerate(detector_readout_values):
            output_dict.update({self.key+'_'+str(n) : val})

        return output_dict
        
    @property
    def cnfg(self):
        return self.__cnfg


class ATMAnalyzer_SMD(AnalyzerBase):
    def __init__(self,
                #necessary arguments for instantiation: psana run object and the dets key name
                 run,key,
                 #ATM configurations are necessary for edge finding (should edge finding even be mandatory?)
                 # could just plot it and not calculate the edge
                 ATMcnfg,
                 tmo_dest,
                break_bool = True,
                return_ATM_rc = False,
                return_all_data = False):
    
        self.return_ATM_rc = return_ATM_rc

        self.key = key
        
        det_name = self.key.replace('_','_piranha_')
    
        if  det_name not in [i[0] for i in run.detinfo.keys()]:
            raise KeyError('Dector not found in DAQ')


        self.tmo_dest = tmo_dest 
        
        # defining attributes
        self.atm_analyzer = ATMAnalyzer(**ATMcnfg)
    
        self.return_ATM_rc = return_ATM_rc
        self.return_all_data = return_all_data

        #preallocate 
        self.preal = np.ones(2048)*-1
        
        #Initialize psana detector either raw or padded based on key name
        psana_methods = [
                        run.Detector(det_name).raw.raw,
                        run.Detector('timing').raw.eventcodes,
                        run.Detector('timing').raw.destination
                        ]

        #Initialize base class with the psana methods
        super().__init__(psana_methods, 
                         [self.preal,-1,-1], 
                         3*[break_bool])
    
    def process(self,evt):

        output_dict = {}
        
        #check for damaged detectors
        detector_readout_values = self.check_damage(evt)
        
        if isinstance(detector_readout_values,type(None)):
            return None

        #Unpack the data
        imtt = detector_readout_values[0].astype(float)
        evrs = detector_readout_values[1]
        destination = detector_readout_values[2]

        #Use destination or event codes to dermine x-ray destination
        xrays_on_q = np.bool_(all([evrs[codes[1]] if codes[0]=="evr" else destination==codes[1] for codes in self.tmo_dest]))
        
        
        # Determine if shot is a background shot dependent on x-ray absense or event mistiming
        is_bg = self.atm_analyzer.is_background(xrays_on_q,evrs)
        if is_bg:
            if np.sum(imtt)> 0:
                if self.atm_analyzer.bg is None:
                    print("ATM background initialized")
                    
                self.atm_analyzer.update_background(imtt)
                    
                if (1 / (self.atm_analyzer.bg_count + 1) < self.atm_analyzer.roll_rate):
                    self.atm_analyzer.roi = self.atm_analyzer.identify_roi()

        # Pad if shot is background
        if self.atm_analyzer.bg is None:
            epos, eheight, esnr, r_contra = -1, -1, -1, -1*np.ones_like(imtt)
        else:
            epos, eheight, esnr, r_contra = self.atm_analyzer.analyze(imtt)
        
        r_contra_filt = gaussian_filter(r_contra, 3)

        # always return the scalar values ...
        output_dict.update(
            {
            self.key + "_epos": epos,
            self.key + "_eheight": eheight,
            self.key + "_esnr": esnr,
            })
        
        # flag whether you want to return the background-scaled trace ~ used for tabulated data validation
        if self.return_ATM_rc:
            output_dict.update({self.key + '_rc': r_contra})
            
        # flag whether you want to return all the background data ~ used for shared memory plotting
        if self.return_all_data:
            output_dict.update(
                {
                    self.key + "_r_contra": r_contra,
                    self.key + "_r_contra_filt": r_contra_filt,
                    self.key + "_is_bg": is_bg,
                    self.key + "_bkg": self.atm_analyzer.bg,
                    self.key + "_r_contra_mean": r_contra[self.atm_analyzer.roi].mean()
                }
            )

        return output_dict

    @property
    def cnfg(self):
        return self.__cnfg


class HSD_Analyzer(AnalyzerBase):
    def __init__(self, 
                 #necessary arguments for instantiation: psana run object and the dets key name and whether to break
                 run, key,
                 #below this are the optional arguments unpacked from the values in dets
                 invert_waveform, break_bool=True, channels=None, roi=(0,59400), return_waveform=False, hf_cnfg=None):

        #Define config to be possibly called later
        self.__cnfg = {'key':key, 'invert_waveform':invert_waveform, 'channels':channels, 'break_bool':break_bool, 'roi':roi, 'return_waveform':return_waveform, 'hf_cnfg':hf_cnfg, 'analyzer':'HSD_Analyzer'}
        
        #save necessary waveforms
        self.return_waveform = return_waveform
        self.hf_cnfg = hf_cnfg
        self.roi_inds = np.arange(*roi)
        self.key = key
        
        #Parse key name
        det_name = key.split('_')[0]+'_hsd'
        self.raw_padded = key.split('_')[-1]

        #check that detector exists in DAQ ## ADD IN ALL ANALYZER CLASSES
        if det_name not in [i[0] for i in run.detinfo.keys()]:
            raise KeyError(f'{det_name}: detector not found in DAQ')

        #set baselines and scalings
        if self.raw_padded == 'padded':
            self.baseline = float(run.Detector(det_name).raw._seg_configs()[0].config.user.fex.corr.baseline)
            self.scale = 16
        else:
            self.baseline = 2048.0
            self.scale = 1

        if invert_waveform:
            self.scale *= -1

        #if channels is none, we need to parse what channels exist in detector
        if channels == None:
            possible_channels = run.Detector(det_name).raw._seg_configs().keys()
            self.channels = [i for i in possible_channels]
        else:
            self.channels = channels

        #preallocate for all possible channels
        preal_single = np.ones(59400)*-1
        self.preal = {key: preal_single for key in possible_channels}
        
        #Initialize psana detector either raw or padded based on key name
        psana_method = getattr(run.Detector(det_name).raw, self.raw_padded)

        #Initialize base class with the psana methods
        super().__init__(psana_method, self.preal, break_bool)
    
    def process(self, evt):
        #instantiate our output dictionary
        output_dict = {}
        
        #Check the damage
        wf = self.check_damage(evt)

        #if damaged and break_bool, then return None
        if wf == None:
            return None

        for chan in self.channels:

            #read out the hsd data corresponding to the channel
            hsd_data = wf[chan]
            
            # process the waveform (baseline subtraction and/or FEX scaling)
            hsd_data_analog = self.scale * (hsd_data[0] - self.baseline)

            #filter on roi
            hsd_data_analog = hsd_data_analog[self.roi_inds]
            hsd_data_times = hsd_data['times'][self.roi_inds]

            #if we are returning waveform, add that to the output dictionary
            if self.return_waveform:
                output_dict.update({self.key+'_'+str(chan): hsd_data_analog})

            #add wf max
            output_dict.update({self.key+'_max_'+str(chan): np.max(hsd_data_analog)})

            if self.hf_cnfg != None:
                #hitfind
                hits, params = sps.find_peaks(hsd_data_analog, **self.hf_cnfg)
    
                #output the hf parameters
                output_dict.update({'var_'+self.key+'_times_'+str(chan): hsd_data_times[hits]})

                for pk_find_params, pk_find_params_vals in params.items():
                    output_dict.update({'var_'+self.key+'_'+pk_find_params+'_'+str(chan): pk_find_params_vals})

        return output_dict

    @property
    def cnfg(self):
        return self.__cnfg

class wav8_Analyzer(AnalyzerBase):
    def __init__(self, 
                #necessary arguments for instantiation
                run, key,
                #optional arguments
                channels, ptp=True, cfd_cnfg={'delay':5, 'att':0.3}, return_waveform=False, break_bool=False
                ):

        #Define config to possibly be called later
        self.__cnfg = {'key':key, 'channels':channels, 'ptp':ptp, 'cfd_cnfg':cfd_cnfg, 'return_waveform':return_waveform, 'break_bool':break_bool, 'analyzer':'wav8_Analyzer'}

        #save necessary attributes
        self.key = key
        self.channels = channels
        self.return_waveform = return_waveform
        self.ptp = ptp
        self.cfd_cnfg = cfd_cnfg

        #parse key and detector name
        ip = key.split('_')[-1]
        det_name = 'laser_wav8_'+ip

        #check that detector exists in DAQ ## ADD IN ALL ANALYZER CLASSES
        if det_name not in [i[0] for i in run.detinfo.keys()]:
            raise KeyError(f'{det_name}: detector not found in DAQ')

        #preallocate
        self.preal = np.ones((8, 256))*-1

        #Initialize psana method
        psana_method = run.Detector(det_name).raw.raw_all

        #Initialize base class with the psana methods
        super().__init__(psana_method, self.preal, break_bool)

    def cfd_calc(self, sig):
        sig_temp = sig - np.min(sig)
        delay = self.cfd_cnfg['delay']
        att = self.cfd_cnfg['att']
        cfd = sig_temp + -1 * att * np.roll(sig_temp, -1*delay)
        slope_max = np.argmax(np.diff(cfd))
        zc = slope_max + -1*cfd[slope_max]/(cfd[slope_max+1]-cfd[slope_max])
        return zc

    def process(self, evt):
        #instantiate our output dictionary
        output_dict = {}
        
        #Check the damage
        wf = self.check_damage(evt)

        #if damaged and break_bool, then return None
        if isinstance(wf, type(None)):
            return None

        for chan in self.channels:

            #read out the hsd data corresponding to the channel
            channel_op = wf[chan]

            #if we are returning waveform, add that to the output dictionary
            if self.return_waveform:
                output_dict.update({self.key+'_'+str(chan): channel_op})

            #add wf ptp
            if self.ptp:
                output_dict.update({self.key+'_ptp_'+str(chan): np.ptp(channel_op)})

            if isinstance(self.cfd_cnfg, dict):
                output_dict.update({self.key+'_cfd_'+str(chan): self.cfd_calc(channel_op)})

        return output_dict

    @property
    def cnfg(self):
        return self.__cnfg

class PiranhaAnalyzer(AnalyzerBase):
    def __init__(self, 
                 run, key,
                 break_bool=True, return_waveform = False, roi=(500, 1600), cc_cnfg = {'margin':200, 'pattern_period':8, 'midpoint':1024}, com=False):

        self.__cnfg = {'key':key, 'break_bool':break_bool, 'return_waveform':return_waveform, 'roi': roi, 'cc_cnfg': cc_cnfg, 'com':com, 'analyzer': 'PiranhaAnalyzer'}

        #save necessary attributes
        self.key = key
        self.roi = np.arange(*roi)
        self.com = com
        self.return_waveform = return_waveform

        #process cc_cnfg
        self.cc_cnfg = cc_cnfg

        if cc_cnfg:
            self._pperiod = cc_cnfg['pattern_period']
            self._margin = (cc_cnfg['margin'] // self._pperiod) * self._pperiod
            self._midpoint = cc_cnfg['midpoint']

        #preallocate
        self.preal = np.ones(2048)*-1

        #Initialize psana method
        if int(run.expt[-2:]) >= 25:
            det_name = 'fzp_piranha'
        else:
            det_name = 'tmo_fzppiranha'

        #check that detector exists in DAQ ## ADD IN ALL ANALYZER CLASSES
        if det_name not in [i[0] for i in run.detinfo.keys()]:
            raise KeyError(f'{det_name}: detector not found in DAQ')

        psana_method = run.Detector(det_name).raw.raw

        #Initialize base class
        super().__init__(psana_method, self.preal, break_bool)

    def rm_period_pattern(self, sig, bsln, period):
        out = sig.copy()
        for i in range(self._pperiod):
            out[i::self._pperiod] = out[i::self._pperiod] - bsln[i::self._pperiod].mean()
        return out

    def cc_q(self, raw_spec):
        spec = raw_spec.copy()
        half1 = self.rm_period_pattern(spec[:self._midpoint], spec[:self._margin], self._pperiod)
        half2 = self.rm_period_pattern(spec[self._midpoint:], spec[self._midpoint*2-self._margin:], self._pperiod)
        return np.concatenate([half1, half2])

    def calc_com(self, spec):
        spec_copy = spec.copy()[self.roi]
        return np.average(self.roi, weights=spec_copy)

    def process(self, evt):
        #Initialize output dictionary
        output_dict = {}

        #check for damage
        wf = self.check_damage(evt).astype(np.float64)

        #if damaged and break_bool, then return None
        if isinstance(wf, type(None)):
            return None

        if self.return_waveform:
            if self.cc_cnfg:
                output_dict.update({self.key: self.cc_q(wf)[self.roi]})
            else:
                output_dict.update({self.key: wf[self.roi]})

        if self.com:
            output_dict.update({self.key+'_com': self.calc_com(wf)})

        return output_dict
        
    @property
    def cnfg(self):
        return self.__cnfg
        
        

str2analyzer = {
                'HSD_Analyzer': HSD_Analyzer, 
                'GMD_Analyzer': GMD_Analyzer, 
                'Timing_Analyzer': Timing_Analyzer, 
                'wav8_Analyzer': wav8_Analyzer,
                'ATMAnalyzer_SMD' : ATMAnalyzer_SMD,
                'PiranhaAnalyzer': PiranhaAnalyzer,
                'scan_Analyzer' : scan_Analyzer     
               }

class EventProcessor():
    def __init__(self, run, dets):

        self.analyzers = []
        
        for key, value in dets.items():
            analyzer = str2analyzer[value['analyzer']]
            del value['analyzer']
            self.analyzers.append(analyzer(run, key, **value))
        
    
    def evt_loop(self, evt):
        
        # data = {'timestamps': evt.timestamp}
        data = {}
        
        for ana in self.analyzers:
            output = ana.process(evt)

            #handle detector damage
            if output:
                data.update(output)
            else:
                return None
            
        return data

    def cnfg_rollcall(self):
        return [ana.cnfg for ana in self.analyzers]
