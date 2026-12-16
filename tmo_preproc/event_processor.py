import numpy as np
import psana as ps
import scipy.signal as sps
import scipy.ndimage as spn
import scipy.optimize as spo
from collections import OrderedDict
from abc import ABC, abstractmethod
from mpi4py import MPI
from skimage.measure import block_reduce
import time
import h5py
import sys
import os

from socket import gethostname

from tmo_utils.tmo_analyzers import ATMAnalyzer
from tmo_utils.utils import val2hsd, val2s, downbinOM
from tmo_utils.logging_utils import vprint

from tmo_utils.cfd import PyCFD
from tmo_utils.Hitfinder import HitFinder

from tmo_preproc.configs.config_utils import gen_hsd_padding, scantab_path_generator

hbar = 0.6582 #ev*fs

def check_sequence(evrs, destination, seq):
    '''
    Check if a sequence of event code/destination conditions are all satisfied
    Used for determining 'duck' or 'goose' sequencing, or 'background' atm sequencing.

    Inputs
        evrs (np.array): event codes array
        destination (int): destination value
        seq (list[tuple]): list of (type, value) tuples where type is 'evr' or 'dest'

    Returns
        bool: True if all conditions in seq are satisfied
    '''
    return np.bool_(all([
        evrs[codes[1]] if codes[0] == "evr" else destination == codes[1]
        for codes in seq
    ]))

class TimingMixin:
    '''
    Mixin class that provides timing detector readout for duck/goose sequencing.
    Call init_timing(run) in __init__ before using read_timing(evt).
    '''
    def init_timing(self, run):
        if run != None:
            timing_raw = run.Detector('timing').raw
            self.evr_method  = (_fast_eventcodes_method(timing_raw)
                                if hasattr(timing_raw, '_info')
                                else timing_raw.eventcodes)
            self.dest_method = timing_raw.destination
        self.evr_preal   = np.ones(288) * -1
        self.dest_preal  = -1

    def read_timing(self, evt):
        if evt != 'pad':
            evrs        = self.evr_method(evt)
            destination = self.dest_method(evt)
            evrs        = self.evr_preal  if isinstance(evrs, type(None)) else evrs
            destination = self.dest_preal if isinstance(destination, type(None)) else destination
            return evrs, destination
        else:
            return self.evr_preal, self.dest_preal

class GMD_Mixin:
    '''
    Mixin class that provides xGMD detector readout.
    Call init_gmd(run, method_info) in __init__ before using read_gmd(evt).
    method_info is a tuple e.g. ('xgmd', 'raw', 'milliJoulesPerPulse')
    '''


    def init_gmd(self, run, gmd_detector = 'gmd'):

        self.gmd_detector = gmd_detector 

        gmd_methods = vars(run.Detector(self.gmd_detector).raw)

        if 'energy'  in gmd_methods:
            _method = 'energy'
        elif 'milliJoulesPerPulse' in gmd_methods:
            _method = 'milliJoulesPerPulse'
        else:
            raise KeyError(f'no recognized method for gmd in GMD_Mixin allocation')




        self.gmd_method = getattr(
            getattr(run.Detector(self.gmd_detector),'raw'),
            _method
        )
        self.gmd_preal = -1

    def read_gmd(self, evt):
        val = self.gmd_method(evt)
        return self.gmd_preal if isinstance(val, type(None)) else val

_EVR_BITS = np.arange(16, dtype=np.uint16)

def _fast_eventcodes_method(det_iface):
    '''
    psana's ts eventcodes() bit-unpacks all 288 codes in a per-event Python
    list comprehension (about 1 ms/event, the single largest read cost in the
    pipeline, and paid up to four times per event via read_timing). This
    vectorized equivalent returns the same 288 0/1 values as an int array in
    microseconds. Bit i lives at word i>>4, bit i&0xf of sequenceValues,
    matching the upstream implementation. Verified bit exact against psana
    on real r298 events.
    '''
    def eventcodes(evt):
        info = det_iface._info(evt)
        if info is None:
            return None
        seq = np.asarray(info.sequenceValues, dtype=np.uint16)[:18]
        return ((seq[:, None] >> _EVR_BITS) & 1).astype(np.int64).ravel()
    return eventcodes
  
class EPICSMixin:
    '''
    Mixin providing per-shot EPICS readout from the datastream.
    Call init_epics_var(run, epics_key) in __init__, then read_epics(evt).
    NOTE: epics_key must be the name as the DAQ registers it in run.epicsinfo,
    which may differ from the raw PV string.
    '''

    def init_epics_var(self, run, epics_key="photon_energy_welch"):
        if epics_key and run is not None:
            self.epics_det = run.Detector(epics_key)
        else:
            self.epics_det = None
        self.epics_preal = -9999

    def read_epics(self, evt):
        if self.epics_det is None:
            return self.epics_preal
        val = self.epics_det(evt)
        return self.epics_preal if isinstance(val, type(None)) else val


        
class ScanMixin:
    '''
    Mixin class that provides daq scan readout.
    Reads the 'scah_tab' h5 file created by a daq process, thus requires a datasource run object.
    determines the unique scan values queried from blusky scan and then maps them to the scan index.
    '''
    def init_scantab(self, run):
        # default to disabled; any failure below leaves scan binning off
        self.scan_enabled = False
        self.n_scan = 1
        try:
            expt   = run.expt
            runnum = run.runnum
            path   = scantab_path_generator(expt, runnum)

            with h5py.File(path, 'r') as f:
                vprint(1, 'scan tab found')
                for key in f:
                    vprint(1, key)
                names = [n.decode() if isinstance(n, bytes) else n
                         for n in f['names'][()]]
                tab   = f['tab'][()]                    # (n_scan, 2)

            # column 0 is the step index, column 1 the physical value
            self.scan_step_col = names.index('step_value')
            vprint(1, f'self.scan_step_col: {self.scan_step_col}')
            self.scan_val_col  = 1 - self.scan_step_col
            vprint(1, f'self.scan_val_col: {self.scan_val_col}')
            self.scan_steps    = tab[:, self.scan_step_col].astype(int)
            vprint(1, f'self.scan_steps: {self.scan_steps}')
            self.scan_values   = tab[:, self.scan_val_col]
            vprint(1, f'self.scan_values : {self.scan_values}')
            self.scan_var_name = names[self.scan_val_col]
            vprint(1, f'self.scan_var_name : {self.scan_var_name}')
            self.unique_values, self.unique_indices = np.unique(self.scan_values, return_inverse=True)
            self.n_scan = len(self.unique_values)
            # key by the real DAQ step value; repeated values share a row
            self.step_to_row = {int(s): int(row)
                                for s, row in zip(self.scan_steps, self.unique_indices)}

            self.scan_step_det    = run.Detector('step_value') if run is not None else None
            self.scan_motor_value = run.Detector(self.scan_var_name)

            self.scan_enabled = self.scan_step_det is not None

        except (OSError, KeyError, ValueError, AttributeError) as e:
            # not a scan run / no scantab / shmem run without expt-runnum
            # -> analyzer degrades to plain HSD
            vprint(1, f'error in reading scantab ({e}); scan binning disabled')
            self.n_scan = 1
            self.scan_enabled = False

    def read_scan_row(self, evt):
        '''Return the accumulator row index for this shot, or -1 if unbinnable.'''
        if not self.scan_enabled:
            return -1

        s = self.scan_step_det(evt)
        if s is None:
            return -1

        row = self.step_to_row.get(int(s), -1)

        return row



class AnalyzerBase(ABC):
    '''
    Base class for creating an analyzer class. This object contains the method to check for damage and it enforces the required structure for the analyzer classes

    To build a new analyzer class:
        1. create a child class of this class that accepts the datasource run object, a key for output, a method_info dictionary, and a break_bool argument in its init statement, also pass additional arguments needed for the analysis.
        2. every argument should be collected into a self.__cnfg dictionary that is written as a class property, this will be printed out for version control
        4. pass this the run object, the method infos, padding, and the break bool into the super().__init__() statement to build the check_damage method
        5. build a process method that takes evt as an argument, instantiates an output_dict object, checks for damage using self.check_damage(evt), and adds the output variables to it and then returns it at the end

    That should be the main gist of everything you need to do. You can look at the analyzer classes below to see how this is accomplished.
    '''
    def __init__(self, run, method_info, padding, break_bool):

        # instantiate data structure depending on method info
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
                    det_iface = getattr(run.Detector(mi[0]), mi[1])
                    method_unpacked = getattr(det_iface, mi[2])
                    if mi[2] == 'eventcodes' and hasattr(det_iface, '_info'):
                        method_unpacked = _fast_eventcodes_method(det_iface)
                else:
                    method_unpacked = run.Detector(mi)
                self.method.append(method_unpacked)
        else:
            for mi in method_info:
                self.method.append(None)

        # instantiate timing tracking
        self._timing = {
            'read':       {'sum': 0.0, 'sum_sq': 0.0, 'n': 0},
            'analyze':    {'sum': 0.0, 'sum_sq': 0.0, 'n': 0},
            'accumulate': {'sum': 0.0, 'sum_sq': 0.0, 'n': 0},
            'binning':    {'sum': 0.0, 'sum_sq': 0.0, 'n': 0},
        }
        self._analyze_tic = None

    @staticmethod
    def _resolve_padding(padding, run, default):
        '''
        Resolve the damage-padding value. Config-supplied padding is used when given
        (and is REQUIRED for run=None / offline op-tabulation, where it cannot be derived
        from a live detector). When omitted on a live run, fall back to the analyzer default.
        '''
        if padding is not None:
            return padding
        if run is None:
            raise ValueError('padding must be supplied in the config when run is None (offline)')
        return default

    def _timing_update(self, key, val_s,verbose = False):

        val_ms = val_s*1_000
       
        if verbose:
           print(f'{self.cnfg["analyzer"]} {key} : {val_ms:.3f}')

        self._timing[key]['sum']    += (val_ms)
        self._timing[key]['sum_sq'] += (val_ms) ** 2
        self._timing[key]['n']      += 1

    def _timing_stats(self, key):
        t = self._timing[key]
        if t['n'] == 0:
            return 0.0, 0.0, 0
        mean = t['sum'] / t['n']
        std  = np.sqrt(max(t['sum_sq'] / t['n'] - mean**2, 0))
        return mean, std, t['n']


    def check_damage(self, evt):
        '''
        Checks for damage in the detector(s) used in this analyzer and returns the event value for each detector, padding if damaged, or None if damaged and we want to break

        Inputs
            evt: psana evt object that will pull the event value out of self.method

        Returns
            output_list: event value(s) for detector(s) in a list if multiple detectors, otherwise in its native format. Can be None if detector damage and we choose to break
        '''

        tic = time.time()

        output_list = []

        for method, padding, break_bool in zip(self.method, self.padding, self.break_bool):
            if evt == 'pad':
                output_list.append(padding)
                continue
            if method is None:
                raise ValueError('Cannot run a real event with run object being None')
            # Read each detector exactly once: the old isinstance(method(evt), ...)
            # test plus the append called the getter twice, decoding waveforms
            # twice on every undamaged shot.
            val = method(evt)
            if val is None:
                if break_bool:
                    # Shot is vetoed either way; skip reading the remaining
                    # detectors since every output will be discarded.
                    self._timing_update('read', (time.time() - tic))
                    return None
                output_list.append(padding)
            else:
                output_list.append(val)

        self._timing_update('read', (time.time() - tic))

        if len(output_list) == 1:
            return output_list[0]
        else:
            return output_list

    @abstractmethod
    def _build_output(self, evt):
        '''
        Every child class needs to have a _build_output method that processes the event
        '''
        raise NotImplementedError('You need to create a _build_output method')

    @abstractmethod
    def process(self, evt):
        '''
        Every child class needs to have a process method that processes the final output of _build_output

        Returns
            output_dict: dictionary of keys to be sent to the callback
        '''
        raise NotImplementedError('You need to create a process method')

    @abstractmethod
    def get_axes(self):
        '''
        Every child class needs to have a get_axes method that retrieves all the axes for some keys for a given configuration

        Returns
            axes: dictionary of axes for every key
        '''
        raise NotImplementedError('You need to create an axes method')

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
                 run, key, method_info, padding=None,
                 #optional arguments
                 evrs = None, break_bool = True):

        #define config to be possibly called later
        self.__cnfg = {'key':key, 'break_bool':break_bool, 'evrs':evrs, 'analyzer': type(self).__name__, 'method_info': method_info, 'padding':padding}

        #save necessary parameters 
        self.key = key
        self.evrs = evrs
        self.method_info = method_info

        if (method_info[-1] == 'eventcodes') and (self.evrs == None):
            raise ValueError('You need to specify what event codes to print')

        #define padding (eventcodes default is a 288-long evr array; otherwise scalar)
        self.preal = self._resolve_padding(
            padding, run,
            np.ones(288)*-1 if method_info[-1] == 'eventcodes' else -1,
        )

        #Initialize base class with the psana methods
        super().__init__(run, method_info, self.preal, break_bool)

    def _build_output(self, evt):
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
        tic = time.time()
        if self.method_info[-1] == 'eventcodes':
            for evr in self.evrs:
                output_dict.update({self.key+'_'+str(evr): vals[evr]})

        elif self.method_info[-1] == 'destination':
            output_dict.update({self.key: vals})

        self._timing_update('analyze',time.time()-tic)

        return output_dict

    def process(self, evt):
        '''
        Output the output from _build_output
        '''

        output_dict = self._build_output(evt)

        if output_dict is None:
            return None

        return output_dict

    def get_axes(self):
        axes_dict = {}

        if self.method_info[-1] == 'eventcodes':
            for evr in self.evrs:
                axes_dict.update({self.key+'_'+str(evr): None})
        elif self.method_info[-1] == 'destination':
            axes_dict.update({self.key: None})

        return axes_dict
    
    @property
    def cnfg(self):
        return self.__cnfg


