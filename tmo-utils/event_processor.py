import numpy as np
import psana as ps
import scipy.signal as sps
import scipy.ndimage as spn
from collections import OrderedDict
from abc import ABC, abstractmethod
import torch as tch
from mpi4py import MPI
import time

import sys
import os

sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
          "..")
          )

from tmo_utils.tmo_analyzers import ATMAnalyzer
from tmo_utils.utils import val2hsd, val2s

class AnalyzerBase(ABC):
    '''
    Base class for creating an analyzer class. This object contains the method to check for damage and it enforces the required structure for the analyzer classes

    To build a new analyzer class:
        1. create a child class of this class that accepts the datasource run object, a key for output, a method_info dictionary, and a break_bool argument in its init statement, also pass additional arguments needed for the analysis.
        2. every argument should be collected into a self.__cnfg dictionary that is written as a class property, this will be printed out for version control
        4. pass this the run object, the method infos, padding, and the break bool into the super().__init__() statement to build the check_damage method
        5. build a process method that takes evt as an argument, instantiates an output_dict object, checks for damage using self.check_damage(evt), and adds the output variables to it and then returns it at the end
        6. add your analyzer alias to the str2analyzer dictionary

    That should be the main gist of everything you need to do. You can look at the analyzer classes below to see how this is accomplished.
    '''
    def __init__(self, run, method_info, padding, break_bool):
        self._axes = {}
        self._ax_bool = False

        if not(isinstance(method_info, list)):
            method_info = [method_info]
            padding = [padding]
            break_bool = [break_bool]

        self.padding = padding
        self.break_bool = break_bool

        self.method = []
        if run != None:
            for mi in method_info:
                if isinstance(mi,tuple):
                    method_unpacked = getattr(getattr(run.Detector(mi[0]), mi[1]), mi[2])
                else:
                    method_unpacked = run.Detector(mi)
                self.method.append(method_unpacked)
        else:
            for mi in method_info:
                self.method.append(None)

    
    def check_damage(self, evt):
        '''
        Checks for damage in the detector(s) used in this analyzer and returns the event value for each detector, padding if damaged, or None if damaged and we want to break

        Inputs
            evt: psana evt object that will pull the event value out of self.method

        Returns
            output_list: event value(s) for detector(s) in a list if multiple detectors, otherwise in its native format. Can be None if detector damage and we choose to break
        '''
        output_list = []

        for method, padding, break_bool in zip(self.method, self.padding, self.break_bool):
            if evt == 'pad':
                output_list.append(padding)
            elif method == None:
                raise ValueError('Cannot run a real event with run object being None')
            elif isinstance(method(evt), type(None)):
                if break_bool:
                    output_list.append(None)
                else:
                    output_list.append(padding)
            else:
                output_list.append(method(evt))
                # output_list.append(padding) #for testing padded stuff

        
        if True in [isinstance(i, type(None)) for i in output_list]:
            return None
        elif len(output_list) == 1:
            return output_list[0]
        else:
            return output_list

    @property
    def axes(self):
        '''
        axes dictionary that contains axes for every key
        '''
        return self._axes

    @abstractmethod
    def process(self, evt):
        '''
        Every child class needs to have a process method that does all of the processing on the event data for the given detector(s)

        Returns
            output_dict: dictionary of keys to be sent to the callback
        '''
        raise NotImplementedError('You need to create a process method')

    @property
    @abstractmethod
    def cnfg(self):
        '''
        Every child class needs a protected variable that is a dictionary of all of the arguments passed to it so the event processor can do a configuration roll call
        '''
        raise NotImplementedError('You need to define a cnfg property')


