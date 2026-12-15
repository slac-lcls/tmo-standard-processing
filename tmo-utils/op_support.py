import numpy as np
import os
import h5py
from mpi4py import MPI
import torch as tch
import ast
import itertools as it

from tmo_utils.utils import val2s, val2hsd, downbin_full
from tmo_preproc.configs.config_utils import gen_fname, scantab_path_generator

def keymap_parser(opconfig):
    '''
    This script processes the 'keymap' key to generate two dicts: s2dmap and v2pmap that the op streamer uses to process data

    Right now there are a few different ways of processing:
    * None -> does nothing to the evt_data key
    * slice -> applies the passed slice object to the evt_data key
    * tuple -> applies linear binning (bin edge min, bin edge max, number of bins)
        - If 'hsd' is included in the tuple, it will convert to hsd index to make sure binning is done properly as an hsd
        - You can pass tof in s or us or pass in hsd index, it will parse it
    * np.ndarray -> will treat this array as binedges directly
    * lambda function -> will do this operation to the evt_data key every shot

    Inputs
        opconfig (dict): contains keymap dictionary e.g., 'A': ('fzp', None) that tells you the output name, evt_data key, and processing info

    Returns
        s2dmap (dict): dictionary that converts a keymap (key) to an evt_data key
        v2pmap (dict): dictionary that converts a keymap (key) to a lambda function for processing
    '''
    s2dmap = {}
    v2pmap = {}
    axes = {}

    for key, val in opconfig['keymap'].items():
        if not('key' in val):
            raise KeyError(f'keymap definiton needs a "key" argument, key: {key}')

        s2dmap.update({key: val['key']}) 

        #Parse the method that you want to use, default is None
        method = val.get('method', None)

        #Don't do anything
        if method == None:
            v2pmap.update({key: lambda x: x})
            axes.update({key: None})

        #Slice into the data
        elif method == 'slice':
            if not('args' in val):
                raise KeyError(f'args required for slice method, key: {key}')
            elif not(isinstance(val['args'], type(slice(None)))):
                raise TypeError(f'args should be a slice object if method is slice: {key}')
            
            v2pmap.update({key: lambda x, p=val['args']: x[p]})
            axes.update({key: val['args']})

        #normal binning
        elif method == 'bin':
            if not('args' in val):
                raise KeyError(f'args required for binning method, key: {key}')
            
            if isinstance(val['args'], type(tuple())):
                dx = (val['args'][1] - val['args'][0])/val['args'][2]
                bins_proc = np.linspace(val['args'][0], val['args'][1], val['args'][2]+1) - 0.5*dx
            elif isinstance(val['args'], type(np.array([]))):
                bins_proc = val['args']
            else:
                raise TypeError(f'unrecognized args type, must be tuple or np.ndarray, type: {type(val["args"])}, key: {key}')
            
            v2pmap.update({key: lambda x, b=bins_proc: np.histogram(x, b)[0]})
            axes.update({key: (bins_proc[1:] + bins_proc[:-1])/2})

        #hsd binning
        elif method == 'hsd_bin':
            if not('args' in val):
                raise KeyError(f'args required for hsd binning method, key: {key}')
            elif not(isinstance(val['args'], type(tuple()))):
                raise TypeError(f'args for hsd binning method should be of type tuple, currently {type(val["args"])}, key: {key}')
            
            process_param = [val2hsd(val['args'][0], 'floor', dt=opconfig['hsd_dt']), val2hsd(val['args'][1], 'ceil', dt=opconfig['hsd_dt']), val['args'][2]]
            if (process_param[1]-process_param[0]) % process_param[2] != 0:
                process_param[1] += process_param[2] - (process_param[1]-process_param[0]) % process_param[2]
                print(f'WARNING: Adjusting bins to give an even downbinning: {process_param}')
            bins_proc = np.arange(process_param[0], process_param[1]+1,process_param[2]) - 0.5*process_param[2]
            conv = lambda x,d=opconfig['hsd_dt']: val2s(x, dt=d)
            bins_proc = np.apply_along_axis(conv, 0, bins_proc)

            v2pmap.update({key: lambda x, b=bins_proc: np.histogram(x, b)[0]})
            axes.update({key: (bins_proc[1:] + bins_proc[:-1])/2*1e6})

        #pass lambda function directly

        elif method == 'lambda':
            if not('args' in val):
                raise KeyError(f'args required for lambda method, key: {key}')
            elif not(isinstance(val['args'], type(lambda x: x))):
                raise TypeError(f'args for lambda method should be a lambda function, currently {type(val["args"])}, key: {key}')
            
            v2pmap.update({key: val['args']})
            axes.update({key: None})

    return s2dmap, v2pmap, axes