class BLD_Analyzer(AnalyzerBase):
    '''
    Class for BLD processing

    Inits
        run: psana run object
        key (str): detector output name
        method_info (tuple | list[tuple]): tuple or list of tuples that give path in xtc file to relevant detector
        scale (float, optional): quantity to multiply the output value by (default is 1)
        break_bool (bool, optional): whether or not to break if there is damage (default is True)
        accumulation_cnfg (None | dict, optional): if None, does not accumulate, if dict, accumulates with the given edges
            edges (list): edges for histogram accumulation [start, stop, step]
    '''
    def __init__(self,
                 run, key, method_info, padding=None,
                 scale=1, break_bool=True,
                 accumulation_cnfg=None):

        self.__cnfg = {'key':key, 'scale':scale, 'break_bool':break_bool, 'analyzer': type(self).__name__, 'method_info': method_info, 'padding':padding}

        self.key = key
        self.scale = scale
        self.preal = self._resolve_padding(padding, run, -1)
        self.method_info = method_info
        if (run is not None) and (method_info[0] not in [i[0] for i in run.detinfo.keys()]):
            raise KeyError(f'{method_info[0]}: detector not found in DAQ')

        if accumulation_cnfg:
            self.accumulation_cnfg = accumulation_cnfg
            self.edges = np.arange(*accumulation_cnfg['edges'])
            self.init_buffer()
        else:
            self.accumulation_cnfg = None

        super().__init__(run, method_info, self.preal, break_bool)

    def init_buffer(self):
        self.accum_dict = {
            f'{self.key}_accum': [],
        }

    def accumulate(self, data):
        tic = time.time()
        self.accum_dict[f'{self.key}_accum'].append(data[self.key])
        self._timing_update('accumulate', time.time()-tic)

    def bin_data(self):
        tic = time.time()
        output_dict = {
            f'{self.key}_accum': np.histogram(
                self.accum_dict[f'{self.key}_accum'],
                bins=self.edges
            )[0]
        }
        self.init_buffer()
        self._timing_update('binning', time.time()-tic)
        return output_dict

    def _build_output(self, evt):
        '''Build the per-shot output dict (damage check + scaled value).
        Subclasses override this to add their own keys, calling super() first.
        Returns None if the shot is damaged.'''
        val = self.check_damage(evt)
        if val is None:
            return None
        return {self.key: self.scale * val}

    def process(self, evt):
        '''Single entry point: build the output once, accumulate once.
        Not overridden by subclasses — they override _build_output/accumulate.'''
        output_dict = self._build_output(evt)
        if output_dict is None:
            return None

        if self.accumulation_cnfg:
            self.accumulate(output_dict)

        return output_dict

    def get_axes(self):
        axes_dict = {}
        axes_dict.update({self.key: None})
        return axes_dict

    @property
    def cnfg(self):
        return self.__cnfg


class GMD_DuckGoose_Analyzer(BLD_Analyzer,TimingMixin):
    '''
    Class for GMD/xGMD processing with duck/goose event sequencing

    Inherits all BLD_Analyzer functionality and adds duck/goose sorted
    xGMD sum and event count accumulation.

    Additional Inits (in accumulation_cnfg)
        duck_goose_seq (list[list[tuple]]): list of two lists of tuples where each
            sublist defines the event code conditions for duck and goose respectively
            e.g. [[('evr', 136), ('evr', 280)], [('evr', 136), ('evr', 281)]]
    '''
    def __init__(self,
                 run, key, method_info, padding=None,
                 scale=1, break_bool=True,
                 accumulation_cnfg=None):

        self.duck_goose_seq = accumulation_cnfg['duck_goose_seq']
        self.birds = ['duck', 'goose']
        self.init_timing(run)

        super().__init__(run, key, method_info, padding,
                         scale=scale,
                         break_bool=break_bool,
                         accumulation_cnfg=accumulation_cnfg)

    def init_buffer(self):
        super().init_buffer()
        for bird in self.birds:
            self.accum_dict[f'{self.key}_{bird}_sum']  = 0.0
            self.accum_dict[f'{self.key}_{bird}_nevt'] = 0

    def _build_output(self, evt):
        output_dict = super()._build_output(evt)
        if output_dict is None:
            return None

        self._evrs, self._destination = self.read_timing(evt)

        for bird, seq in zip(self.birds, self.duck_goose_seq):
            output_dict[f'{self.key}_{bird}_q'] = int(
                check_sequence(self._evrs, self._destination, seq)
            )

        return output_dict

    def accumulate(self, data):
        tic = time.time()
        super().accumulate(data)                 # base GMD accumulation (append value)
        for bird, seq in zip(self.birds, self.duck_goose_seq):
            if check_sequence(self._evrs, self._destination, seq):
                self.accum_dict[f'{self.key}_{bird}_sum']  += data[self.key]
                self.accum_dict[f'{self.key}_{bird}_nevt'] += 1
        self._timing_update('accumulate', time.time()-tic)

    def bin_data(self):
        tic = time.time()
        output_dict = {}
        for bird in self.birds:
            output_dict[f'{self.key}_{bird}_sum']  = self.accum_dict[f'{self.key}_{bird}_sum']
            output_dict[f'{self.key}_{bird}_nevt'] = self.accum_dict[f'{self.key}_{bird}_nevt']
        output_dict.update(super().bin_data())
        self._timing_update('binning', time.time()-tic)
        return output_dict

    @property
    def cnfg(self):
        cnfg = super().cnfg.copy()
        cnfg.update({'duck_goose_seq': self.duck_goose_seq, 'analyzer': 'GMD_DuckGoose_Analyzer'})
        return cnfg
   
class scan_Analyzer(AnalyzerBase):
    '''
    Class for scan processing

    Inits
        run: psana run object
        key (str): detector output name
        break_bool (bool, optional): whether or not to break if there is damage (default is True)
    '''

    def __init__(self,
                 run,key, padding=None,
                 break_bool = False, nvar=None):

        #define config to be possibly called later
        self.__cnfg = {'key':key, 'break_bool':break_bool, 'analyzer': type(self).__name__, 'padding':padding}

        self.key = key

        padding = self._resolve_padding(padding, run, np.nan)

        #honour the config break_bool per scan method (don't clobber the parameter)
        psana_methods,preal,break_bools = [],[],[]
        if run is not None:
            scaninfo = list(run.scaninfo.items())
            for nested_scan_methods in scaninfo[2:]:
                psana_methods.append(nested_scan_methods[0][0])
                preal.append(padding)
                break_bools.append(break_bool)
        else:
            for i in range(nvar):
                psana_methods.append(None)
                preal.append(padding)
                break_bools.append(break_bool)

        self.__cnfg.update({'scan_methods': psana_methods})

        super().__init__(run,
                         psana_methods,
                         preal,
                         break_bools)
    
    def _build_output(self, evt):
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

        return output_dict

    def process(self, evt):
        '''
        Output the output from _build_output
        '''

        output_dict = self._build_output(evt)

        if output_dict is None:
            return None

        return output_dict

    def get_axes(self):
        axes_dict = {}

        for i in range(len(self.__cnfg['scan_methods'])):
            axes_dict.update({self.key+'_'+str(i): None})

        return axes_dict
        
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
                 run,key,method_info, padding=None,
                 break_bool=False):
        
        #define config to be possibly called later
        self.__cnfg = {'key':key, 'break_bool':break_bool, 'analyzer': type(self).__name__, 'method_info':method_info, 'padding':padding}

        #save keys for later
        self.key = key
        self.method_info = method_info

        #check that detector is in DAQ
        if (run is not None) and (method_info not in [i[0] for i in run.epicsinfo.keys()]):
            raise KeyError(f'{method_info}: EPICS variable not found')

        #Instantiate base class
        super().__init__(run, method_info, self._resolve_padding(padding, run, -1), break_bool)

    def _build_output(self, evt):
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

        return output_dict

    def process(self, evt):
        '''
        Output the output from _build_output
        '''

        output_dict = self._build_output(evt)

        if output_dict is None:
            return None

        return output_dict

    def get_axes(self):
        axes_dict = {}

        axes_dict.update({self.key: None})

        return axes_dict

    @property
    def cnfg(self):
        return self.__cnfg

class ATMAnalyzer_SMD(AnalyzerBase,TimingMixin,GMD_Mixin):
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
                 run, key, method_info,
                 #ATM configurations are necessary for edge finding (should edge finding even be mandatory?)
                 # could just plot it and not calculate the edge
                 ATMcnfg,
                 tmo_dest,
                 padding=None,
                break_bool = True,
                return_ATM_rc = False,
                return_all_data = False,
                #Accumulation configuration
                accumulation_cnfg = None,
                ):
    
        self.key = key
        self.__cnfg = {
            'key': key,
            'break_bool': break_bool,
            'tmo_dest': tmo_dest,
            'ATMcnfg': ATMcnfg,
            'return_ATM_rc': return_ATM_rc,
            'return_all_data': return_all_data,
            'analyzer': type(self).__name__,
            'method_info': method_info,
        }
        
        if (run is not None) and (method_info[0] not in [i[0] for i in run.detinfo.keys()]):
            raise KeyError('Dector not found in DAQ')


        self.tmo_dest = tmo_dest 
        
        # defining attributes
        self.atm_analyzer = ATMAnalyzer(**ATMcnfg)
    
        self.return_ATM_rc = return_ATM_rc
        self.return_all_data = return_all_data

        #preallocate 
        padding = self._resolve_padding(padding, run, [np.ones(2048)*-1, np.ones(288)*-1, -1])
        self.preal = padding

        # initialize timing methods
        self.init_timing(run)

        if accumulation_cnfg:
            self.accumulation_cnfg = accumulation_cnfg
            self.edges = {
                'epos':    np.arange(*accumulation_cnfg['epos_edges']),
                'eheight': np.arange(*accumulation_cnfg['eheight_edges']),
                'esnr':    np.arange(*accumulation_cnfg['esnr_edges']),
            }

            # optional xgmd binning
            if 'xgmd_edges' in accumulation_cnfg:
                self.init_gmd(run) 
                self.xgmd_edges = np.arange(*accumulation_cnfg['xgmd_edges'])
                self.xgmd_bins  = 0.5*(self.xgmd_edges[:-1] + self.xgmd_edges[1:])
                self.xgmd_binning = True
            else:
                self.xgmd_binning = False

            self.init_buffer()
        else:
            self.accumulation_cnfg = None

        self.birds = ['duck', 'goose']

        self.duck_goose_seq = [[self.tmo_dest[0], ('evr', ATMcnfg['evt_IRon'])], # duck sequence
                                     [self.tmo_dest[0], ('evr', ATMcnfg['evt_mistime'])]] # goose sequence

        #Initialize base class with the psana methods
        super().__init__(run, method_info,
                         padding,
                         3*[break_bool])

    def init_buffer(self):

        self.accum_dict = {}

        for bird in ['duck','goose']:
            self.accum_dict.update({f'{self.key}_epos_{bird}_accum' : []})
            self.accum_dict.update({f'{self.key}_eheight_{bird}_accum' : []})
            self.accum_dict.update({f'{self.key}_esnr_{bird}_accum' : []})

        if self.xgmd_binning:
            for bird in ['duck', 'goose']:
                self.accum_dict[f'{self.key}_eheight_{bird}_xgmd_sum']  = np.zeros_like(self.xgmd_bins)
                self.accum_dict[f'{self.key}_eheight_{bird}_xgmd_nevt'] = np.zeros_like(self.xgmd_bins)
                self.accum_dict[f'{self.key}_esnr_{bird}_xgmd_sum']     = np.zeros_like(self.xgmd_bins)
                self.accum_dict[f'{self.key}_esnr_{bird}_xgmd_nevt']    = np.zeros_like(self.xgmd_bins)
    
    def _build_output(self,evt):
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

        tic = time.time()

        #Unpack the data
        imtt = detector_readout_values.astype(float)

        #Use destination or event codes to dermine x-ray destination
        evrs, destination = self.read_timing(evt)
        
        xrays_on_q = check_sequence(evrs, destination, self.tmo_dest)

        for bird, seq in zip(self.birds, self.duck_goose_seq):
            output_dict[f'{self.key}_{bird}_q'] = int(check_sequence(evrs, destination, seq))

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
            # filtered trace is only consumed here, so only pay for it here
            r_contra_filt = spn.gaussian_filter(r_contra, 3)
            output_dict.update(
                {
                    self.key + "_r_contra": r_contra, #2048
                    self.key + "_r_contra_filt": r_contra_filt, #2048
                    self.key + "_is_bg": int(is_bg),  # bool is not h5-serializable via smalldata
                    self.key + "_bkg": (self.atm_analyzer.bg
                                        if self.atm_analyzer.bg is not None
                                        else -1 * np.ones_like(imtt)),
                    self.key + "_r_contra_mean": r_contra[self.atm_analyzer.roi].mean(),
                    self.key + "_imtt" : imtt
                }
            )

        self._timing_update('analyze',time.time()-tic)
        

        return output_dict

    def process(self, evt):
        '''
        Output the output from _build_output
        '''

        output_dict = self._build_output(evt)

        if output_dict is None:
            return None

        if self.accumulation_cnfg:
            if not self.return_all_data:
                raise ValueError('return_all_data must be True to use accumulation_cnfg in ATMAnalyzer_SMD')
            if self.xgmd_binning:
                output_dict[f'{self.key}_xgmd'] = self.read_gmd(evt)
            self.accumulate(output_dict)

        return output_dict

    def get_axes(self):
        axes_dict = {}

        axes_dict.update({self.key+'_epos': None,
                            self.key + '_eheight': None,
                            self.key + '_esnr': None})

        if self.return_ATM_rc:
            axes_dict.update({self.key + '_rc': np.arange(2048)})

        if self.return_all_data:
            axes_dict.update({
                self.key + '_r_contra': np.arange(2048),
                self.key + '_r_contra_filt': np.arange(2048),
                self.key + '_is_bg': None,
                self.key + '_bkg': np.arange(2048),
                self.key +'_r_contra_mean': None
            })

        axes_dict.update({
            self.key + '_r_contra': np.arange(2048),
            self.key + '_r_contra_filt': np.arange(2048),
            self.key + '_is_bg': None,
            self.key + '_bkg': np.arange(2048),
            self.key +'_r_contra_mean': None
        })

        return axes_dict

    def accumulate(self, data):

        tic = time.time()

        if data[self.key + "_is_bg"]:
            bird = 'goose'
        else:
            bird = 'duck'

        self.accum_dict[f'{self.key}_epos_{bird}_accum'].append(data[self.key + '_epos'])
        self.accum_dict[f'{self.key}_eheight_{bird}_accum'].append(data[self.key + '_eheight'])
        self.accum_dict[f'{self.key}_esnr_{bird}_accum'].append(data[self.key + '_esnr'])


        # optional xgmd binning
        if self.xgmd_binning:
            xgmd_val = data.get(f'{self.key}_xgmd', -1)
            xgmd_idx = np.searchsorted(self.xgmd_edges, xgmd_val) - 1
            if 0 <= xgmd_idx < len(self.xgmd_bins):
                self.accum_dict[f'{self.key}_eheight_{bird}_xgmd_sum'][xgmd_idx]  += data[self.key + '_eheight']
                self.accum_dict[f'{self.key}_eheight_{bird}_xgmd_nevt'][xgmd_idx] += 1
                self.accum_dict[f'{self.key}_esnr_{bird}_xgmd_sum'][xgmd_idx]     += data[self.key + '_esnr']
                self.accum_dict[f'{self.key}_esnr_{bird}_xgmd_nevt'][xgmd_idx]    += 1
        
        self._timing_update('accumulate',time.time()-tic)

    def bin_data(self):

        tic = time.time()
        output_dict = {}

        for bird in ['duck', 'goose']:
            output_dict[f'{self.key}_epos_{bird}_accum'] = np.histogram(
                self.accum_dict[f'{self.key}_epos_{bird}_accum'], bins=self.edges['epos'])[0]
            output_dict[f'{self.key}_eheight_{bird}_accum'] = np.histogram(
                self.accum_dict[f'{self.key}_eheight_{bird}_accum'], bins=self.edges['eheight'])[0]
            output_dict[f'{self.key}_esnr_{bird}_accum'] = np.histogram(
                self.accum_dict[f'{self.key}_esnr_{bird}_accum'], bins=self.edges['esnr'])[0]


        if self.xgmd_binning:
            for bird in ['duck', 'goose']:
                output_dict[f'{self.key}_eheight_{bird}_xgmd_sum']  = self.accum_dict[f'{self.key}_eheight_{bird}_xgmd_sum']
                output_dict[f'{self.key}_eheight_{bird}_xgmd_nevt'] = self.accum_dict[f'{self.key}_eheight_{bird}_xgmd_nevt']
                output_dict[f'{self.key}_esnr_{bird}_xgmd_sum']     = self.accum_dict[f'{self.key}_esnr_{bird}_xgmd_sum']
                output_dict[f'{self.key}_esnr_{bird}_xgmd_nevt']    = self.accum_dict[f'{self.key}_esnr_{bird}_xgmd_nevt']

        self.init_buffer()

        self._timing_update('binning',time.time()-tic)

        return output_dict

    @property
    def cnfg(self):
        return self.__cnfg