class Timing_Analyzer(AnalyzerBase):
    '''
    Class for analysis of run.Detector('timing') variables

    Inits
        run: psana run object
        key (str): detector output name
        method_info (tuple | list[tuple]): tuple or list of tuples that give path in xtc file to relevant detector
        evrs (None | list[int], optional): For destination you put none, for evrs you need to specify what evrs you want to output (default is None)
        break_bool (bool, optional): whether or not to break if there is damage (default is True)
    '''
    def __init__(self,
                 #necessary arguments for instantiation: psana run object and det key name and whether to break
                 run, key, method_info, analyzer, padding,
                 #optional arguments
                 evrs = None, break_bool = True):

        #define config to be possibly called later
        self.__cnfg = {'key':key, 'break_bool':break_bool, 'evrs':evrs, 'analyzer':analyzer, 'method_info': method_info, 'padding':padding}

        #save necessary parameters 
        self.key = key
        self.evrs = evrs
        self.method_info = method_info

        if (method_info[-1] == 'eventcodes') and (self.evrs == None):
            raise ValueError('You need to specify what event codes to print')

        #define padding
        self.preal = padding

        #Initialize base class with the psana methods
        super().__init__(run, method_info, self.preal, break_bool)

    def process(self, evt):
        '''
        Process the event data

        Inputs
            evt: psana evt object

        Returns
            output_dict (dict): output dictionary that can be passed to the callback
        '''
        #instantiate data dictionary
        output_dict = {}

        #check the damage
        vals = self.check_damage(evt)

        #process event codes or destination
        if self.method_info[-1] == 'eventcodes':
            for evr in self.evrs:
                output_dict.update({self.key+'_'+str(evr): vals[evr]})
                if not(self._ax_bool):
                    self._axes.update({self.key+'_'+str(evr): None})
        elif self.method_info[-1] == 'destination':
            output_dict.update({self.key: vals})
            if not(self._ax_bool):
                self._axes.update({self.key: None})

        self._ax_bool = True

        return output_dict

    @property
    def cnfg(self):
        return self.__cnfg
        
class GMD_Analyzer(AnalyzerBase):
    '''
    Class for GMD/xGMD processing

    Inits
        run: psana run object
        key (str): detector output name
        method_info (tuple | list[tuple]): tuple or list of tuples that give path in xtc file to relevant detector
        scale (float, optional): quantity to multiply the output value by (default is 1)
        break_bool (bool, optional): whether or not to break if there is damage (default is True)
    '''
    def __init__(self, 
                 #necessary arguments for instantiation: psana run object and the dets key name and whether to break
                 run, key, method_info, analyzer, padding,
                 #optional arguments
                 scale=1, break_bool=True):

        #define config to be possibly called later
        self.__cnfg = {'key':key, 'scale':scale, 'break_bool':break_bool, 'analyzer':analyzer, 'method_info': method_info, 'padding':padding}

        #save necessary parameters
        self.key = key
        self.scale = scale
        self.preal = padding
        self.method_info = method_info
        #check that the detector exists in DAQ ## ADD IN ALL ANALYZER CLASSES
        if (run != None) and (method_info[0] not in [i[0] for i in run.detinfo.keys()]):
            raise KeyError(f'{method_info[0]}: detector not found in DAQ')

        #Initialize base class with the psana methods
        super().__init__(run, method_info, self.preal, break_bool)

    def process(self, evt):
        '''
        Process the event data

        Inputs
            evt: psana evt object

        Returns
            output_dict (dict): output dictionary that can be passed to the callback
        '''

        #instantiate our output dictionary
        output_dict = {}

        #check the damage
        val = self.check_damage(evt)

        #if damaged and break_bool, then return None
        if val == None:
            return None

        #Find GMD
        output_dict.update({self.key: self.scale * val})
        if not(self._ax_bool):
            self._axes.update({self.key: None})

        self._ax_bool = True

        return output_dict

    @property
    def cnfg(self):
        return self.__cnfg
        