def dim_evaluator(evt_data, s2dmap, v2pmap):
    '''
    Uses the event data, s2dmap, and v2pmap to calculate what the dimensions of each key will be

    Inputs
        evt_data (dict): dictionary of values coming out of the event processor
        s2dmap (dict): dictionary that converts a keymap (key) to an evt_data key
        v2pmap (dict): dictionary that converts a keymap (key) to a lambda function for processing

    Returns
        dims (dict): dimensions of each key

    '''
    dims = {}
    for keymap, key in s2dmap.items():
        proc = v2pmap[keymap](evt_data[key])
        if hasattr(proc, 'ndim'):
            if proc.ndim > 1:
                raise ValueError(f'{keymap} processing returns a dimensionality of {proc.ndim}, which needs to be 0 or 1')
            elif proc.ndim == 0:
                dims.update({keymap: 1})
            else:
                dims.update({keymap: proc.shape[0]})
        else:
            dims.update({keymap: 1})
    return dims

def method_processing(val):
    '''
    Processes the second index (1) in the tuples for filters and bins

    There are a couple options for type processing:
    * value -> returns evt_data directly
    * mean -> returns the mean of evt_data (can pass in an additional slice argument e.g., (key, mean, slice(None)) to do a restricted mean, default is slice(None))
    * com -> computes the center of mass of evt_data (can pass in an additional slice argument e.g., (key, com, slice(None)) to do a restricted com, default is slice(None))
    * sum -> computes the sum of evt_data (key, sum, slice(None)) to do a restricted sum, default is slice(None))
    * max -> computes the max of evt_data (key, max, slice(None)) to do a restricted max, default is slice(None))
    * argmax -> computes the argmax of evt_data (key, argmax, slice(None)) to do a restricted argmax, default is slice(None))
    * lambda function -> computes this lambda function for evt data

    Inputs
        val (Any): parameter to parse

    Returns
        typ (lambda): lambda function for operation
        ind (int): index to look for the next step in the procedure
    '''
    if not('key' in val):
        raise KeyError(f'filter/binning needs to have a key: {val}')
    
    method = val.get('method', 'value')

    if method == 'value':
        met = lambda x: x

    elif method == 'mean':
        method_args = val.get('method_args', slice(None))

        if not(isinstance(method_args, type(slice(None)))):
            raise TypeError(f'method_args should be a slice if you are doing the mean method, type: {type(method_args)}') 

        met = lambda x, s=method_args: np.mean(x[s])

    elif method == 'com':
        method_args = val.get('method_args', slice(None))

        if not(isinstance(method_args, type(slice(None)))):
            raise TypeError(f'method_args should be a slice if you are doing the com method, type: {type(method_args)}') 

        if method_args == slice(None):
            met = lambda x, s=method_args: np.average(np.arange(len(x)), weights=x[s])
        else:
            met = lambda x, s=method_args: np.average(np.arange(s.start, s.stop, s.step), weights=x[s])+s.start

    elif method == 'sum':
        method_args = val.get('method_args', slice(None))

        if not(isinstance(method_args, type(slice(None)))):
            raise TypeError(f'method_args should be a slice if you are doing the sum method, type: {type(method_args)}') 

        met = lambda x, s=method_args: np.sum(x[s])

    elif method == 'max':
        method_args = val.get('method_args', slice(None))

        if not(isinstance(method_args, type(slice(None)))):
            raise TypeError(f'method_args should be a slice if you are doing the max method, type: {type(method_args)}') 

        met = lambda x, s=method_args: np.max(x[s])

    elif method == 'argmax':
        method_args = val.get('method_args', slice(None))

        if not(isinstance(method_args, type(slice(None)))):
            raise TypeError(f'method_args should be a slice if you are doing the max method, type: {type(method_args)}') 

        if method_args == slice(None):
            met = lambda x, s=method_args: np.argmax(x[s])
        else:
            met = lambda x, s=method_args: np.argmax(x[s])+s.start

    #FZP rejection criteria
    elif method == 'fzp_reject_roi':
        if not('method_args' in val):
            raise AssertionError(f'fzp_reject_roi requires method_args to define roi')
        
        method_args = val['method_args']

        if not(isinstance(method_args, type(tuple()))):
            raise TypeError(f'method_args for fzp_reject_roi should be a tuple, currently: {type(method_args)}')
        
        reject_roi = slice(*method_args)
        met = lambda x, s=reject_roi: [np.sum(x[s.stop-20:])/np.sum(x[s]), np.sum(x[:s.start+21])/np.sum(x[s])]

    #Add new type processing here
    
    elif method == 'lambda':
        if not('method_args' in val):
            raise KeyError('You need to specify method_args if you are using the lambda method')
        elif not(isinstance(val['method_args'], type(lambda x: x))):
            raise TypeError(f'method_args must be a lambda function... {val}')
        met = val['method_args']

    else:
        raise KeyError(f'{val[ind]} at index {ind} is not a recognized term')
    
    return met