class ATM_Delay_Analyzer(ATMAnalyzer_SMD):
    '''
    Class that extends the ATM analyzer with a nominal delay output based on the lxt/lxt_ttc setting
    '''

    def __init__(self,
                    #necessary arguments for instantiation: psana run object and the dets key name
                    run, key, method_info,
                    #ATM configurations are necessary for edge finding (should edge finding even be mandatory?)
                    # could just plot it and not calculate the edge
                    ATMcnfg,
                    tmo_dest,
                    #additional arguments for delay
                    timing_detector,
                    pix2fs,
                    pix0,
                    #other constraints 
                    padding=None,
                    break_bool = True,
                    return_ATM_rc = False,
                    return_all_data = False,
                    #Accumulation configuration
                    accumulation_cnfg = None,
                    ):

        self.init_timing(run)

        if 'ttc' in timing_detector:
            if run is None:
                self.timing_detector = lambda x: -1
            else:
                self.timing_detector = run.Detector(timing_detector)
        else:
            self.timing_detector = lambda x: 0

        self.calib = lambda x: pix2fs * (x - pix0)
        self.cnfg_update = {'timing_detector':timing_detector, 'pix2fs':pix2fs, 'pix0':pix0, 'accumulation_cnfg':accumulation_cnfg}

        if accumulation_cnfg:
            self.delay_edges = np.arange(*accumulation_cnfg['delay_edges'])

        super().__init__(run, key, method_info,
                         ATMcnfg, tmo_dest, padding, break_bool,
                         return_ATM_rc, return_all_data, accumulation_cnfg)

    def init_buffer(self):
        super().init_buffer()

        self.accum_dict[f'{self.key}_delays_duck'] = []
        self.accum_dict[f'{self.key}_delays_goose'] = []

    def _build_output(self, evt):
        output_dict = super()._build_output(evt)

        if output_dict is None:
            return None

        tic = time.time()

        if output_dict[f'{self.key}_epos'] == -1:
            output_dict.update({f'{self.key}_delay': -1.0})
        else:
            timing_offset = self.timing_detector(evt) 

            if timing_offset is None:
                return None

            output_dict.update({f'{self.key}_delay': self.calib(output_dict[f'{self.key}_epos']) + timing_offset})

        self._timing_update('analyze', time.time()-tic)

        return output_dict


    def accumulate(self, data):

        tic = time.time()
        super().accumulate(data)

        for bird in self.birds:
            if data.get(f'{self.key}_{bird}_q'):
                self.accum_dict[f'{self.key}_delays_{bird}'].append(data.get(f'{self.key}_delay'))

        self._timing_update('accumulate', time.time()-tic)

    def bin_data(self):
        tic = time.time()

        output_dict = {}

        for bird in self.birds:
            output_dict.update({f'{self.key}_delays_{bird}_accum': np.histogram(self.accum_dict[f'{self.key}_delays_{bird}'], bins=self.delay_edges)[0]})

        output_dict.update(super().bin_data())

        self._timing_update('binning', time.time()-tic)

        return output_dict

    @property
    def cnfg(self):
        cnfg = super().cnfg.copy()
        cnfg.update(self.cnfg_update)
        return cnfg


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
                 run, key, method_info,
                 #below this are the optional arguments unpacked from the values in dets
                 invert_waveform, padding=None, break_bool=True, channels=None, roi=(0,59400), return_waveform=False, hf_cnfg=None, integrate=None,
                 #accumulation configuration
                 accumulation_cnfg = None):

        #Define config to be possibly called later
        self.__cnfg = {'key':key, 'invert_waveform':invert_waveform, 'channels':channels, 'break_bool':break_bool, 'roi':roi, 'return_waveform':return_waveform, 'hf_cnfg':hf_cnfg, 'integrate':integrate, 'analyzer': type(self).__name__, 'method_info':method_info, 'padding':padding}

        #convert tof to hsd indices
        #roi
        if roi is not None:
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
        self.key = key
        self.method_info = method_info


        #check that detector exists in DAQ ## ADD IN ALL ANALYZER CLASSES
        if (run != None) and (method_info[0] not in [i[0] for i in run.detinfo.keys()]):
            raise KeyError(f'{method_info[0]}: detector not found in DAQ')

        #set baselines and scalings
        if (method_info[-1] == 'padded') and (run is not None):
            self.baseline = float(run.Detector(method_info[0]).raw._seg_configs()[0].config.user.fex.corr.baseline)
            self.scale = 1/16
        else:
            self.baseline = 2048.0
            self.scale = 1

        if invert_waveform:
            self.scale *= -1

        #if channels is none, we need to parse what channels exist in detector
        if run is not None:
            possible_channels = run.Detector(method_info[0]).raw._seg_configs().keys()
        elif channels is None:
            raise ValueError('You need to define channels if run = None')

        if channels is None:
            self.channels = [i for i in possible_channels]
        else:
            self.channels = channels

        if hf_cnfg is not None:
            if isinstance(hf_cnfg, list):
                if (len(hf_cnfg) != len(self.channels)):
                    raise ValueError(f'hf_cnfg length must match the number of channels or be a single dictionary, currently {len(hf_cnfg)} for {len(self.channels)} channels')
            elif isinstance(hf_cnfg, dict):
                hf_cnfg = [hf_cnfg for i in self.channels]
            else:
                raise TypeError(f'hf_cnfg is not a supported type: {type(hf_cnfg)}')
        
        self.hf_cnfg = hf_cnfg

        #preallocate for all possible channels: use config padding if given (and validate it
        #against the detector gate length), else derive the default (requires a live run)
        if run is not None:
            if method_info[-1] == 'waveforms':
                attr = 'raw'
            elif method_info[-1] == 'padded':
                attr = 'fex'
            preal_single_ns = getattr(getattr(run.Detector(method_info[0]).raw._seg_configs()[0].config.user, attr), 'gate_ns')
            preal_single_hsd = int(preal_single_ns*0.160*13/14)*40
            if padding is None:
                self.preal = gen_hsd_padding(self.channels, preal_single_hsd)
            else:
                if padding[list(padding.keys())[0]][0].shape[0] != preal_single_hsd:
                    raise ValueError(f'Incorrect gate_ns padding detected for {key}: {method_info}. Got {padding[list(padding.keys())[0]][0].shape[0]} but Should be: {preal_single_hsd} ({preal_single_ns} ns). Adjust in general_config.py @ "padding": gen_hsd_padding(..., {preal_single_hsd})')
                self.preal = padding
        elif padding is not None:
            self.preal = padding
        else:
            raise ValueError('padding must be supplied in the config when run is None (offline)')

        if roi is not None:
            self.roi_inds = np.arange(*roi)
        else:
            self.roi_inds = np.arange(self.preal[self.channels[0]][0].shape[0])
        # per-shot roi selection as a view; roi_inds stays for axes and buffer lengths
        self.roi_slice = slice(self.roi_inds[0], self.roi_inds[-1] + 1)

        # accumulation and binning instantiation
        if accumulation_cnfg:
            self.accumulation_cnfg = accumulation_cnfg
            if self.hf_cnfg is not None:
                self.edges = {
                    'max':          np.arange(*self.accumulation_cnfg['hsd_max_edges']),
                    'times':        np.arange(*self.accumulation_cnfg['times_edges']),
                    'peak_heights': np.arange(*self.accumulation_cnfg['peak_heights_edges']),
                }
            self.init_buffer()
        else:
            self.accumulation_cnfg = None
        
        #Initialize base class with the psana methods
        super().__init__(run, method_info, self.preal, break_bool)


    def _build_output(self, evt):
        '''
        Build the per-shot output dictionary (no accumulation).
        Subclasses override this to add detector-specific outputs; accumulation
        happens once in process() after the full dict is built.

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
        if wf is None:
            return None

        tic = time.time()

        for chan_ind, chan in enumerate(self.channels):

            #read out the hsd data corresponding to the channel
            hsd_data = wf[chan]
            
            # process the waveform (baseline subtraction and/or FEX scaling)
            hsd_data_analog = self.scale * (hsd_data[0] - self.baseline)

            #filter on roi
            hsd_data_analog = hsd_data_analog[self.roi_slice]
            hsd_data_times = hsd_data['times'][self.roi_slice]

            # Possibility to integrate the waveform itself
            # if self.integrate_inds is not None:
            #     output_dict.update({self.key+'_wf_integrate_'+str(chan): np.sum(hsd_data_analog[self.integrate_inds])})

            #if we are returning waveform, add that to the output dictionary
            if self.return_waveform:
                output_dict.update({self.key+'_'+str(chan): hsd_data_analog})

            #add wf max
            output_dict.update({self.key+'_max_'+str(chan): np.max(hsd_data_analog)})

            # Instantiate the accumulation data-structure for the values that will be in thisprocessor
            if self.hf_cnfg != None:
                #hitfind
                hits, params = sps.find_peaks(hsd_data_analog, **self.hf_cnfg[chan_ind])
    
                #output the hf parameters
                output_dict.update({'var_'+self.key+'_times_'+str(chan): hsd_data_times[hits]})

                if self.integrate_inds is not None:
                    temp_inds = np.argwhere((hsd_data_times[hits] >= self.integrate_times[0]) & (hsd_data_times[hits] <= self.integrate_times[1])).flatten()
                    output_dict.update({self.key+'_integrate_'+str(chan): temp_inds.shape[0]})

                for pk_find_params, pk_find_params_vals in params.items():
                    output_dict.update({'var_'+self.key+'_'+pk_find_params+'_'+str(chan): pk_find_params_vals})


        self._timing_update('analyze',time.time()-tic)

        return output_dict

    def process(self, evt):
        # build the full output (subclasses extend _build_output), then accumulate once
        output_dict = self._build_output(evt)

        if output_dict is None:
            return None

        if self.accumulation_cnfg:
            self.accumulate(output_dict)

        return output_dict

    def get_axes(self):
        axes_dict = {}

        for chan in self.channels:
            if self.return_waveform:
                axes_dict.update({self.key+'_'+str(chan): (np.arange(self.roi_inds.shape[0])+self.roi_inds[0]) * 168.353e-6})

            axes_dict.update({self.key+'_max_'+str(chan): None})

            if self.hf_cnfg != None:

                axes_dict.update({'var_'+self.key+'_times_'+str(chan): None})

                if self.integrate_inds is not None:
                    axes_dict.update({self.key+'_integrate_'+str(chan): None})

        return axes_dict
        
    def accumulate(self, data):

        tic = time.time()

        for chan in self.channels:

            if self.return_waveform:
                self.accum_dict[self.key+'_'+str(chan)+ '_accum'] += data[self.key+'_'+str(chan)]
            

            if self.hf_cnfg != None:
                self.accum_dict[self.key+'_max_'+str(chan)+ '_accum'].append(data[self.key+'_max_'+str(chan)])
                self.accum_dict[self.key+'_times_'+str(chan)+ '_accum'].extend(data['var_' + self.key+'_times_'+str(chan)])
                self.accum_dict[self.key+'_peak_heights_'+str(chan)+ '_accum'].extend(data['var_' + self.key+'_peak_heights_'+str(chan)])

        self._timing_update('accumulate', time.time()-tic)

    def init_buffer(self):
        self.accum_dict = {}

        for chan in self.channels:
            if self.return_waveform:
                self.accum_dict[f'{self.key}_{chan}_accum'] = np.zeros(len(self.roi_inds))
            self.accum_dict[f'{self.key}_integrate_{chan}_accum'] = []
            if self.hf_cnfg is not None:
                self.accum_dict[f'{self.key}_max_{chan}_accum'] = []
                self.accum_dict[f'{self.key}_times_{chan}_accum'] = []
                self.accum_dict[f'{self.key}_peak_heights_{chan}_accum'] = []

    def bin_data(self):

        tic = time.time()

        output_dict = {}

        for chan in self.channels:
            if self.return_waveform:
                output_dict[f'{self.key}_{chan}_accum'] = self.accum_dict[f'{self.key}_{chan}_accum']



            if self.hf_cnfg is not None:
                output_dict[f'{self.key}_times_{chan}_accum'] = np.histogram(
                    self.accum_dict[f'{self.key}_times_{chan}_accum'],
                    bins=self.edges['times']
                )[0]
                output_dict[f'{self.key}_peak_heights_{chan}_accum'] = np.histogram(
                    self.accum_dict[f'{self.key}_peak_heights_{chan}_accum'],
                    bins=self.edges['peak_heights']
                )[0]
                output_dict[f'{self.key}_max_{chan}_accum'] = np.histogram(
                    self.accum_dict[f'{self.key}_max_{chan}_accum'],
                    bins=self.edges['max']
                )[0]

        self.init_buffer()  # flush after binning

        self._timing_update('binning',time.time()-tic)

        return output_dict

    @property
    def cnfg(self):
        return self.__cnfg




#####################################
#####################################
#####################################

DREAM_ANA_PATH = '/sdf/home/x/xiangli/dream'

def load_pyasort(dream_ana_path=DREAM_ANA_PATH):
    """Import PyASort (only needed when reconstruction='sorter')."""
    if dream_ana_path not in sys.path:
        sys.path.append(dream_ana_path)
    from dream.lib.libASort import PyASort
    return PyASort

class HSD_DREAM_Analyzer(AnalyzerBase):


    '''
    Inits
        run: psana run object, or None (offline op tabulation: nothing is read)
        
        key (str): output name
        
        cfd_cnfg (dict): {wire: {chan: PyCFD params}}, one entry per wire/channel (required).
                         PyCFD params: sample_interval, delay, fraction, threshold, walk, polarity
                         ('Positive'/'Negative'), timerange_low, timerange_high, offset; all in the
                         units of the HSD 'times' array (s) and of the baseline-subtracted, inverted trace
        
        spec_side (str): 'l' or 's', prefix of the DREAM hsd names (dream_hsd_{side}{wire})
        
        wires (list[str]): subset of ['mcp','u','v','w']
        
        channels (dict): wire -> wanted channels; if a wanted channel does not exist the
                         wire falls back to all channels the detector (or padding) has
        
        hsd_method (str): 'padded' (fex) or 'waveforms' (raw)
        
        invert_waveform (bool): flip the hsd trace by multiplying by -1, do for negative going traces
        
        roi (None | tuple): same convention as HSD_Analyzer (s, us or HSD index); None = full gate (*** WIP ***)
        
        padding (None | dict): wire -> {chan: {0: array, 'times': array}} (see gen_hsd_padding).
                               Derived from the run when None; REQUIRED when run is None.
        
        break_bool (bool): drop the shot if any wire is damaged
        
        accumulation_cnfg (None | dict): {'times_edges': [lo, hi, step]} to histogram hit times
        
         hr_cnfg (dict): HitFinder (hexanode reconstruction) parameters (HR_KEYS), times in ns, positions in mm.
                Outputs var_{key}_t (s), var_{key}_y, var_{key}_z (mm) and {key}_n per shot.
                Needs all of mcp[0], u/v/w[0,1].
                The sorter additionally needs SORTER_KEYS (pos_offset_x/y, w_offset, dtime_dld,
                dtime_mcp, mth_max, max_hits); the hitfinder ignores them.
        
        reconstruction (str): 'hitfinder' (dream_ana dld_shf, pure python) or 'sorter' (dream_ana dld,
                RoentDek PyASort, imported from DREAM_ANA_PATH). Same outputs; the sorter also gives
                var_{key}_m (method code) and, per shot, one tsum/diff value per layer (NaN if not available).

        sorter_dir (None | str): directory with the sorter files (calibration_table_{side}.txt),
                e.g. .../config/dream/<exp>/<run folder>/. Required for reconstruction='sorter'.

        return_waveform (bool): also output the single-shot analog trace (roi) per wire/channel
    '''

    ALL_WIRES = ('mcp', 'u', 'v', 'w')
    LAYERS = ALL_WIRES[1:]                                                   # delay-line layers
    SIGNALS = (('mcp', 0),) + tuple((l, c) for l in LAYERS for c in (0, 1))  # (wire, channel), as DREAM_ANA
    HSD_SAMPLE_INTERVAL = 10e-6 / 59_400

    def __init__(self, run, key,  
                 cfd_cnfg, 
                 hr_cnfg,
                 reconstruction='hitfinder', sorter_dir=None,
                 spec_side='l',
                 wires=None, channels=None, hsd_method='padded',
                 invert_waveform=True, roi=None, padding=None,
                 break_bool=True, 
                 accumulation_cnfg=None,
                 return_waveform=False):

        self.HIT_RECONSTRUCTION_KEYS = ('runtime_u', 'runtime_v', 'runtime_w', 
                                        'u_diff_offset', 'v_diff_offset', 'w_diff_offset',
                                            'tsum_avg_u', 'tsum_hw_u',
                                            'tsum_avg_v', 'tsum_hw_v', 
                                                'tsum_avg_w', 'tsum_hw_w',
                                                    'f_u', 'f_v', 'f_w', 'rMCP')
        
        self.SORTER_KEYS = ('pos_offset_x', 'pos_offset_y', 'w_offset', 'dtime_dld', 'dtime_mcp', 'mth_max', 'max_hits')
        self.SORTER_SETTING_NAMES = ('pos_offset_x', 'pos_offset_y', 'tsum_hw_u', 'tsum_hw_v', 'tsum_hw_w',
                                     'f_u', 'f_v', 'f_w', 'w_offset', 'runtime_u', 'runtime_v', 'runtime_w',
                                     'rMCP', 'dtime_dld', 'dtime_mcp', 'mth_max')   # order of dld.py's init_sorter call

        self.HIT_RECONSTRUCTION_LAYERS = ('u', 'v', 'w')
        self.HIT_RECONSTRUCTION_SIGNALS = (('mcp', 0), ('u', 0), ('u', 1), ('v', 0), ('v', 1), ('w', 0), ('w', 1)) # formatted like DREAM_ANA


        wires = list(wires) if wires is not None else list(self.ALL_WIRES)
        channels = channels if channels is not None else {
            'mcp': [0], 'u': [0, 1], 'v': [0, 1], 'w': [0, 1]}
        padding = padding or {}

        # ---- validate arguments up front, with readable errors --------------
        unknown_wires = [w for w in wires if w not in self.ALL_WIRES]
        if unknown_wires:
            raise ValueError(f'{key}: unknown wires {unknown_wires}; allowed {self.ALL_WIRES}')
        
        if cfd_cnfg is None:
            raise ValueError(f'{key}: cfd_cnfg is required')
        
        if hsd_method not in ('padded', 'waveforms'):
            raise ValueError(f"{key}: hsd_method must be 'padded' or 'waveforms', got {hsd_method!r}")
        
        missing_channel = [w for w in wires if w not in channels]
        if missing_channel:
            raise KeyError(f'{key}: channels has no entry for wires {missing_channel}')
        
        if run is None:
            missing_chennel_padding = [w for w in wires if w not in padding]
            if missing_chennel_padding:
                raise ValueError(f'{key}: padding for wires {missing_chennel_padding} must be supplied when run is None (offline)')

        self.__cnfg = {'key': key, 'spec_side': spec_side, 'wires': wires, 'channels': channels,
                       'hsd_method': hsd_method, 'invert_waveform': invert_waveform, 'roi': roi,
                       'cfd_cnfg': cfd_cnfg, 'break_bool': break_bool,
                       'reconstruction': reconstruction, 'sorter_dir': sorter_dir,
                       'analyzer': type(self).__name__}

        self.key = key
        self.spec_side = spec_side
        self.wires = wires
        self.hsd_method = hsd_method
        self.return_waveform = return_waveform
        self.cfd = {}

        missing_hr = [k for k in self.HIT_RECONSTRUCTION_KEYS if k not in hr_cnfg]
        if missing_hr:
            raise KeyError(f'{key}: hr_cnfg missing {missing_hr}')
        
        self.reconstruction_method = reconstruction

        if reconstruction == 'hitfinder':
            self.hitfinder = HitFinder(hr_cnfg)
            self.hitfinder.reconstruction_k_diag_tsum = True
            self.hitfinder.reconstruction_k_diag_diff = True

        else:
            missing_sorter = [k for k in self.SORTER_KEYS if k not in hr_cnfg]
            if missing_sorter:
                raise KeyError(f'{key}: hr_cnfg missing {missing_sorter} (needed for the sorter)')

            if not sorter_dir:
                raise ValueError(f'{key}: sorter_dir is required for reconstruction="sorter"')
            
            sorter_dir = sorter_dir.rstrip('/') + '/'

            # The table is read by the sorter library itself from sorter_dir (init_sorter);
            # a missing file is silent there, so check here.

            calibration_file = f'{sorter_dir}calibration_table_{spec_side}.txt'
            
            if not os.path.isfile(calibration_file):
                raise FileNotFoundError(f'{key}: {calibration_file} not found')

            self.sorter = load_pyasort()()
            s_corr, p_corr = 1, 1      # as dream_ana dld.py
            self.sorter.init_sorter(sorter_dir, spec_side, 0, 1, s_corr, p_corr,
                                    *[hr_cnfg[k] for k in self.SORTER_SETTING_NAMES])

            self.sorter_max_peaks = hr_cnfg['max_hits'] * len(self.HIT_RECONSTRUCTION_SIGNALS)

            # per-signal offsets (ns) subtracted before sorting, as dld.py
            self.sorter_offsets = {'mcp': 0.}
            for layer in self.HIT_RECONSTRUCTION_LAYERS:
                avg, diff_offset = hr_cnfg[f'tsum_avg_{layer}'], hr_cnfg[f'{layer}_diff_offset']
                self.sorter_offsets[f'{layer}1'] = (avg + diff_offset) / 2
                self.sorter_offsets[f'{layer}2'] = (avg - diff_offset) / 2

            
        self.sign_z = 1. if spec_side == 's' else -1.     # as dream_ana

        # ---- per-wire configuration -----------------------------------------
        self.dream_hsd_configuration = {}
        padding_list = []
        for wire in wires:
            wire_det_name = f'dream_hsd_{spec_side}{wire}'
            wanted_channels = list(channels[wire])

            if run is not None:
                if wire_det_name not in [i[0] for i in run.detinfo.keys()]:
                    raise KeyError(f'{wire_det_name}: detector not found in DAQ')
                seg_configs = run.Detector(wire_det_name).raw._seg_configs()
                possible_channels = list(seg_configs.keys())
                n_samples = val2hsd(seg_configs[possible_channels[0]].config.user.raw.gate_ns * 1e-9, 'ceil')
            else:
                seg_configs = None
                possible_channels = list(padding[wire].keys())
                n_samples = padding[wire][possible_channels[0]][0].shape[0]

        
            if all(ch in possible_channels for ch in wanted_channels):
                chans = wanted_channels
            else:
                vprint(1, f'{key}: {wire_det_name} channels {wanted_channels} not all in {possible_channels}; using {possible_channels}')
                chans = possible_channels

            # roi as one slice
            if roi is not None:
                lo, hi = val2hsd(roi[0], 'floor'), val2hsd(roi[1], 'ceil')
            else:
                lo, hi = 0, n_samples
            hi = min(hi, n_samples)
            if hi <= lo:
                raise ValueError(f'{key}: empty roi for {wire_det_name}: ({lo}, {hi}) of {n_samples} samples')

           # one PyCFD per channel
            absent_channel_cfd = [ch for ch in chans if ch not in cfd_cnfg.get(wire, {})]
            if absent_channel_cfd:
                raise KeyError(f'{key}: cfd_cnfg missing {wire} channels {absent_channel_cfd}')
            self.cfd[wire] = {ch: PyCFD({**cfd_cnfg[wire][ch],
                                         'sample_interval': self.HSD_SAMPLE_INTERVAL,
                                         'polarity': 'Positive',
                                         'offset': 0,
                                         'timerange_low': -np.inf,
                                         'timerange_high': np.inf})
                              for ch in chans}
            # baselines and scale (as HSD_Analyzer: fex baseline from the config when padded)
            if hsd_method == 'padded' and seg_configs is not None:
                baselines = {ch: float(seg_configs[ch].config.user.fex.corr.baseline) for ch in chans}
                scale = 1 / 16
            else:
                baselines = {ch: 2048.0 for ch in chans}
                scale = 1.0
            if invert_waveform:
                scale = -scale
            # padding used for damage handling
            if wire in padding:
                wire_padding = padding[wire]
            else:
                wire_padding = gen_hsd_padding(chans, n_samples)
            padding_list.append(wire_padding)
            self.dream_hsd_configuration[wire] = {
                'psana_method': (wire_det_name, 'raw', hsd_method),
                'channels': chans,
                'roi_slice': slice(int(lo), int(hi)),
                'baselines': baselines,
                'scale': scale,
            }

        missing_hexanode_components = [(w, c) for w, c in self.HIT_RECONSTRUCTION_SIGNALS
                if w not in self.dream_hsd_configuration or c not in self.dream_hsd_configuration[w]['channels']]
        if missing_hexanode_components:
            raise ValueError(f'{key}: the hexanode reconstruction needs (wire, channel) {missing_hexanode_components}')
        
        if accumulation_cnfg:
            
            self.accumulation_cnfg = accumulation_cnfg
            
            self.edges = {'times': np.arange(*accumulation_cnfg['times_edges']),
                          'peak_heights': np.arange(*accumulation_cnfg['peak_heights_edges']),
                          'tsum': np.arange(*accumulation_cnfg['tsum_edges']),
                          'diff': np.arange(*accumulation_cnfg['diff_edges']),
                          'n': np.arange(*accumulation_cnfg['n_edges']),
                          'y': np.arange(*accumulation_cnfg['y_edges']),
                          'z': np.arange(*accumulation_cnfg['z_edges']),
                          'tof': np.arange(*accumulation_cnfg['tof_edges']),
                          'r': np.arange(*accumulation_cnfg['r_edges']),
                          'm': np.arange(*accumulation_cnfg['m_edges'])}
            
            self.init_buffer()
        
        else:
        
            self.accumulation_cnfg = None

        # base class creates the psana readers; check_damage returns one entry per wire, in order
        method_info = [self.dream_hsd_configuration[w]['psana_method'] for w in wires]
        super().__init__(run, method_info, padding_list, [break_bool] * len(wires))

    # ---------------------------------------------------------------------
    def _build_output(self, evt):

        output_dict = {}
        hit_times = {}

        wf = self.check_damage(evt)


        if wf is None:
            return None

        tic = time.time()

        for wire, wire_data in zip(self.wires, wf):

            name = f'{self.key}_{wire}'

            conf = self.dream_hsd_configuration[wire]
            for chan in conf['channels']:

                d = wire_data[chan]

                analog = conf['scale'] * (d[0][conf['roi_slice']] - conf['baselines'][chan])
                times = d['times'][conf['roi_slice']]

                cfd = self.cfd[wire][chan]
                t_hits = cfd(analog, times)
                heights = cfd.get_heights(analog, times, t_hits)
                
                hit_times[(wire, chan)] = t_hits

                if self.return_waveform:
                    output_dict[f'{name}_{chan}'] = analog

                output_dict.update({
                        f'var_{name}_times_{chan}'        : t_hits,
                        f'var_{name}_peak_heights_{chan}' : heights,
                        f'var_{name}_n_{chan}'            : np.array([len(t_hits)]),
                    })

        if self.reconstruction_method == 'sorter':
            hits = self._reconstruct_sorter(hit_times)
        else:
            hits = self._reconstruct_hitfinder(hit_times)

        output_dict.update({
            f'{self.key}_n':       hits['n'],
            f'var_{self.key}_t':   hits['t'],
            f'var_{self.key}_y':   hits['y'],
            f'var_{self.key}_z':   hits['z'],
            f'var_{self.key}_m':   hits['m'],
        })

        for layer in self.HIT_RECONSTRUCTION_LAYERS:                                # time sums (about 0) and differences, ns
            output_dict.update({
                f'var_{self.key}_tsum_{layer}': hits[f'tsum_{layer}'],
                f'var_{self.key}_diff_{layer}': hits[f'diff_{layer}'],
            })

        self._timing_update('analyze', time.time() - tic)

        return output_dict

    def _reconstruct_hitfinder(self, hit_times):
        '''dream_ana dld_shf: HitFinder works in ns; returns x, y (mm) and t (ns). No method code.'''
        self.hitfinder.FindHits(*[hit_times[sig] * 1e9 for sig in self.HIT_RECONSTRUCTION_SIGNALS])
        hf = self.hitfinder.data_dict

        hits = {'n': hf['n'],
                't': hf['t'] * 1e-9,
                'y': hf['x'],                                   # relabelled as dream_ana dld_shf
                'z': self.sign_z * hf['y'],
                'm': np.array([], dtype=np.int32)}
        for layer in self.HIT_RECONSTRUCTION_LAYERS:
            hits[f'tsum_{layer}'] = hf[f'tsum_{layer}']
            hits[f'diff_{layer}'] = hf[f'diff_{layer}']
        return hits

    def _reconstruct_sorter(self, hit_times):
        '''dream_ana dld: RoentDek sorter. Times in ns with the per-signal offsets subtracted.'''
        peaks = {}
        for wire, chan in self.HIT_RECONSTRUCTION_SIGNALS:
            name = 'mcp' if wire == 'mcp' else f'{wire}{chan + 1}'
            peaks[name] = np.ascontiguousarray(hit_times[(wire, chan)] * 1e9 - self.sorter_offsets[name], dtype=float)
        n_peaks = sum(len(p) for p in peaks.values())

        hits = {'n': np.array([0]),
                't': np.array([]), 'y': np.array([]), 'z': np.array([]),
                'm': np.array([], dtype=np.int32)}
        for layer in self.HIT_RECONSTRUCTION_LAYERS:
            hits[f'tsum_{layer}'] = np.array([np.nan])
            hits[f'diff_{layer}'] = np.array([np.nan])

        if n_peaks == 0:
            return hits

        if n_peaks > self.sorter_max_peaks:                      # as dld.py: too many peaks, no hits
            hits['n'] = np.array([np.nan])
            return hits

        for name, p in peaks.items():
            self.sorter.set_peaks_arr(name, p, len(p))
        self.sorter.pre_sort()

        if self.sorter.pos_tsum_ready():
            diff_tsum = self.sorter.get_pos_tsum()               # diff_u, tsum_u, diff_v, tsum_v, diff_w, tsum_w
            for i, layer in enumerate(self.HIT_RECONSTRUCTION_LAYERS):
                hits[f'diff_{layer}'] = np.array([diff_tsum[2 * i]])
                hits[f'tsum_{layer}'] = np.array([diff_tsum[2 * i + 1]])

        self.sorter.sort()
        self.sorter.fill_hits()

        hits['n'] = np.array([self.sorter.get_hits_n()])
        hits['t'] = np.array(self.sorter.get_hits_t()) * 1e-9
        hits['y'] = np.array(self.sorter.get_hits_x())           # relabelled as dream_ana dld
        hits['z'] = self.sign_z * np.array(self.sorter.get_hits_y())
        hits['m'] = np.array(self.sorter.get_hits_method())
        return hits

    def process(self, evt):
        output_dict = self._build_output(evt)
        if output_dict is None:
            return None
        if self.accumulation_cnfg:
            self.accumulate(output_dict)
        return output_dict

    
    def accumulate(self, data):
        tic = time.time()
        
        for wire in self.wires:
            name = f'{self.key}_{wire}'
            for chan in self.dream_hsd_configuration[wire]['channels']:
                for q in ('times', 'peak_heights', 'n'):
                    self.accum_dict[f'{name}_{q}_{chan}_accum'].extend(
                        data[f'var_{name}_{q}_{chan}'])
                    
        for layer in self.HIT_RECONSTRUCTION_LAYERS:
            for q in ('tsum', 'diff'):
                self.accum_dict[f'{self.key}_{q}_{layer}_accum'].extend(
                    data[f'var_{self.key}_{q}_{layer}'])

        self.accum_dict[f'{self.key}_n_accum'].extend(data[f'{self.key}_n'])

        for q in ('y', 'z', 't','m'):                              # one entry per hit
            self.accum_dict[f'{self.key}_{q}_accum'].extend(data[f'var_{self.key}_{q}'])

        self._timing_update('accumulate', time.time() - tic)
                    
    def init_buffer(self):

        self.accum_dict = {}

        for wire in self.wires:
            for chan in self.dream_hsd_configuration[wire]['channels']:
                for q in ('times', 'peak_heights', 'n'):
                    self.accum_dict[f'{self.key}_{wire}_{q}_{chan}_accum'] = []
        
        for layer in self.HIT_RECONSTRUCTION_LAYERS:
            for q in ('tsum', 'diff'):
                self.accum_dict[f'{self.key}_{q}_{layer}_accum'] = []

        for q in ('n', 'y', 'z', 't','m'):
            self.accum_dict[f'{self.key}_{q}_accum'] = []


    def bin_data(self):
        tic = time.time()

        out = {}

        for wire in self.wires:
            for chan in self.dream_hsd_configuration[wire]['channels']:
                for q in ('times', 'peak_heights','n'):
                    k = f'{self.key}_{wire}_{q}_{chan}_accum'
                    out[k] = np.histogram(self.accum_dict[k], bins=self.edges[q])[0]

        for layer in self.HIT_RECONSTRUCTION_LAYERS:                                # H[diff bin, tsum bin]
            out[f'{self.key}_tsum_diff_{layer}_accum'] = np.histogram2d(
                self.accum_dict[f'{self.key}_diff_{layer}_accum'],
                self.accum_dict[f'{self.key}_tsum_{layer}_accum'],
                bins=(self.edges['diff'], self.edges['tsum']))[0]
        
        y, z, t = (self.accum_dict[f'{self.key}_{q}_accum'] for q in ('y', 'z', 't'))

        out[f'{self.key}_n_accum'] = np.histogram(self.accum_dict[f'{self.key}_n_accum'],
                                                  bins=self.edges['n'])[0]

        out[f'{self.key}_m_accum'] = np.histogram(self.accum_dict[f'{self.key}_m_accum'],
                                                  bins=self.edges['m'])[0]
        
        out[f'{self.key}_r_accum'] = np.histogram(np.hypot(y, z), bins=self.edges['r'])[0]

        out[f'{self.key}_detector_accum'] = np.histogram2d(            
            z, y, bins=(self.edges['z'], self.edges['y']))[0]
        
        out[f'{self.key}_fish_y_accum'] = np.histogram2d(              
            y, t, bins=(self.edges['y'], self.edges['tof']))[0]
        
        out[f'{self.key}_fish_z_accum'] = np.histogram2d(              
            z, t, bins=(self.edges['z'], self.edges['tof']))[0]

        self.init_buffer()

        self._timing_update('binning', time.time() - tic)

        return out

    def get_axes(self):
        axes_dict = {}

        return axes_dict

    @property
    def cnfg(self):
        return self.__cnfg


class HSD_fly_scan_Analyzer(HSD_Analyzer, EPICSMixin):
    '''
    total hits vs an DAQ-EPICS PV.
    Similar to HSD_scan_Analyzer except PV value discovered shot-by-shot into a fixed data buffer
    of rows.
    '''
    def __init__(self, run, key, method_info,
                 invert_waveform, padding=None,
                 break_bool=True, channels=None, roi=(0, 59400),
                 return_waveform=False, hf_cnfg=None, integrate=None,
                 accumulation_cnfg=None):

        # which PV + rounding, from config
        self.pv_name  = accumulation_cnfg.get('pv_name', None)
        self.pv_round = accumulation_cnfg.get('pv_round', 3)   # decimals to quantize
        self.init_epics_var(run, self.pv_name)

        super().__init__(run, key, method_info,
                         invert_waveform=invert_waveform, padding=padding,
                         break_bool=break_bool, channels=channels, roi=roi,
                         return_waveform=return_waveform, hf_cnfg=hf_cnfg,
                         integrate=integrate, accumulation_cnfg=accumulation_cnfg)

    def init_buffer(self):
        super().init_buffer()
        self.scan_buffer = self.accumulation_cnfg.get('scan_buffer', 100)

        # discovery state (worker-side, NOT shipped except via pv_values)
        self.pv_to_row = {}
        self.n_seen    = 0

        # fixed-shape accumulators (shipped to server)
        self.accum_dict[f'{self.key}_pv_values'] = np.full(self.scan_buffer, np.nan)
        self.accum_dict[f'{self.key}_pv_nevt']   = np.zeros(self.scan_buffer)
        for chan in self.channels:
            self.accum_dict[f'{self.key}_{chan}_pv_counts'] = np.zeros(self.scan_buffer)

    def read_pv_row(self, evt):
        val = self.read_epics(evt)
        if val is None or val == self.epics_preal:
            return -1
        key = round(float(val), self.pv_round)
        if key not in self.pv_to_row:
            if self.n_seen >= self.scan_buffer:
                return -1
            self.pv_to_row[key] = self.n_seen
            self.accum_dict[f'{self.key}_pv_values'][self.n_seen] = key
            self.n_seen += 1
        return self.pv_to_row[key]

    def _build_output(self, evt):
        output_dict = super()._build_output(evt)
        if output_dict is not None:
            output_dict[f'{self.key}_pv_row'] = self.read_pv_row(evt)
        return output_dict

    def accumulate(self, data):
        tic = time.time()
        super().accumulate(data)
        row = data.get(f'{self.key}_pv_row', -1)
        if 0 <= row < self.scan_buffer:
            self.accum_dict[f'{self.key}_pv_nevt'][row] += 1
            for chan in self.channels:
                n_hits = len(data.get(f'var_{self.key}_times_{chan}', []))
                self.accum_dict[f'{self.key}_{chan}_pv_counts'][row] += n_hits
        self._timing_update('accumulate', time.time()-tic)

    def bin_data(self):
        tic = time.time()
        output_dict = {
            f'{self.key}_pv_values': self.accum_dict[f'{self.key}_pv_values'],
            f'{self.key}_pv_nevt':   self.accum_dict[f'{self.key}_pv_nevt'],
        }
        for chan in self.channels:
            output_dict[f'{self.key}_{chan}_pv_counts'] = self.accum_dict[f'{self.key}_{chan}_pv_counts']
        output_dict.update(super().bin_data())
        self._timing_update('binning', time.time()-tic)
        return output_dict

    @property
    def cnfg(self):
        cnfg = super().cnfg.copy()
        cnfg.update({'analyzer': 'HSD_pv_flyscan_Analyzer', 'pv_name': self.pv_name})
        return cnfg

class HSD_scan_Analyzer(HSD_Analyzer,ScanMixin):

    """
    Build the scan position resolved 2D spectrum for each HSD channel
    scan buffer just to pad the 2D scan array with a maximum number of steps ~ necessary because initialization of the scan tab file is not seen everywhere
    """

    def __init__(self,
                 run, key, method_info,
                 invert_waveform, padding=None,
                 break_bool=True, channels=None, roi=(0, 59400),
                 return_waveform=False, hf_cnfg=None, integrate=None,
                 accumulation_cnfg=None):


        self.init_scantab(run)
                
        super().__init__(run, key, method_info,
                         invert_waveform=invert_waveform,
                         padding=padding,
                         break_bool=break_bool,
                         channels=channels,
                         roi=roi,
                         return_waveform=return_waveform,
                         hf_cnfg=hf_cnfg,
                         integrate=integrate,
                         accumulation_cnfg=accumulation_cnfg)


    def init_buffer(self):
        super().init_buffer()


        self.scan_buffer = self.accumulation_cnfg.get('scan_buffer',100)

        self.accum_dict[f'{self.key}_scan_spec_nevt'] = np.zeros(self.scan_buffer)
        for chan in self.channels:
            self.accum_dict[f'{self.key}_{chan}_scan_spec']  = np.zeros((self.scan_buffer,len(self.edges['times'])-1))
            
    def _build_output(self, evt):
        # extend the base output with the per-shot scan-step value
        output_dict = super()._build_output(evt)

        if output_dict is not None:
            output_dict[f'{self.key}_row'] = self.read_scan_row(evt)

        return output_dict


    def accumulate(self, data):

        tic = time.time()

        super().accumulate(data)

        row = data.get(f'{self.key}_row', -1)
        if 0 <= row < self.scan_buffer:
            self.accum_dict[f'{self.key}_scan_spec_nevt'][row] += 1
            for chan in self.channels:
                _times = data['var_'+self.key+'_times_'+str(chan)]
                hist,_ =  np.histogram(_times,self.edges['times'])
                self.accum_dict[f'{self.key}_{chan}_scan_spec'][row]  += hist
        self._timing_update('accumulate',time.time()-tic)

    def bin_data(self):

        tic = time.time()

        output_dict = {}

        output_dict[f'{self.key}_scan_spec_nevt'] = self.accum_dict[f'{self.key}_scan_spec_nevt']
        for chan in self.channels:
            output_dict[f'{self.key}_{chan}_scan_spec']  = self.accum_dict[f'{self.key}_{chan}_scan_spec']
            
        output_dict.update(super().bin_data())

        self._timing_update('binning',time.time()-tic)

        return output_dict

    @property
    def cnfg(self):
        cnfg = super().cnfg.copy()
        cnfg.update({'analyzer': 'HSD_scan_Analyzer'})
        return cnfg


class HSD_xgmd_Analyzer(HSD_Analyzer, GMD_Mixin):
    '''
    Extends HSD_Analyzer with xGMD-binned accumulation of hits per shot.

    Additional keys in accumulation_cnfg:
        xgmd_edges (list): edges for xGMD binning [start, stop, step]
        gmd_method_info (tuple): psana path to xGMD detector
            e.g. ('xgmd', 'raw', 'energy')
    '''
    def __init__(self,
                 run, key, method_info,
                 invert_waveform, padding=None,
                 break_bool=True, channels=None, roi=(0, 59400),
                 return_waveform=False, hf_cnfg=None, integrate=None,
                 accumulation_cnfg=None):

        self.init_gmd(run)

        self.xgmd_edges = np.arange(*accumulation_cnfg['xgmd_edges'])
        self.xgmd_bins  = 0.5*(self.xgmd_edges[:-1] + self.xgmd_edges[1:])

        super().__init__(run, key, method_info,
                         invert_waveform=invert_waveform,
                         padding=padding,
                         break_bool=break_bool,
                         channels=channels,
                         roi=roi,
                         return_waveform=return_waveform,
                         hf_cnfg=hf_cnfg,
                         integrate=integrate,
                         accumulation_cnfg=accumulation_cnfg)

    def init_buffer(self):
        super().init_buffer()

        for chan in self.channels:
            self.accum_dict[f'{self.key}_hits_xgmd_{chan}_sum']  = np.zeros_like(self.xgmd_bins)
            self.accum_dict[f'{self.key}_hits_xgmd_{chan}_nevt'] = np.zeros_like(self.xgmd_bins)

    def _build_output(self, evt):
        # extend the base output with the per-shot xgmd value
        output_dict = super()._build_output(evt)

        if output_dict is not None:
            output_dict[f'{self.key}_xgmd'] = self.read_gmd(evt)

        return output_dict

    def accumulate(self, data):

        tic = time.time()

        super().accumulate(data)

        xgmd_val = data.get(f'{self.key}_xgmd', -1)
        xgmd_idx = np.searchsorted(self.xgmd_edges, xgmd_val) - 1

        if 0 <= xgmd_idx < len(self.xgmd_bins):
            for chan in self.channels:
                n_hits = len(data.get(f'var_{self.key}_times_{chan}', []))
                self.accum_dict[f'{self.key}_hits_xgmd_{chan}_sum'][xgmd_idx]  += n_hits
                self.accum_dict[f'{self.key}_hits_xgmd_{chan}_nevt'][xgmd_idx] += 1

        self._timing_update('accumulate',time.time()-tic)

    def bin_data(self):

        tic = time.time()

        output_dict = {}

        for chan in self.channels:
            output_dict[f'{self.key}_hits_xgmd_{chan}_sum']  = self.accum_dict[f'{self.key}_hits_xgmd_{chan}_sum']
            output_dict[f'{self.key}_hits_xgmd_{chan}_nevt'] = self.accum_dict[f'{self.key}_hits_xgmd_{chan}_nevt']

        output_dict.update(super().bin_data())

        self._timing_update('binning',time.time()-tic)

        return output_dict

    @property
    def cnfg(self):
        cnfg = super().cnfg.copy()
        cnfg.update({'analyzer': 'HSD_xgmd_Analyzer'})
        return cnfg

class HSD_DuckGoose_Analyzer(HSD_xgmd_Analyzer,TimingMixin):
    '''
    Class for HSD processing with duck/goose event sequencing

    Inherits all HSD_Analyzer functionality and adds duck/goose ToF histogram and optional
    waveform accumulation based 'duck' + 'goose' sequencing.

    Additional Inits
        duck_goose_seq (list[list[tuple]]): list of two lists of tuples where each 
            sublist defines the event code conditions for duck and goose respectively
            e.g. [[('evr', 136), ('evr', 280)], [('evr', 136), ('evr', 281)]]
    '''
    def __init__(self,
                #necessary arguments for instantiation: psana run object and the dets key name and whether to break + DUCK-GOOSE SEQUENC
                 run, key, method_info,
                 invert_waveform, padding=None,
                 break_bool=True, channels=None, roi=(0, 59400),
                 return_waveform=False, hf_cnfg=None, integrate=None,
                #accumulation configuration
                 accumulation_cnfg=None):

        # timing detector readouts
        self.init_timing(run)

        self.duck_goose_seq = accumulation_cnfg['duck_goose_seq']
        self.birds = ['duck', 'goose']


        #initialize the HSD_Analyzer parent class
        super().__init__(
            #necessary arguments for instantiation: psana run object and the dets key name and whether to break
            run, key, method_info,
            invert_waveform=invert_waveform,
            padding=padding,
            break_bool=break_bool,
            #below this are the optional arguments unpacked from the values in dets
            channels=channels,
            roi=roi,
            return_waveform=return_waveform,
            hf_cnfg=hf_cnfg,
            integrate=integrate,
            accumulation_cnfg=accumulation_cnfg)


    def _build_output(self, evt):

        # extend the parent output with duck/goose event-code classification
        output_dict = super()._build_output(evt)

        if output_dict is None:
            return None

        tic = time.time()

        # event code query
        evrs, destination = self.read_timing(evt)

        for bird, seq in zip(self.birds, self.duck_goose_seq):
            output_dict[f'{self.key}_{bird}_q'] = int(check_sequence(evrs, destination, seq))  # bool is not h5-joinable

        self._timing_update('analyze',time.time()-tic)

        return output_dict

    def init_buffer(self):
        super().init_buffer()

        for bird in self.birds:
            self.accum_dict[f'{self.key}_{bird}_xgmd_sum'] = 0
            for chan in self.channels:
                self.accum_dict[f'{self.key}_times_{chan}_{bird}_accum'] = []
                if self.return_waveform:
                    self.accum_dict[f'{self.key}_{chan}_{bird}_accum'] = np.zeros(len(self.roi_inds))

    def accumulate(self, data):

        tic = time.time()
        super().accumulate(data)

        for bird in self.birds:
            if data.get(f'{self.key}_{bird}_q'):
                self.accum_dict[f'{self.key}_{bird}_xgmd_sum'] += data[f'{self.key}_xgmd']
                for chan in self.channels:
                    self.accum_dict[f'{self.key}_times_{chan}_{bird}_accum'].extend(
                        data.get(f'var_{self.key}_times_{chan}', [])
                    )
                    if self.return_waveform:
                        self.accum_dict[f'{self.key}_{chan}_{bird}_accum'] += data[f'{self.key}_{chan}']
        self._timing_update('accumulate',time.time()-tic)

    def bin_data(self):
    
        tic = time.time()

        output_dict = {}

        for bird in self.birds:
            output_dict[f'{self.key}_{bird}_xgmd_sum'] = self.accum_dict[f'{self.key}_{bird}_xgmd_sum']
            for chan in self.channels:
                output_dict[f'{self.key}_times_{chan}_{bird}_accum'] = np.histogram(
                    self.accum_dict[f'{self.key}_times_{chan}_{bird}_accum'],
                    bins=self.edges['times']
                )[0]
                if self.return_waveform:
                    output_dict[f'{self.key}_{chan}_{bird}_accum'] = self.accum_dict[f'{self.key}_{chan}_{bird}_accum'].copy()
                    self.accum_dict[f'{self.key}_{chan}_{bird}_accum'] = np.zeros(len(self.roi_inds))
                self.accum_dict[f'{self.key}_times_{chan}_{bird}_accum'] = []

        self._timing_update('binning',time.time()-tic)

        output_dict.update(super().bin_data())

        return output_dict

    @property
    def cnfg(self):
        cnfg = super().cnfg.copy()
        cnfg.update({'duck_goose_seq': self.duck_goose_seq, 'analyzer': 'HSD_DuckGoose_Analyzer'})
        return cnfg

class HSD_scan_DuckGoose_Analyzer(HSD_DuckGoose_Analyzer, ScanMixin):
    '''
    Scan-position-resolved ToF spectra, split into duck and goose.
    No combined (total) scan spectrum is accumulated.
    '''
    def __init__(self,
                 run, key, method_info,
                 invert_waveform, padding=None,
                 break_bool=True, channels=None, roi=(0, 59400),
                 return_waveform=False, hf_cnfg=None, integrate=None,
                 accumulation_cnfg=None):

        self.init_scantab(run)
        self.init_timing(run)
        self.init_gmd(run)
        self.duck_goose_seq = accumulation_cnfg['duck_goose_seq']
        self.birds = ['duck', 'goose']   # must exist before super().__init__ calls init_buffer

        super().__init__(run, key, method_info,
                         invert_waveform=invert_waveform, padding=padding,
                         break_bool=break_bool, channels=channels, roi=roi,
                         return_waveform=return_waveform, hf_cnfg=hf_cnfg,
                         integrate=integrate, accumulation_cnfg=accumulation_cnfg)

    def init_buffer(self):
        super().init_buffer()
        self.scan_buffer = self.accumulation_cnfg.get('scan_buffer', 100)
        nbins = len(self.edges['times']) - 1
        for bird in self.birds:
            self.accum_dict[f'{self.key}_scan_spec_nevt_{bird}'] = np.zeros(self.scan_buffer)
            self.accum_dict[f'{self.key}_scan_spec_xgmd_{bird}'] = np.zeros(self.scan_buffer)
            for chan in self.channels:
                self.accum_dict[f'{self.key}_{chan}_scan_spec_{bird}'] = np.zeros((self.scan_buffer, nbins))

    def _build_output(self, evt):
        output_dict = super()._build_output(evt)
        if output_dict is None:
            return None

        output_dict[f'{self.key}_row'] = self.read_scan_row(evt)
        output_dict[f'{self.key}_xgmd'] = self.read_gmd(evt)

        evrs, destination = self.read_timing(evt)
        for bird, seq in zip(self.birds, self.duck_goose_seq):
            output_dict[f'{self.key}_{bird}_q'] = int(check_sequence(evrs, destination, seq))
        return output_dict

    def accumulate(self, data):
        tic = time.time()
        super().accumulate(data)

        row = data.get(f'{self.key}_row', -1)
        if 0 <= row < self.scan_buffer:
            for bird in self.birds:
                if not data.get(f'{self.key}_{bird}_q'):
                    continue
                self.accum_dict[f'{self.key}_scan_spec_nevt_{bird}'][row] += 1
                self.accum_dict[f'{self.key}_scan_spec_xgmd_{bird}'][row] += data.get(f'{self.key}_xgmd')
                for chan in self.channels:
                    hist, _ = np.histogram(data[f'var_{self.key}_times_{chan}'], self.edges['times'])
                    self.accum_dict[f'{self.key}_{chan}_scan_spec_{bird}'][row] += hist
        self._timing_update('accumulate', time.time() - tic)

    def bin_data(self):
        tic = time.time()
        output_dict = {}
        for bird in self.birds:
            output_dict[f'{self.key}_scan_spec_nevt_{bird}'] = self.accum_dict[f'{self.key}_scan_spec_nevt_{bird}']
            output_dict[f'{self.key}_scan_spec_xgmd_{bird}'] = self.accum_dict[f'{self.key}_scan_spec_xgmd_{bird}']

            for chan in self.channels:
                output_dict[f'{self.key}_{chan}_scan_spec_{bird}'] = self.accum_dict[f'{self.key}_{chan}_scan_spec_{bird}']
        output_dict.update(super().bin_data())   # grabs references first; its init_buffer then swaps in fresh arrays
        self._timing_update('binning', time.time() - tic)
        return output_dict

    @property
    def cnfg(self):
        cnfg = super().cnfg.copy()
        cnfg.update({'duck_goose_seq': self.duck_goose_seq,
                     'analyzer': 'HSD_scan_DuckGoose_Analyzer'})
        return cnfg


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
                run, key, method_info,
                #optional arguments
                channels, padding=None, ptp=True, cfd_cnfg={'delay':5, 'att':0.3}, return_waveform=False, break_bool=False
                ):

        #Define config to possibly be called later
        self.__cnfg = {'key':key, 'channels':channels, 'ptp':ptp, 'cfd_cnfg':cfd_cnfg, 'return_waveform':return_waveform, 'break_bool':break_bool, 'analyzer': type(self).__name__, 'method_info':method_info, 'padding':padding}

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
        self.preal = self._resolve_padding(padding, run, np.ones((8, 256))*-1)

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

    def _build_output(self, evt):
        '''
        Build the per-shot output dictionary (no accumulation).
        Subclasses override this to add detector-specific outputs; accumulation
        happens once in process() after the full dict is built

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
        pad = False

        if isinstance(wf, type(None)):
            return None
        elif (evt == 'pad') or (np.all(wf == self.preal)):
            pad = True

        tic = time.time()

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
                if pad:
                    output_dict.update({self.key+'_cfd_'+str(chan): -1})
                else:
                    output_dict.update({self.key+'_cfd_'+str(chan): self.cfd_calc(channel_op)})

        self._timing_update('analyze',time.time()-tic)

        return output_dict

    def process(self, evt):
        #build the full output
        output_dict = self._build_output(evt)

        if output_dict is None:
            return None

        return output_dict

    def get_axes(self):
        axes_dict = {}

        for chan in self.channels:

            #if we are returning waveform, add that to the output dictionary
            if self.return_waveform:
                axes_dict.update({self.key+'_'+str(chan): np.arange(256)})

            #add wf ptp
            if self.ptp:
                axes_dict.update({self.key+'_ptp_'+str(chan): None})

            if isinstance(self.cfd_cnfg, dict):
                axes_dict.update({self.key+'_cfd_'+str(chan): None})

        return axes_dict

    @property
    def cnfg(self):
        return self.__cnfg