class scan_Analyzer(AnalyzerBase):
    '''
    Class for scan processing

    Inits
        run: psana run object
        key (str): detector output name
        break_bool (bool, optional): whether or not to break if there is damage (default is True)
    '''

    def __init__(self,
                 run,key, analyzer, padding,
                 break_bool = False, nvar=None):

        #define config to be possibly called later
        self.__cnfg = {'key':key, 'break_bool':break_bool, 'analyzer':analyzer, 'padding':padding}

        self.key = key

        psana_methods,preal,break_bool = [],[],[]
        if run != None:
            scaninfo = list(run.scaninfo.items())
            for nested_scan_methods in scaninfo[2:]:
                print('----------- nested scan method ----------',nested_scan_methods)
                psana_methods.append(nested_scan_methods[0][0])
                preal.append(padding)
                break_bool.append(True)
        else:
            for i in range(nvar):
                psana_methods.append(None)
                preal.append(padding)
                break_bool.append(True)

        self.__cnfg.update({'scan_methods': psana_methods})

        super().__init__(run,
                         psana_methods, 
                         preal, 
                         break_bool)
    
    def process(self, evt):
        '''
        Process the event data

        Inputs
            evt: psana evt object

        Returns
            output_dict (dict): output dictionary that can be passed to the callback
        '''
        
        output_dict = {}

        detector_readout_values = self.check_damage(evt)

        if isinstance(detector_readout_values,type(None)):
            return None

        if not isinstance(detector_readout_values,list):
            detector_readout_values = [detector_readout_values]

        for n,val in enumerate(detector_readout_values):
            output_dict.update({self.key+'_'+str(n) : val})
            if not(self._ax_bool):
                self._axes.update({self.key+'_'+str(n): None})

        self._ax_bool = True

        return output_dict
        
    @property
    def cnfg(self):
        return self.__cnfg

class EPICS_Analyzer(AnalyzerBase):
    '''
    Class for EPICS processing

    Inits
        run: psana run object
        key (str): detector output name
        method_info (str): EPICS name to process
        break_bool (bool, optional): whether or not to break if there is damage (default is True)
    '''

    def __init__(self,
                 run,key,method_info, analyzer, padding,
                 break_bool=False):
        
        #define config to be possibly called later
        self.__cnfg = {'key':key, 'break_bool':break_bool, 'analyzer':analyzer, 'method_info':method_info, 'padding':padding}

        #save keys for later
        self.key = key
        self.method_info = method_info

        #check that detector is in DAQ
        if (run != None) and (method_info not in [i[0] for i in run.epicsinfo.keys()]):
            raise KeyError(f'{method_info}: EPICS variable not found')
        
        #Instantiate base class
        super().__init__(run, method_info, padding, break_bool)

    def process(self, evt):
        '''
        Process the event data

        Inputs
            evt: psana evt object

        Returns
            output_dict (dict): output dictionary that can be passed to the callback
        '''
        
        #Instantiate output dictionary
        output_dict = {}

        #Damage check
        val = self.check_damage(evt)

        #update output_dict
        output_dict.update({self.key: val})
        if not(self._ax_bool):
            self._axes.update({self.key: None})

        self._ax_bool = True

        return output_dict

    @property
    def cnfg(self):
        return self.__cnfg