def filter_parser(filters):
    '''
    Processes the filtering tuple to return a lambda function that will filter. See type_processing docstring for first part of filtering tuple

    Second half of filters can be one of the following: =, >, <, >=, <=, in_range, in_list

    Inputs
        filters (list): list of tuples encoding shots to be filtered for
    
    Results 
        filtmap (dict): evt_data key to lambda function that if False you skip that shot
    
    '''
    filtmap = {}

    for filt in filters:
        if not('key' in filt):
            raise KeyError(f'You need to specify a key in every filter: {filt}')
        
        key = filt['key']

        #Type Procesing
        met = method_processing(filt)

        #Comparison processing
        comparison = filt.get('comp', '==')
        
        if not('comp_to' in filt):
            raise KeyError(f'You need to specify what you are comparing to with the comp_to key in filters: {filt}')
        
        comp_to = filt['comp_to']

        #I had to write some really stupid code here to make this exec function work, but I think this is cleaner than 800 if else statements. exec can't write to local variables in a function
        if comparison in ['==', '>', '<', '>=', '<=']:
            tmp = locals()
            exec(f'tmp_lambda = lambda x,y: x {comparison} y', globals(), tmp)
            tmp_lambda = tmp['tmp_lambda']
            comp = lambda x, l=tmp_lambda, m=met, f=comp_to: l(m(x), f)
        elif comparison == 'in_range':
            comp = lambda x, f=comp_to, m=met: (m(x) >= f[0]) and (m(x) <= f[1])
        elif comparison == 'in_list':
            comp = lambda x, f=comp_to, m=met: m(x) in f
        elif comparison == 'fzp_reject':
            comp = lambda x, f=comp_to, m=met: (m(x)[0] < f) and (m(x)[1] < f)

        #Add new comparisons here
        
        elif isinstance(comparison, type(lambda x: x)):
            comp = lambda x, m=met: comparison(m(x))
        else:
            raise KeyError(f'{comparison} is not a recognized comparison')
                
        filtmap.update({key: comp})

    return filtmap