class wav8_DuckGoose_Analyzer(wav8_Analyzer, TimingMixin):
    '''
    Class for HSD processing with duck/goose event sequencing

    Inherits all wav8_Analyzer functionality and adds duck/goose cfd binning
    '''

    def __init__(self, 
                 #necessary args
                 run, key, method_info,
                 #additional args
                 channels, padding=None, ptp=True, cfd_cnfg={'delay':5, 'att':0.3}, return_waveform=False, break_bool=False, accumulation_cnfg = {}):

        self.init_timing(run)

        self.cfd_cnfg = cfd_cnfg
        self.channels = channels
        self.key = key
        self.duck_goose_seq = accumulation_cnfg['duck_goose_seq']
        self.birds = ['duck', 'goose']

        if accumulation_cnfg:
            self.accumulation_cnfg = accumulation_cnfg
            self.cfd_bins = self.accumulation_cnfg.get('cfd_bins', np.arange(0, 255.5, 0.25) - 0.125)
            self.init_buffer()

        super().__init__(
            run, key, method_info,
            channels, padding=padding, ptp=ptp, cfd_cnfg=cfd_cnfg, return_waveform=return_waveform, break_bool=break_bool,
        )

    def _build_output(self, evt):

        #extend the parent output with duck/goose event-code classification

        output_dict = super()._build_output(evt)

        if output_dict is None:
            return None

        tic = time.time()

        evrs, destination = self.read_timing(evt)

        for bird, seq in zip(self.birds, self.duck_goose_seq):
            output_dict[f'{self.key}_{bird}_q'] = int(check_sequence(evrs, destination, seq))

        if self.accumulation_cnfg is not None:
            self.accumulate(output_dict)

        self._timing_update('analyze', time.time()-tic)

        return output_dict

    def init_buffer(self):
        self.accum_dict = {}
        
        if self.cfd_cnfg is not None:
            self.accum_dict.update({f'{self.key}_cfd_accum_{chan}_duck': [] for chan in self.channels})
            self.accum_dict.update({f'{self.key}_cfd_accum_{chan}_goose': [] for chan in self.channels})

    def accumulate(self, data):
        tic = time.time()

        if self.cfd_cnfg is not None:
            for bird in self.birds:
                if data.get(f'{self.key}_{bird}_q'):
                    for chan in self.channels:
                        self.accum_dict[f'{self.key}_cfd_accum_{chan}_{bird}'].append(data.get(f'{self.key}_cfd_{chan}'))

        self._timing_update('accumulate', time.time()-tic)

    def bin_data(self):
        tic = time.time()
        output_dict = {}

        if self.cfd_cnfg is not None:
            for bird in self.birds:
                for chan in self.channels:
                    output_dict[f'{self.key}_cfd_accum_{chan}_{bird}'] = np.histogram(self.accum_dict[f'{self.key}_cfd_accum_{chan}_{bird}'], bins=self.cfd_bins)[0]

        self.init_buffer()

        self._timing_update('binning', time.time()-tic)

        return output_dict

    @property
    def cnfg(self):
        cnfg = super().cnfg.copy()
        cnfg.update({'duck_goose_seq': self.duck_goose_seq, 'accumulation_cnfg': self.accumulation_cnfg, 'analyzer': 'HSD_DuckGoose_Analyzer'})
        return cnfg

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
        gauss_fit (dict | None, optional): fit a gaussian to every shot if not None (default is None)
            gauss_fit['return_spec'] (bool): if True returns the gaussian fit
            gauss_fit['num'] (1 | 2, optional): number of gaussians to fit (default is 1)
            gauss_fit['pf_spec'] (dict, optional): if you are fitting multiple gaussians, parameters to pass to scipy find peaks to identify the two peaks (default is {'height':10, 'width':5}) 
        accumulation_cnfg (None | dict, optional): if None, does not accumulate, if dict, accumulates the waveform sum per callback
    '''
    def __init__(self, 
                 run, key, method_info, padding=None,
                 break_bool=True, return_waveform=False, roi=(500, 1600),
                 cc_cnfg={'margin':200, 'pattern_period':8, 'midpoint':1024},
                 com=False, gauss_fit = None,
                 accumulation_cnfg=None):

        self.__cnfg = {'key':key, 'break_bool':break_bool, 'return_waveform':return_waveform,
                       'roi': roi, 'cc_cnfg': cc_cnfg, 'com':com, 'gauss_fit': gauss_fit,
                       'analyzer': type(self).__name__, 'method_info':method_info, 'padding':padding}

        self.key = key
        self.roi = np.arange(*roi)
        self.com = com
        self.return_waveform = return_waveform
        self.method_info = method_info
        self.cc_cnfg = cc_cnfg
        self.gauss_fit = gauss_fit

        if cc_cnfg:
            self._pperiod = cc_cnfg['pattern_period']
            self._margin = (cc_cnfg['margin'] // self._pperiod) * self._pperiod
            self._midpoint = cc_cnfg['midpoint']

        if self.gauss_fit:
            #lambda function that calculates a gaussian for an input array w, mean x, stdev y, and amplitude z
            self.gauss_lamb = lambda w, x, y, z: z*np.exp(-(w-x)**2/2/y**2)
            #double gaussian function, second mean a, second std b, and second amplitude c
            self.dg_lamb = lambda w, x, y, z, a, b, c: z*np.exp(-(w-x)**2/2/y**2) + c*np.exp(-(w-a)**2/2/b**2)

        #preallocate
        self.preal = self._resolve_padding(padding, run, np.ones(2048)*-1)

        #check that detector exists in DAQ
        if (run is not None) and (method_info[0] not in [i[0] for i in run.detinfo.keys()]):
            raise KeyError(f'{method_info[0]}: detector not found in DAQ')

        if accumulation_cnfg is not None:
            self.accumulation_cnfg = accumulation_cnfg
            self.init_buffer()
        else:
            self.accumulation_cnfg = None

        super().__init__(run, method_info, self.preal, break_bool)

    def init_buffer(self):
        self.accum_dict = {
            f'{self.key}_accum': np.zeros(len(self.roi)),
            f'{self.key}_N_accum': 0
        }

    def accumulate(self, data):

        tic = time.time()

        self.accum_dict[f'{self.key}_accum'] += data[self.key]
        self.accum_dict[f'{self.key}_N_accum'] += 1

        self._timing_update('accumulate',time.time()-tic)

    def bin_data(self):

        tic = time.time()

        output_dict = {
            f'{self.key}_accum': self.accum_dict[f'{self.key}_accum'].copy()
        }
        self.init_buffer()

        self._timing_update('binning',time.time()-tic)

        return output_dict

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
        if np.sum(spec_copy) == 0:
            return np.nan
        return np.average(self.roi, weights=spec_copy)

    def fit_gauss(self, spec):
        '''
        Fits a gaussian within the ROI

        Inputs
            spec (np.array): spectrum

        Returns
            fit_dict (dict): dictionary of fit paramters self.key + '_' + (mean, std, amp) + '_' + gaussian index, + '_r2' and '_fit' if requested
        '''

        #save copy of spectrum and make initial guesses so it actually converges
        spec_copy = spec.copy()[self.roi]

        if self.gauss_fit.get('num', 1) == 1:
            mean = self.calc_com(spec)
            std = np.std(spec_copy)
            amp = np.max(spec_copy)

            #curve fit and make gaussian 
            try:
                mu, sig, A = spo.curve_fit(self.gauss_lamb, self.roi, spec_copy, p0=[mean, std, amp])[0]
                gauss = self.gauss_lamb(self.roi, mu, sig, A)

                #calculate R2
                SSres = np.sum((spec_copy-gauss)**2)
                SStot = np.sum((spec_copy - np.mean(spec_copy))**2)
                r2 = 1 - SSres/SStot

                fit_dict = {
                    self.key+'_mean_1':mu,
                    self.key+'_std_1':sig,
                    self.key+'_amp_1':A,
                    self.key+'_r2_1':r2, 
                }

                if self.gauss_fit.get('return_spec', False):
                    fit_dict.update({self.key+'_fit_1': gauss})
                
                return fit_dict
            except:

                fit_dict = {
                    self.key+'_mean_1': -9999.0,
                    self.key+'_std_1': -9999.0,
                    self.key+'_amp_1': -9999.0,
                    self.key+'_r2': -9999.0, 
                }

                if self.gauss_fit.get('return_spec', False):
                    fit_dict.update({self.key+'_fit': np.ones_like(spec_copy)*-9999.0})

                return fit_dict

        elif self.gauss_fit.get('num', 1) == 2:
            peaks = sps.find_peaks(spec_copy, **self.gauss_fit.get('pf_spec', {'height':10, 'width':5}))

            if len(peaks[0]) < 2:
                mu1_guess = self.roi[np.argmax(spec_copy)+100]
                mu2_guess = self.roi[np.argmax(spec_copy)-100]
                A1_guess = np.max(spec_copy)/2
                A2_guess = np.max(spec_copy)/2
                sigma1_guess = 1
                sigma2_guess = 2
            else:
                max_idx = np.argsort(peaks[1]['peak_heights'])[::-1]
                mu1_guess = self.roi[peaks[0][max_idx[0]]]
                A1_guess = peaks[1]['peak_heights'][max_idx[0]]
                sigma1_guess = np.sqrt(peaks[1]['widths'][max_idx[0]])
                mu2_guess = self.roi[peaks[0][max_idx[1]]]
                A2_guess = peaks[1]['peak_heights'][max_idx[1]]
                sigma2_guess = np.sqrt(peaks[1]['widths'][max_idx[1]])

            p0 = [mu1_guess, sigma1_guess, A1_guess,
                  mu2_guess, sigma2_guess, A2_guess]

            #curve fit and make gaussian 
            try:
                mu1, sig1, A1, mu2, sig2, A2 = spo.curve_fit(self.dg_lamb, self.roi, spec_copy, p0=p0)[0]
                gauss = self.dg_lamb(self.roi, mu1, sig1, A1, mu2, sig2, A2)

                #calculate R2
                SSres = np.sum((spec_copy-gauss)**2)
                SStot = np.sum((spec_copy - np.mean(spec_copy))**2)
                r2 = 1 - SSres/SStot

                fit_dict = {
                    self.key+'_mean_1':mu1,
                    self.key+'_std_1':sig1,
                    self.key+'_amp_1':A1,
                    self.key+'_mean_2':mu2,
                    self.key+'_std_2':sig2,
                    self.key+'_amp_2':A2,
                    self.key+'_r2':r2, 
                }

                if self.gauss_fit.get('return_spec', False):
                    fit_dict.update({self.key+'_fit': gauss})
                
                return fit_dict
            except:

                fit_dict = {
                    self.key+'_mean_1': -9999.0,
                    self.key+'_std_1': -9999.0,
                    self.key+'_amp_1': -9999.0,
                    self.key+'_mean_2': -9999.0,
                    self.key+'_std_2': -9999.0,
                    self.key+'_amp_2': -9999.0,
                    self.key+'_r2': -9999.0, 
                }

                if self.gauss_fit.get('return_spec', False):
                    fit_dict.update({self.key+'_fit': np.ones_like(spec_copy)*-9999.0})

                return fit_dict

        else:
            raise NotImplementedError(f'Gaussian fitting of more than two gaussians not implemented!')


    def _build_output(self, evt):
        '''
        Process the event data

        Inputs
            evt: psana evt object

        Returns
            output_dict (dict): output dictionary that can be passed to the callback
        '''

        output_dict = {}

        #check for damage
        wf = self.check_damage(evt)

        if isinstance(wf, type(None)):
            return None
        else:
            wf = wf.astype(np.float64)

        tic = time.time()

        if self.cc_cnfg:
            wf = self.cc_q(wf)

        wf_roi = wf[self.roi]

        if self.return_waveform:
            if self.cc_cnfg:
                wf = self.cc_q(wf)
                if evt == 'pad':
                    wf -= 1
                output_dict.update({self.key: wf[self.roi]})
            else:
                output_dict.update({self.key: wf[self.roi]})

        if self.com:
            output_dict.update({self.key+'_com': self.calc_com(wf)})

        if self.gauss_fit:
            output_dict.update(self.fit_gauss(wf))

        if self.accumulation_cnfg is not None:
            output_dict.update({self.key: wf_roi})
            self.accumulate(output_dict)

        self._timing_update('analyze',time.time()-tic)

        return output_dict

    def process(self, evt):
        '''
        Output the output from _build_output
        '''

        output_dict = self._build_output(evt)

        if output_dict is None:
            return None

        return output_dict

    def get_axes(self):
        axes_dict = {}

        if self.return_waveform:
            axes_dict.update({self.key: np.arange(2048)[self.roi]})

        if self.com:
            axes_dict.update({self.key: None})

        if self.gauss_fit:
            self.axes_dict.update({self.key+'_mean_1': None, self.key+'_std_1': None, self.key+'_amp_1': None, self.key+'_r2': None})

            if self.gauss_fit.get('num', 1) == 2:
                self.axes_dict.update({self.key+'_mean_2': None, self.key+'_std_2': None, self.key+'_amp_2': None})

            if self.gauss_fit.get('return_spec', False):
                self.axes_dict.update({self.key+'_fit': np.arange(2048)[self.roi]})

        return axes_dict

    @property
    def cnfg(self):
        return self.__cnfg
    

class Imager_Analyzer(AnalyzerBase):
    '''
    Class for TMO Imagers

    Inits
        run: psana run object
        key (str): detector output name
        method_info (tuple | list[tuple]): tuple or list of tuples that give path in xtc file to relevant detector
        return_image (bool, optional): if True, returns the (downbinned) image in the output_dict (default is False)
        break_bool (bool, optional): whether or not to break if there is damage (default is True)
        downbin (int | None, optional): if an integer, downbins the image by that factor before returning image (default is None)
        integrate (list[tuple] | None, optional): 2 element list of 2 element tuples defining integration region, can also pass None instead of a tuple and it will only integrate over one axis (default is None)
        accumulation_cnfg (None | dict, optional): if None, does not accumulate, if dict, accumulates the waveform sum per callback
    '''
    def __init__(self,
                 run, key, method_info, padding=None,
                 break_bool=True, return_image=False, downbin=None, integrate=None,
                 accumulation_cnfg = None):

        self.__cnfg = {'key': key, 'method_info':method_info, 'padding':padding, 'break_bool':break_bool, 'return_image': return_image, 'downbin':downbin, 'integrate':integrate, 'analyzer':'Imager_Analyzer'}

        self.key = key
        self.downbin = downbin
        self.integrate = integrate
        self.return_image = return_image

        if downbin is not None:
            self.downbin_lamb = lambda x: block_reduce(x, int(downbin), np.mean)
            self.downbin = int(downbin)
        else:
            self.downbin_lamb = None
            self.downbin = 1

        #preallocate
        self.preal = self._resolve_padding(padding, run, np.zeros((2048, 2048)))

        if integrate is not None:
            self.rois = []
            for i in range(2):
                if integrate[i] is None:
                    self.rois.append(np.arange(self.preal.shape[0]))
                else:
                    self.rois.append(np.arange(*integrate[i]))
            self.int_ax = tuple(i for i,j in enumerate(integrate) if j is not None)

        #check that detector exists in DAQ
        if (run is not None) and (method_info[0] not in [i[0] for i in run.detinfo.keys()]):
            raise KeyError(f'{method_info[0]}: detector not found in DAQ')

        if accumulation_cnfg is not None:
            self.accumulation_cnfg = accumulation_cnfg
            self.edges = {
                'sum': np.arange(*self.accumulation_cnfg['sum_edges'])
            }
            self.init_buffer()
        else:
            self.accumulation_cnfg = None

        super().__init__(run, method_info, self.preal, break_bool)

    def _build_output(self, evt):
        output_dict = {}

        #check for damage
        img = self.check_damage(evt)

        if isinstance(img, type(None)):
            return None

        #sum over imager
        output_dict.update({f'{self.key}_sum': np.sum(img)})

        #integrate over ROIs
        if self.integrate is not None:
            integral = np.sum(img[self.rois[0]][:, self.rois[1]], axis=self.int_ax)
            output_dict.update({f'{self.key}_integrate': integral})

        #downbin and return image if applicable
        if self.return_image:
            if self.downbin_lamb is not None:
                img = self.downbin_lamb(img)

            output_dict.update({self.key: img})

        return output_dict

    def process(self, evt):
        output_dict = self._build_output(evt)

        if output_dict is None:
            return None

        if self.accumulation_cnfg:
            self.accumulate(output_dict)

        return output_dict

    def get_axes(self):
        axes_dict = {}

        axes_dict.update({f'{self.key}_sum': None})

        #integrate over ROIs
        if self.integrate is not None:
            axes_dict.update({f'{self.key}_integrate': None})

        #downbin and return image if applicable
        if self.return_image:
            axes_dict.update({self.key: None})

        return axes_dict

    def accumulate(self, data):
        tic = time.time()

        self.accum_dict[f'{self.key}_sum_accum'].append(data[f'{self.key}_sum'])

        if self.return_image:
            self.accum_dict[f'{self.key}_accum'] += data[self.key]

        self._timing_update('accumulate', time.time()-tic)

    def init_buffer(self):
        self.accum_dict = {}

        self.accum_dict[f'{self.key}_sum_accum'] = []

        if self.return_image:
            if self.downbin > 1:
                img_size = self.downbin_lamb(self.preal).shape[0]
            else:
                img_size = self.preal.shape[0]

            self.accum_dict[f'{self.key}_accum'] = np.zeros((img_size, img_size))

    def bin_data(self):
        tic = time.time()

        output_dict = {f'{self.key}_sum_accum': np.histogram(
            self.accum_dict[f'{self.key}_sum_accum'],
            bins=self.edges['sum']
        )[0]}

        # if self.return_image:
        #     output_dict.update({f'{self.key}_accum': self.accum_dict[f'{self.key}_accum']})

        self.init_buffer()

        self._timing_update('binning', time.time()-tic)

        return output_dict

    @property
    def cnfg(self):
        return self.__cnfg


class EventProcessor():
    '''
    Event processor that keeps track of all the analyzer classes and builds your evt_data dictionary for each shot

    Inits
        run: psana run object
        dets: ordered dictionary of dictionaries where the key is the relevant key for the analyzer class, all of the parameters for the class are in the nested dictionary, and the analyzer that this should be fed to is included as a value in the nested dict
    '''
    def __init__(self, run, dets):
        import copy
        dets = copy.deepcopy(dets)

        self.analyzers = []
        vprint(1, f'EventProcessor: initializing {len(dets)} detectors')
        
        for key, value in dets.items():
            # shallow-copy so we don't mutate the caller's dets config (op.py reads it later)
            value = dict(value)
            analyzer_name = value.pop('analyzer')
            value.pop('plotting_cnfg', None)

            vprint(2, f'  instantiating {analyzer_name} for key={key}')
            exec(f'self.analyzers.append({analyzer_name}(run, key, **value))')
        
        vprint(1, f'EventProcessor: {len(self.analyzers)} analyzers ready')
        
        # timing instrumentation
        self.timing = {}
        for key in ['evt_wait', 'accumulate_data'] + [ana.cnfg['key'] for ana in self.analyzers]:
            self.timing[key] = {'sum': 0.0, 'sum_sq': 0.0, 'n': 0}

    def evt_loop(self, evt):
        '''
        Single shot event loop that runs through all the analyzers for a given event

        Inputs
            evt: psana evt object

        Returns 
            data (dict): data dictionary compiled from all of the analyzer classes
        '''

        data = {'runnum': 0 if evt == 'pad' else evt.run().runnum}

        for ana in self.analyzers:

            ana_tic = time.time()
            output = ana.process(evt)
            ana_time = (time.time() - ana_tic) * 1_000

            #handle detector damage: None means damaged + break_bool -> drop the whole shot.
            #an empty dict is valid (e.g. scan_Analyzer on a non-scan run) and must be kept.
            if output is not None:
                data.update(output)
                vprint(3, f'  analyzer {ana.cnfg["analyzer"]} returned {len(output)} keys in {ana_time:.3f} ms')
            else:
                vprint(2, f'  analyzer {ana.cnfg["analyzer"]} returned None (damage detected)')
                return None
        
        vprint(3, f'  evt_loop completed with {len(data)} total keys')
        return data

    def bin_data(self):

        vprint(2, 'EventProcessor.bin_data: accumulating analyzer outputs')
        data = {}
        
        #return accumulated data
        for ana in self.analyzers:
            if hasattr(ana, 'bin_data') and (ana.accumulation_cnfg is not None):
                ana_tic = time.time()
                ana_output = ana.bin_data()
                ana_time = (time.time() - ana_tic) * 1_000
                
                vprint(3, f'  {ana.cnfg["analyzer"]} binned {len(ana_output)} keys in {ana_time:.3f} ms')
                data.update(ana_output)

        vprint(2, f'EventProcessor.bin_data: total {len(data)} binned keys')
        return data

    def cnfg_rollcall(self):
        '''
        Retrieves all of the analyzer configurations and creates a dictionary of them

        Returns
            dictionary of configs
        '''
        vprint(2, f'EventProcessor.cnfg_rollcall: {len(self.analyzers)} analyzers')
        return {ana.cnfg['key']: {key: value for key, value in ana.cnfg.items() if key != 'key'} for ana in self.analyzers}
    
    def axes_rollcall(self):
        '''
        Retrieves all of the axes from the analyzers and creates a dictionary of them

        Returns
            dictionary of axes

        '''

        vprint(2, f'EventProcessor.axes_rollcall: collecting axes from {len(self.analyzers)} analyzers')
        axes = {}

        for ana in self.analyzers:
            axes.update(ana.get_axes())

        vprint(3, f'  total axes collected: {len(axes)}')
        return axes