class ATMAnalyzer_SMD(AnalyzerBase):
    '''
    Class for ATM processing

    Inits
        run: psana run object
        key (str): detector output name
        method_info (tuple | list[tuple]): tuple or list of tuples that give path in xtc file to relevant detector
        break_bool (bool, optional): whether or not to break if there is damage (default is True)

        ***KURTIS***
    '''
    def __init__(self,
                #necessary arguments for instantiation: psana run object and the dets key name
                 run, key, method_info, analyzer, padding,
                 #ATM configurations are necessary for edge finding (should edge finding even be mandatory?)
                 # could just plot it and not calculate the edge
                 ATMcnfg,
                 tmo_dest,
                break_bool = True,
                return_ATM_rc = False,
                return_all_data = False):
    
        self.__cnfg = {'key':key, 'method_info':method_info, 'analyzer':analyzer, 'ATMcnfg':ATMcnfg, 'tmo_dest':tmo_dest, 'break_bool':break_bool, 'return_ATM_rc':return_ATM_rc, 'return_all_data':return_all_data, 'padding':padding}

        self.return_ATM_rc = return_ATM_rc

        self.key = key
        
        det_name = self.key.replace('_','_piranha_')
    
        if (run != None) and (det_name not in [i[0] for i in run.detinfo.keys()]):
            raise KeyError('Dector not found in DAQ')


        self.tmo_dest = tmo_dest 
        
        # defining attributes
        self.atm_analyzer = ATMAnalyzer(**ATMcnfg)
    
        self.return_ATM_rc = return_ATM_rc
        self.return_all_data = return_all_data

        #preallocate 
        self.preal = padding

        #Initialize base class with the psana methods
        super().__init__(run, method_info, 
                         padding, 
                         3*[break_bool])
    
    def process(self,evt):
        '''
        Process the event data

        Inputs
            evt: psana evt object

        Returns
            output_dict (dict): output dictionary that can be passed to the callback
        '''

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
        
        r_contra_filt = spn.gaussian_filter(r_contra, 3)

        # always return the scalar values ...
        output_dict.update(
            {
            self.key + "_epos": epos,
            self.key + "_eheight": eheight,
            self.key + "_esnr": esnr,
            })
        
        if not(self._ax_bool):
            self._axes.update({self.key+'_epos': None,
                                self.key + '_eheight': None,
                                self.key + '_esnr': None})
        
        # flag whether you want to return the background-scaled trace ~ used for tabulated data validation
        if self.return_ATM_rc:
            output_dict.update({self.key + '_rc': r_contra})
            if not(self._ax_bool):
                self._axes.update({self.key + '_rc': np.arange(2048)})
            
        # flag whether you want to return all the background data ~ used for shared memory plotting
        if self.return_all_data:
            output_dict.update(
                {
                    self.key + "_r_contra": r_contra, #2048
                    self.key + "_r_contra_filt": r_contra_filt, #2048
                    self.key + "_is_bg": is_bg,
                    self.key + "_bkg": self.atm_analyzer.bg, #2048
                    self.key + "_r_contra_mean": r_contra[self.atm_analyzer.roi].mean()
                }
            )
            
            if not(self._ax_bool):
                self._axes.update({
                    self.key + '_r_contra': np.arange(2048),
                    self.key + '_r_contra_filt': np.arange(2048),
                    self.key + '_is_bg': None,
                    self.key + '_bkg': np.arange(2048),
                    self.key +'_r_contra_mean': None
                })

        self._ax_bool = True

        return output_dict

    @property
    def cnfg(self):
        return self.__cnfg