def bin_parser(bins, ARGS):
    '''
    Processes the binning tuple to return a lambda function that will filter. See type_processing docstring for first part of binning tuple

    Second half of bins can be
    * tuple -> applies linear binning (bin edge min, bin edge max, number of bins)
    * np.ndarray -> will treat this array as binedges directly
    * 'quantile' not implemented yet

    Inputs
        bins (list): list of tuples encoding binning information
    
    Results 
        binmap (dict): evt_data key to lambda function that returns a binidx
        bin_values (list): list of binedges
        bin_lens (list): list of number of bins
    
    '''
    binmap = {}
    bin_values = []
    bin_lens = []

    for bin in bins:
        if not('key' in bin):
            raise KeyError(f'You need to specify a key in every bin: {bin}')
        
        key = bin['key']

        #Type Processing
        met = method_processing(bin)


        if not('spec' in bin):
            raise KeyError(f'You need to specify the bin specification as "spec" for each bin: {bin}')
        
        #Bin Processing

        if isinstance(bin['spec'], type(tuple())):
            #check for the hsd flag to automatically parse and convert to time of flight in s
            bin_parm = bin['spec']

            bins = np.linspace(bin_parm[0], bin_parm[1],bin_parm[2]+1)

        #Bin the data using hand selected bins
        if isinstance(bin['spec'], type(np.array([]))):
            bins = bin['spec']

        #Quantile it
        elif (isinstance(bin['spec'], type(''))) and (bin['spec'] == 'quantile'):
            if key not in ['gmd', 'xgmd']:
                raise KeyError(f'{key} is not avaliable for quantile binning')

            var_concat = np.array([])
            for run in ARGS.RUN_NUM:
                
                with h5py.File(scantab_path_generator(ARGS.EXPERIMENT, run)) as hf:
                    var_temp = hf[f'{key}_mj'][...]
                    var_concat = np.concatenate([var_concat, var_temp])
            
            qparms = bin.get('args', (0, 1, 10))

            if not(isinstance(qparms, type(tuple()))):
                qparms = (0, 1, qparms)

            bins = list(np.quantile(var_concat, np.linspace(*qparms)))

        #scan var from scantab
        elif (isinstance(bin['spec'], type(''))) and (bin['spec'] == 'scantab'):
            
            var_concat = np.array([])
            for run in ARGS.RUN_NUM:
                
                with h5py.File(scantab_path_generator(ARGS.EXPERIMENT, run)) as hf:
                    scan_tab = hf['tab'][...]
                    det_names = hf['names'][...]
                
                det_names = [dname.decode('utf-8') for dname in det_names]

                col = int(key.split('_')[-1]) + 1
                
                values = scan_tab[:,col]
                var_concat = np.concatenate([var_concat, values])
            var_concat = np.sort(np.unique(var_concat))

            if len(var_concat) == 2:
                half_diff = (var_concat[1] - var_concat[0])/2
                bins = np.array([var_concat[0] - half_diff, var_concat[0]+half_diff, var_concat[1]+half_diff])
            else:
                bins = (var_concat[1:]+var_concat[:-1])/2
                b0 = bins[0]*2-bins[1]
                be = bins[-1]*2-bins[-2]
                bins = np.concatenate([[b0], bins, [be]])

        binidx_temp = lambda x, b=bins, m=met: np.digitize(m(x), b)-1
        binidx = lambda x, b=bins, t=binidx_temp: t(x) if (t(x) >= 0) and (t(x) < len(b)-1) else None

        binmap.update({key : binidx})
        bin_values.append(bins)
        bin_lens.append(len(bins)-1)

    return binmap, bin_values, bin_lens