class HSD_Analyzer(AnalyzerBase):
    '''
    Class for HSD processing

    Inits
        run: psana run object
        key (str): detector output name
        method_info (tuple | list[tuple]): tuple or list of tuples that give path in xtc file to relevant detector
        invert_waveform (bool): if True then it multiplies the waveform by -1 after doing the background subtraction
        break_bool (bool, optional): whether or not to break if there is damage (default is True)
        channels (None | list[int], optional): if None then it automatically selects all avaliable channels, if a list is passed, it only processes those channels (default is None)
        roi (tuple, optional): region you want to process over can be in ToF (s), ToF (us), or HSD index (default is (0, 59400))
        return_waveform (bool, optional): if True, returns the waveform in the output_dict (default is False)
        hf_cnfg (None | dict, optional): if None, does not perform hitfinding, if it is a dictionary, then those are the parameters passed to scipy peak find (default is None)
        integrate (None | tuple, optional): if None, does nothing, otherwise if hitfinding is on, will count hits in given ROI can be in ToF (s), ToF (us), or HSD index (default is None)
    '''
    def __init__(self, 
                 #necessary arguments for instantiation: psana run object and the dets key name and whether to break
                 run, key, method_info, analyzer, padding,
                 #below this are the optional arguments unpacked from the values in dets
                 invert_waveform, break_bool=True, channels=None, roi=(0,59400), return_waveform=False, hf_cnfg=None, integrate=None):

        #Define config to be possibly called later
        self.__cnfg = {'key':key, 'invert_waveform':invert_waveform, 'channels':channels, 'break_bool':break_bool, 'roi':roi, 'return_waveform':return_waveform, 'hf_cnfg':hf_cnfg, 'integrate':integrate, 'analyzer':analyzer, 'method_info':method_info, 'padding':padding}

        #convert tof to hsd indices
        #roi
        roi = (val2hsd(roi[0], 'floor'), val2hsd(roi[1], 'ceil'))

        #integrate window
        #us -> hsd
        if integrate is not None:
            integrate = (val2hsd(integrate[0], 'floor'), val2hsd(integrate[1], 'ceil'))
            self.integrate_inds = np.arange(*integrate)
            self.integrate_times = tuple(i*(168.353e-12) for i in integrate)
        else:
            self.integrate_inds = None
            self.integrate_times = None

        #save necessary waveforms
        self.return_waveform = return_waveform
        self.hf_cnfg = hf_cnfg
        self.roi_inds = np.arange(*roi)
        self.key = key
        self.method_info = method_info

        #check that detector exists in DAQ ## ADD IN ALL ANALYZER CLASSES
        if (run != None) and (method_info[0] not in [i[0] for i in run.detinfo.keys()]):
            raise KeyError(f'{method_info[0]}: detector not found in DAQ')

        #set baselines and scalings
        if (method_info[-1] == 'padded') and (run != None):
            self.baseline = float(run.Detector(method_info[0]).raw._seg_configs()[0].config.user.fex.corr.baseline)
            self.scale = 1/16
        else:
            self.baseline = 2048.0
            self.scale = 1

        if invert_waveform:
            self.scale *= -1

        #if channels is none, we need to parse what channels exist in detector
        if run != None:
            possible_channels = run.Detector(method_info[0]).raw._seg_configs().keys()
        elif isinstance(channels, type(None)):
            raise ValueError('You need to define channels if run = None')
        
        if isinstance(channels, type(None)):
            self.channels = [i for i in possible_channels]
        else:
            self.channels = channels

        #preallocate for all possible channels
        self.preal = padding
        if run != None:
            if method_info[-1] == 'waveforms':
                attr = 'raw'
            elif method_info[-1] == 'padded':
                attr = 'fex'
            preal_single_ns = getattr(getattr(run.Detector(method_info[0]).raw._seg_configs()[0].config.user, attr), 'gate_ns')
            preal_single_hsd = val2hsd(preal_single_ns/1000, 'ceil')
            if padding[list(padding.keys())[0]][0].shape[0] != preal_single_hsd:
                raise ValueError(f'Incorrect gate_ns padding detected for {key}: {method_info}. Should be: {preal_single_hsd} ({preal_single_ns} ns). Adjust in general_config.py @ "padding": gen_hsd_padding(..., {preal_single_hsd})')
        
        #Initialize base class with the psana methods
        super().__init__(run, method_info, self.preal, break_bool)

    def process(self, evt):
        '''
        Process the event data

        Inputs
            evt: psana evt object

        Returns
            output_dict (dict): output dictionary that can be passed to the callback
        '''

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

            # Possibility to integrate the waveform itself
            # if self.integrate_inds is not None:
            #     output_dict.update({self.key+'_wf_integrate_'+str(chan): np.sum(hsd_data_analog[self.integrate_inds])})

            #if we are returning waveform, add that to the output dictionary
            if self.return_waveform:
                output_dict.update({self.key+'_'+str(chan): hsd_data_analog})
                if not(self._ax_bool):
                    self._axes.update({self.key+'_'+str(chan): hsd_data_times})

            #add wf max
            output_dict.update({self.key+'_max_'+str(chan): np.max(hsd_data_analog)})
            if not(self._ax_bool):
                self._axes.update({self.key+'_max_'+str(chan): None})

            if self.hf_cnfg != None:
                #hitfind
                hits, params = sps.find_peaks(hsd_data_analog, **self.hf_cnfg)
    
                #output the hf parameters
                output_dict.update({'var_'+self.key+'_times_'+str(chan): hsd_data_times[hits]})
                if not(self._ax_bool):
                    self._axes.update({'var_'+self.key+'_times_'+str(chan): None})

                if self.integrate_inds is not None:
                    temp_inds = np.argwhere((hsd_data_times[hits] >= self.integrate_times[0]) & (hsd_data_times[hits] <= self.integrate_times[1])).flatten()
                    output_dict.update({self.key+'_integrate_'+str(chan): temp_inds.shape[0]})
                    if not(self._ax_bool):
                        self._axes.update({self.key+'_integrate_'+str(chan): None})

                for pk_find_params, pk_find_params_vals in params.items():
                    output_dict.update({'var_'+self.key+'_'+pk_find_params+'_'+str(chan): pk_find_params_vals})
                    if not(self._ax_bool):
                        self._axes.update({'var_'+self.key+'_'+pk_find_params+'_'+str(chan): None})

            self._ax_bool = True

        return output_dict

    @property
    def cnfg(self):
        return self.__cnfg

class wav8_Analyzer(AnalyzerBase):
    '''
    Class for wav8 processing

    Inits
        run: psana run object
        key (str): detector output name
        method_info (tuple | list[tuple]): tuple or list of tuples that give path in xtc file to relevant detector
        channels (list[int]): list wav8 channels to be processed, typically [0, 2]
        break_bool (bool, optional): whether or not to break if there is damage (default is True)
        ptp (bool, optional): if True, returns the max-min value of the waveform (default is True)
        cf_cnfg (None | dict, optional): if None, then do not use a constant fraction discriminator to find the peak location if dict, perform cfd analysis
            cfd_cnfg['delay'] (int, optional): number of wav8 indices to shift replicate pulse (default is 5)
            cfd_cnfg['att'] (float, optional): amount to attenuate replicate pulse (default is 0.3)
        return_waveform (bool, optional): if True, returns the waveform in the output_dict (default is False)
    '''
    def __init__(self, 
                #necessary arguments for instantiation
                run, key, method_info, analyzer, padding,
                #optional arguments
                channels, ptp=True, cfd_cnfg={'delay':5, 'att':0.3}, return_waveform=False, break_bool=False
                ):

        #Define config to possibly be called later
        self.__cnfg = {'key':key, 'channels':channels, 'ptp':ptp, 'cfd_cnfg':cfd_cnfg, 'return_waveform':return_waveform, 'break_bool':break_bool, 'analyzer':analyzer, 'method_info':method_info, 'padding':padding}

        #save necessary attributes
        self.key = key
        self.channels = channels
        self.return_waveform = return_waveform
        self.ptp = ptp
        self.cfd_cnfg = cfd_cnfg
        self.method_info = method_info

        #check that detector exists in DAQ ## ADD IN ALL ANALYZER CLASSES
        if (run != None) and (method_info[0] not in [i[0] for i in run.detinfo.keys()]):
            raise KeyError(f'{method_info[0]}: detector not found in DAQ')

        #preallocate
        self.preal = padding

        #Initialize base class with the psana methods
        super().__init__(run, method_info, self.preal, break_bool)

    def cfd_calc(self, sig):
        '''
        Performs constant fraction discrimination to return the zero crossing value

        Inputs
            sig (np.array): waveform

        Returns
            zc (float): zero crossing for maximum difference
        '''
        sig_temp = sig - np.min(sig)
        delay = self.cfd_cnfg['delay']
        att = self.cfd_cnfg['att']
        cfd = sig_temp + -1 * att * np.roll(sig_temp, -1*delay)
        slope_max = np.argmax(np.diff(cfd))
        zc = slope_max + -1*cfd[slope_max]/(cfd[slope_max+1]-cfd[slope_max])
        return zc

    def process(self, evt):
        '''
        Process the event data

        Inputs
            evt: psana evt object

        Returns
            output_dict (dict): output dictionary that can be passed to the callback
        '''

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
                if not(self._ax_bool):
                    self._axes.update({self.key+'_'+str(chan): np.arange(256)})

            #add wf ptp
            if self.ptp:
                output_dict.update({self.key+'_ptp_'+str(chan): np.ptp(channel_op)})
                if not(self._ax_bool):
                    self._axes.update({self.key+'_ptp_'+str(chan): None})

            if isinstance(self.cfd_cnfg, dict):
                output_dict.update({self.key+'_cfd_'+str(chan): self.cfd_calc(channel_op)})
                if not(self._ax_bool):
                    self._axes.update({self.key+'_cfd_'+str(chan): None})

        self._ax_bool = True

        return output_dict

    @property
    def cnfg(self):
        return self.__cnfg