class OutProdStreamer():
    """
    This class accumulates single-shot data for calculating the outer product (OP) and/or covariance (Cov)

    Overall workflow when a new single-shot comes (on each node managed by MPI)
    1. tabulate into the local chunk buffer, whose capacity of #shot is specified by config["chunk_size"]
    2. by the time the chunk buffer is full
        a. sum over the local chunk
        b. add the sum of the latest chunk into the local cumulative total
    ONLY when method:output is called, the local cumulative total is summed to the root process
    and then convert to the output by normalization and OP2Cov conversion, without caching as an attribute

    Parameters
    -----------------------------------
    1. config:dict
        keymap:dict provides a mapping from the abstract names ('A','B' and/or 'I') to the keys in single-shot evt_data
        regnames:list specifies the output quantities.
            By default it is ['A', 'AtA', 'B', 'AtB']
        chunk_size:int=1 specifies the #shot in a local chunk buffer
        bin_dims:list specifies dimensions of each binning dimension
        dtype:str='float64' specifies the datatype
    2. comm: [psana SmallData | MPI comm | None]
        case A: a psana SmallData instance, then self.comm is the _client_comm, i.e. the group of processes that sees shots
        case B: MPI comm, then self.comm = comm
        case C: None, then no MPI

    Output
    ----------
    method:output is the method that returns a dictionary containing the up-to-date evaluation of the requested quantities.
    ONLY the root returns the correct values, others return None

    Example usage
    -------------
    config = dict(keymap={'A':'fzp', 'B':'hsd11'},chunk_size=20}
    comm = MPI.COMM_WORLD
    opstream = OutProdStreamer(config, comm)
    for evt_data in some_shot_iterator():
        opstream.run(evt_data)
        # out = opstream.output() # and use `out` to update the plots, but look out for shot misalignment!
    output = opstream.summary()

    """
    USEGPU = True
    def __init__(self, config:dict, pad_data:dict, s2dmap:dict, v2pmap:dict, smd=None, tab=False):

        #Config management
        self.s2dmap = s2dmap
        self.v2pmap = v2pmap
        self.tab = tab
        self.sizes = dim_evaluator(pad_data, self.s2dmap, self.v2pmap)
        self.Qnames = config['regnames']
        self.chunk_size = config.get('chunk_size', 100)
        self.pad_data = pad_data
        dtyp = config.get('dtype', 'float64')
        assert dtyp in ['float64', 'float32']
        exec(f'self.DTYPE = tch.{dtyp}')

        #bin and fold processing
        self.binidxs = np.zeros((int(1e8), len(config['bin_dims'])), dtype=int)

        self.fold_num = config.get('folds', None)
        if 'folds' in config:
            self.bin_dims = config['bin_dims_f']
        else:
            self.bin_dims = config['bin_dims']

        self.bin_len = len(self.bin_dims)

        self.bin_dims = tuple(self.bin_dims)
        
        #Parallelization management
        self.comm = safe_comm(smd)
        self.chunk_pt = np.zeros(self.bin_dims, dtype=int)
        self.set_root()
        self._summary = (not hasattr(smd, 'summary')) or smd.summary
        _device = 'cpu'
        if self.USEGPU and self._summary and tch.cuda.is_available():
            _device = f"cuda:{self.comm.Get_rank()}"
        self._device = tch.device(_device)

        self.allocQ()

    def allocQ(self, evt_data=None):
        """ Allocate reusable memory
        In attr:Q there is the single-cell chunk scratch on each node
        In attr:Q_loctot there is this node's running total, one per (bin, fold) cell
        attr:Q_tot (the cross-rank total) is allocated on the root inside output()
        """
        if evt_data is None:
            evt_data = self.pad_data

        #Initialize arrays
        self.sv_idx = 0
        self.Q, self.Q_loctot, self.Q_tot = [], [], []

        #instantiate tally variables
        self.N_loctot = np.zeros(self.bin_dims)
        self.timestamps = np.zeros(int(1e8), dtype=int)

        #generate sizes and instantiate sbuff dictionary to hold arrays
        sizes = {}
        self.sbuff = {} # buffers for chunk of spectra
        for sname, det in self.s2dmap.items():
            val = self.v2pmap[sname](evt_data[det])
            size = len(val) if hasattr(val, '__len__') else 1
            sizes[sname] = size
            self.sbuff[sname] = tch.zeros((*self.bin_dims, self.chunk_size, size), dtype=self.DTYPE, device=self._device)

        #instantiate Q and Q_loctot
        #Q is the per-chunk scratch: sum_chunk/addin_chunk only ever touch one
        #(bin, fold) cell at a time, so the scratch must NOT carry the bin
        #dimensions -- a full-size copy here doubles the per-rank footprint,
        #which is what OOM'd many-fold jobs inside the default Slurm allocation
        self._Qsizes = [] #interal qsizes
        self.Qsizes = {} #for external use for op shmem
        self.NoneDict = {}
        for qn in self.Qnames:
            self.NoneDict.update({qn: None})
            if len(qn) == 1:
                size = (sizes[qn], )
            elif (len(qn) == 3) and ('t' in qn):
                s0, s1 = qn[0], qn[2]
                size = (sizes[s0], sizes[s1])
            else:
                s0, s1, s2 = qn[0], qn[1], qn[2]
                size = (sizes[s0],sizes[s1], sizes[s2])

            self.Qsizes.update({qn: size})
            self._Qsizes.append(size)
            self.Q.append(tch.zeros(size, dtype=self.DTYPE, device=self._device))
            self.Q_loctot.append(tch.zeros(self.bin_dims + size, dtype=self.DTYPE, device=self._device))
        #Q_tot (the cross-rank reduce target) is materialized on the root only,
        #inside output() -- no rank needs it while the stream is running

    def mem_footprint(self):
        '''Bytes committed to this rank's preallocated streamer tensors.'''
        tensors = list(self.sbuff.values()) + self.Q + self.Q_loctot + self.Q_tot
        return sum(t.numel() * t.element_size() for t in tensors)

    def retrieve_ops(self, idx):
        binidx = tuple(idx.astype(int))
        if self.chunk_pt[binidx] == 0:
            out_dict = {'Ntot': self.N_loctot[binidx]}
            out_dict.update({qname: np.array(Qvalue[binidx]) for qname, Qvalue in zip(self.Qnames, self.Q_loctot)})
            return out_dict
        else:
            return self.NoneDict

    def run(self, evt_data, idx):
        """
        Core function that interfaces with the single-shot data.
        evt_data: a dictionary or structured array that accepts keys
        The streamer will follow the speification in config['keymap']
            to read the corresponding entries in evt_data
        """
        binidx = tuple(idx.astype(int))
        bin_chunk_idx =  binidx + (int(self.chunk_pt[binidx]), )

        #process and add to buffer
        for sname, det in self.s2dmap.items():
            data = self.v2pmap[sname](evt_data[det])
            if hasattr(data, '__len__'):
                data = tch.tensor(data, dtype=self.DTYPE).to(self._device)
            self.sbuff[sname][bin_chunk_idx] = data

        if self.tab:
            tab_dict = {sname: np.array(self.sbuff[sname][bin_chunk_idx]) for sname in self.s2dmap.keys()}

        #iterate and check how full the chunk is
        self.chunk_pt[binidx] += 1
        chunk_full = (self.chunk_size==self.chunk_pt[binidx])

        #if the chunk is full, we need to calculate outer products...
        if chunk_full:
            self.sum_chunk(binidx)
            self.addin_chunk(binidx)

        #save information about the timestamps and the binidxs
        if self.tab:
            return tab_dict

    def update_single_shot(self, binidx, timestamp):
        '''
        updates single shot metrics
        '''
        self.timestamps[self.sv_idx] = timestamp
        self.binidxs[self.sv_idx] = binidx
        self.sv_idx += 1

    def sum_chunk(self, idx):
        '''
        Calculates outer products given the buffer arrays
        '''
        sbuff = self.sbuff
        for q, qname in enumerate(self.Qnames):

            #1D arrays
            if len(qname) == 1:
                tch.sum(sbuff[qname][idx], dim=0, out=self.Q[q])
                continue

            #2D outer products
            elif (len(qname) == 3) and ('t' in qname):
                s0n, s1n = qname[0], qname[2]
                tch.matmul(sbuff[s0n][idx].T, sbuff[s1n][idx],
                        out=self.Q[q])
                continue

            #3D outer products
            s0n, s1n, s2n = qname[0], qname[1], qname[2]
            self.Q[q] = tch.einsum('ai,aj,ak->ijk',sbuff[s0n][idx],sbuff[s1n][idx],sbuff[s2n][idx])

    def addin_chunk(self, idx):
        '''
        Resets chunk and adds together outer products
        '''
        self.N_loctot[idx] += self.chunk_pt[idx]
        for qt, Qloctot in zip(self.Q, self.Q_loctot):
            Qloctot[idx] += qt
        self.chunk_pt[idx] = 0

    def output(self) -> dict:
        '''
        Prepares output
        '''
        timestamps = binidxs = -1
        N_tot = np.zeros(self.bin_dims) * -1
        if self._summary:
            #collects tally
            Nloctot = self.N_loctot
            timestamps = list(self.timestamps[:self.sv_idx])
            binidxs = list(self.binidxs[:self.sv_idx])

            #combines tally variables
            N_tot = self.comm.reduce(Nloctot, root=self._root)
            timestamps = self.comm.reduce(timestamps, root=self._root)
            binidxs = self.comm.reduce(binidxs, root=self._root)

            #Convert to arrays
            timestamps = np.array(timestamps)
            binidxs = np.array(binidxs)

            #combines all outer products
            #the full-size reduce target only ever exists on the root, and only
            #from this point on -- the receive buffer is not needed elsewhere
            if self.isroot and not self.Q_tot:
                for size in self._Qsizes:
                    self.Q_tot.append(tch.zeros(self.bin_dims + size, dtype=self.DTYPE))
            for q, Qloctot in enumerate(self.Q_loctot):
                Qtot = self.Q_tot[q] if self.isroot else None
                self.comm.Reduce(Qloctot.to("cpu"), Qtot, root=self._root)

        if not self.isroot:
            return {}

        if N_tot is None:
            N_tot = np.zeros(self.bin_dims) * -1

        #normalizer to number of shots
        out = {}
        for qn, qtot in zip(self.Qnames, self.Q_tot):
            shape_diff = len(qtot.shape) - len(N_tot.shape)
            if shape_diff > 0:
                out_arr = qtot/np.expand_dims(N_tot, axis=tuple(-(i+1) for i in np.arange(shape_diff)))
            else:
                out_arr = qtot/N_tot
            out.update({qn: out_arr})

        #save tally variables
        out["Ntot"] = N_tot
        out['timestamps'] = timestamps
        out['binidxs'] = binidxs

        return out

    def conclude(self):
        """ Count in the last incomplete chunk after the data stream has ended """
        #loop through all bins

        for binidx in it.product(*[np.arange(i) for i in self.bin_dims]):
            if self.chunk_pt[binidx] > 0:
                for buff in self.sbuff.values():
                    buff[binidx][self.chunk_pt[binidx]:,:] = 0
                self.sum_chunk(binidx)
                self.addin_chunk(binidx)
        # self.update_output()
        if self._summary:
            self.comm.Barrier()
        return self.output()

    @property
    def isroot(self):
        if not self._summary:
            return False
        return self.comm.Get_rank() == self._root

    def set_root(self, root=0):
        self._root = root