class Piranha_Analyzer(AnalyzerBase):
    '''
    Class for Piranha processing

    Inits
        run: psana run object
        key (str): detector output name
        method_info (tuple | list[tuple]): tuple or list of tuples that give path in xtc file to relevant detector
        return_waveform (bool, optional): if True, returns the waveform in the output_dict (default is False)
        break_bool (bool, optional): whether or not to break if there is damage (default is True)
        roi (tuple, optional): indices you want to output & search for com over. cc_q always done on full waveform (default is (500, 1600))
        com (bool, optional): calculate center of mass over the given ROI (default is False)
        cc_cnfg (None | dict, optional): if None, do not perform cc correction, if dict, then perform corrugation correction (default is {'margin':200, 'pattern_period':8, 'midpoint':1024})
            cc_cnfg['margin'] (int): margin of spectrometer with no signal on either side (normally 200 is fine)
            cc_cnfg['pattern_period'] (int): periodicity of corrugation (normally is 8, so every 8 pixels)
            cc_cnfg['midpoint'] (int): midpoint of piranha camera (normally is 1024)
    '''
    def __init__(self, 
                 run, key, method_info, analyzer, padding,
                 break_bool=True, return_waveform = False, roi=(500, 1600), cc_cnfg = {'margin':200, 'pattern_period':8, 'midpoint':1024}, com=False):

        self.__cnfg = {'key':key, 'break_bool':break_bool, 'return_waveform':return_waveform, 'roi': roi, 'cc_cnfg': cc_cnfg, 'com':com, 'analyzer': analyzer, 'method_info':method_info, 'padding':padding}

        #save necessary attributes
        self.key = key
        self.roi = np.arange(*roi)
        self.com = com
        self.return_waveform = return_waveform
        self.method_info = method_info

        #process cc_cnfg
        self.cc_cnfg = cc_cnfg

        if cc_cnfg:
            self._pperiod = cc_cnfg['pattern_period']
            self._margin = (cc_cnfg['margin'] // self._pperiod) * self._pperiod
            self._midpoint = cc_cnfg['midpoint']

        #preallocate
        self.preal = padding

        #check that detector exists in DAQ ## ADD IN ALL ANALYZER CLASSES
        if (run != None) and (method_info[0] not in [i[0] for i in run.detinfo.keys()]):
            raise KeyError(f'{method_info[0]}: detector not found in DAQ')

        #Initialize base class
        super().__init__(run, method_info, self.preal, break_bool)

    def rm_period_pattern(self, sig, bsln):
        '''
        Removes a periodic pattern in the waveform

        Inputs
            sig (np.array): signal, make sure the data is cast as a np.float64
            bsln (np.array): baseline array (subset of sig)

        Returns
            out (np.array): corrected spectrum
        '''
        out = sig.copy()
        for i in range(self._pperiod):
            out[i::self._pperiod] = out[i::self._pperiod] - bsln[i::self._pperiod].mean()
        return out

    def cc_q(self, raw_spec):
        '''
        Perform corrugation correction on each half of the zone plate since it's read out by two difference ADCs

        Inputs
            raw_spec (np.array): uncorrected spectrum

        Returns
            spec (np.array): corrected spectrum
        '''
        spec = raw_spec.copy()
        half1 = self.rm_period_pattern(spec[:self._midpoint], spec[:self._margin])
        half2 = self.rm_period_pattern(spec[self._midpoint:], spec[self._midpoint*2-self._margin:])
        return np.concatenate([half1, half2])

    def calc_com(self, spec):
        '''
        Calculates the center of mass of the spectrum in an ROI

        Inputs
            spec (np.array): spectrum

        Returns
            com (float): center of mass
        '''
        spec_copy = spec.copy()[self.roi]
        return np.average(self.roi, weights=spec_copy)

    def process(self, evt):
        '''
        Process the event data

        Inputs
            evt: psana evt object

        Returns
            output_dict (dict): output dictionary that can be passed to the callback
        '''

        #Initialize output dictionary
        output_dict = {}

        #check for damage
        wf = self.check_damage(evt)

        #if damaged and break_bool, then return None
        if isinstance(wf, type(None)):
            return None
        else:
            wf = wf.astype(np.float64)

        if self.return_waveform:
            if self.cc_cnfg:
                wf = self.cc_q(wf)
                if evt == 'pad':
                    wf -= 1
                output_dict.update({self.key: wf[self.roi]})
            else:
                output_dict.update({self.key: wf[self.roi]})
            if not(self._ax_bool):
                self._axes.update({self.key: np.arange(2048)[self.roi]})

        if self.com:
            output_dict.update({self.key+'_com': self.calc_com(wf)})
            if not(self._ax_bool):
                self._axes.update({self.key: None})

        return output_dict
        
    @property
    def cnfg(self):
        return self.__cnfg
        
#Class that allows the event processor to convert a data array to the relevant analyzer class
str2analyzer = {
                'HSD_Analyzer': HSD_Analyzer, 
                'GMD_Analyzer': GMD_Analyzer, 
                'Timing_Analyzer': Timing_Analyzer, 
                'wav8_Analyzer': wav8_Analyzer,
                'ATMAnalyzer_SMD' : ATMAnalyzer_SMD,
                'Piranha_Analyzer': Piranha_Analyzer,
                'scan_Analyzer' : scan_Analyzer,
                'EPICS_Analyzer': EPICS_Analyzer     
               }

class EventProcessor():
    '''
    Event processor that keeps track of all the analyzer classes and builds your evt_data dictionary for each shot

    Inits
        run: psana run object
        dets: ordered dictionary of dictionaries where the key is the relevant key for the analyzer class, all of the parameters for the class are in the nested dictionary, and the analyzer that this should be fed to is included as a value in the nested dict
    '''
    def __init__(self, run, dets):

        self.analyzers = []
        
        for key, value in dets.items():
            analyzer = str2analyzer[value['analyzer']]
            self.analyzers.append(analyzer(run, key, **value))
        
    
    def evt_loop(self, evt):
        '''
        Single shot event loop that runs through all the analyzers for a given event

        Inputs
            evt: psana evt object

        Returns 
            data (dict): data dictionary compiled from all of the analyzer classes
        '''
        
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
        '''
        Retrieves all of the analyzer configurations and creates a dictionary of them

        Returns
            dictionary of configs
        '''
        return {ana.cnfg['key']: {key: value for key, value in ana.cnfg.items() if key != 'key'} for ana in self.analyzers}
    
    def axes_rollcall(self):
        '''
        Retrieves all of the axes from the analyzers and creates a dictionary of them

        Returns
            dictionary of axes

        '''

        axes = {}

        for ana in self.analyzers:
            axes.update(ana.axes)

        return axes