def safe_comm(smd):
    if hasattr(smd, "_client_comm"):
        return smd._client_comm
    elif hasattr(smd, "Get_rank"):
        return smd
    return NoMPIWorld()

class NoMPIWorld(object):
    def Get_rank(self):
        return 0
    def Get_size(self):
        return 1
    def Barrier(self):
        return
    def Reduce(self, src, dest, root):
        dest[:] = src[:]
        return
    def reduce(self, src, root):
        return src

    
def dict2group(h5handle, d):
    for k, v in d.items():
        if isinstance(v, dict):
            g1 = h5handle.create_group(k)
            dict2group(g1, v)
        elif isinstance(v, np.ndarray):
            h5handle[k] = v
        else:
            h5handle.attrs[k] = v
    return

def downbin(matrix_array, Ntot, nbins):
    '''
    Stupid function that downbins outer products weighted by Ntot... generalized to any number of bins

    Inputs
        matrix_array (np.ndarray): arrays to be downbinned
        Ntot (np.ndarray): weights
        nbins (np.ndarray): final number of bins

    Returns
        combined_matrix (np.ndarray): downbinned array
    '''
    assert matrix_array.shape[0] % nbins == 0, f'Cannot evenly distribute {matrix_array.shape[0]} matrices into {nbins}'
    Ntot = np.array(np.array_split(Ntot, nbins))
    matrix_temp = np.array(np.array_split(matrix_array, nbins))
    combined_matrix = np.zeros((matrix_array.shape[0]//nbins,*matrix_array.shape[1:]))
    for i in range(nbins):
        temp = np.sum([Ntot[i][j] * matrix_temp[i][j] for j in range(Ntot.shape[1])],0)/np.sum(Ntot[i])
        combined_matrix[i] = temp
    return combined_matrix

def writeh5op(OUT_DIR, rank, ARGS, gen_cnfg, job_config, bintypes, bin_values, bin_lens, dim_output, regnames, out, axes):
    '''
    Generate an output *.h5 file for the outer product accumulator

    Inputs
        OUT_DIR (str): directory to output *.h5
        rank (int): rank of process
        ARGS : argparse result
        gen_cnfg: gen_cnfg imported object
        job_config: job_config imported object
        bin_values (list): binedges for each binning type
        bin_lens (list): number of bins per binning tier
        dim_output (dict): output dimensions for each key
        regnames (list): list of quantities to be accumulated
        out (dict): output dictionary containing all of the event data
        axes (dict): axes dictionary mapping keymaps to an axis
    '''

    #Prepare *.h5 file
    outH5Fname = f'{OUT_DIR}/{gen_fname(ARGS.RUN_NUM, job_config.v)}.h5'
    print(f'Output file name generated: {outH5Fname}\n')

    if os.path.isdir(OUT_DIR):
        print('preprocessed_folder exists: ', OUT_DIR)
    else:
        print('preprocessed_folder does not exist, creating: ', OUT_DIR)
        os.makedirs(OUT_DIR)

    #Generate *.h5 file
    with h5py.File(outH5Fname, 'w') as fout:
        print(f"rank={rank} preparing h5")
        print('Starting config files and miscellaneous stuff')

        frac_tab = getattr(job_config, 'frac_tab', 0)
        folds_num = getattr(job_config, 'folds_num', 1)

        #Load exp info as attrs
        from tmo_preproc.configs.config_utils import code_version
        fout.attrs['code_version'] = code_version()
        fout.attrs['exp'] = ARGS.EXPERIMENT
        fout.attrs['rnum'] = ARGS.RUN_NUM

        #Save configs
        fout.create_group('info')
        with open(gen_cnfg.__file__, 'r') as f:
            gen_cnfg_txt = f.read()
            fout['info'].create_dataset('gen_config', data=np.array(gen_cnfg_txt.encode('utf-8'), dtype='S'))
        with open(job_config.__file__, 'r') as f:
            job_config_txt = f.read()
            fout['info'].create_dataset('job_config', data=np.array(job_config_txt.encode('utf-8'), dtype='S'))
        if len(bin_lens) > 0:
            fout['info'].create_dataset('binedges', data=str([list(i) for i in bin_values]))
            fout['info'].create_dataset('bintypes', data=str(bintypes))

        #external link to tab
        if frac_tab > 0:
            fout['tab'] = h5py.ExternalLink(f'{OUT_DIR}/{gen_fname(ARGS.RUN_NUM, job_config.v)}_tab.h5', '/')

        #save axes
        print('Starting saving of the axes')
        fout.create_group('axes')
        dict2group(fout['axes'], axes)

        #prepare matrices
        fout.create_group('matrices')
        print('Starting preparation of h5 arrays')
        for op_key, val in out.items():
            #define output group
            if op_key in ['Ntot', 'timestamps', 'binidxs']:
                foutg = fout['info']
            else:
                foutg = fout['matrices']

            #first time through, create group
            #this is the only time through is not folding
            print('\tkey: ', op_key)

            #parameters that are actually binned
            if op_key in list(regnames) + ['Ntot']:
                    
                #create datasets (folds if folds, regular if not)
                if folds_num > 1:
                    foutg.create_dataset(f'{op_key}_folds', data=val)
                else:
                    foutg.create_dataset(op_key, data = val)

            #parameters that are not binned like timestamps and binidxs
            else:
                foutg.create_dataset(op_key, data=out[op_key], dtype=int)

        #if we are folding, then we need to downbin the folds axis...
        if folds_num > 1:
            print('Preparation complete. Downbinning data and writing to regular matrix in h5')

            #loop through all the keys again...
            for op_key in out.keys():
                #prep group name
                if op_key in ['Ntot', 'timestamps', 'binidxs']:
                    foutg = fout['info']
                else:
                    foutg = fout['matrices']

                #matrices other than Ntot get reduced along along folds axis
                if op_key in list(regnames):
                    print('\tkey: ', op_key)
                    out_arr = downbin_full(foutg[f'{op_key}_folds'][...], fout['info']['Ntot_folds'][...], axis=len(dim_output))[0]
                #ntot gets summed
                elif op_key == 'Ntot':
                    print('\tkey: ', op_key)
                    out_arr = np.sum(foutg['Ntot_folds'][...], axis=len(dim_output))
                #skip other keys, we don't care about them...
                else:
                    continue

                #Write to h5
                foutg.create_dataset(op_key, data=out_arr)