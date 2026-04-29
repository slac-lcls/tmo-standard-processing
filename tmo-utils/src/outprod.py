import torch as tch
from mpi4py import MPI
import numpy as np
import time

# DTYPE_SS = tch.float32 # Single-shot
# DTYPE = tch.float32

class OutProdStreamer:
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
        dims:dict provides the sizes of the data in single-shot evt_data, must share the same set of keys as evt_data
        ddof:int=1 specifies the “Delta Degrees of Freedom”, see numpy.cov.__doc__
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
    def __init__(self, config:dict, smd=None):
        self.comm = safe_comm(smd)
        self.s2dmap = {} # symbol-to-data_entry map
        for ky, vl in config["keymap"].items():
            rnam = parse_1var(ky)
            if rnam != "":
                self.s2dmap[rnam] = vl
        # set up the data structure
        regnames = config.get("regnames", ['A', 'AtA', 'B', 'AtB'])
        self.register(regnames)
        self.chunk_size = config.get('chunk_size', 10)
        self.chunk_pt = 0
        self.ddof = config.get("ddof", 1) # “Delta Degrees of Freedom”, see numpy.cov
        dtyp = config.get("dtype", 'float64')
        assert dtyp in ['float64', 'float32']
        exec(f"self.DTYPE = tch.{dtyp}")
        # self.N_tot = None
        # self.output = {}
        self.N_loctot = None
        self.N_rejgmd = None
        self.N_rejxgmd = None
        self.N_rejwav8 = None
        self.N_rejfzp = None
        self.N_rejdest = None
        self.N_rejimtt = None
        self.N_rejfzproi = None
        self.N_rejbinidx = None
        self.timestamps = None
        self.binidxs = None
        self.bin_dims = config['bin_dims']
        self.set_root()
        self._summary = (not hasattr(smd, "summary")) or smd.summary
        _device = "cpu"
        if self.USEGPU and self._summary and tch.cuda.is_available():
            _device = f"cuda:{self.comm.Get_rank()}"
        self._device = tch.device(_device)
        self.Q, self.Q_loctot, self.Q_tot = [], [], []
        # Allocate if dimensions are provided
        if "dims" in config:
            zero_data = {}
            for name in self.s2dmap.values():
                dim = np.prod(config["dims"][str(name)])
                zero_data[str(name)] = tch.zeros(dim, dtype=self.DTYPE)
            self.allocQ(zero_data)

    def register(self, names:list):
        """ Register the quantities to be output
        names: Names of all quantities to output, including mean spec, outerprod and cov
        Mean spec and outerproduct are to be accumulated, while cov is derived from them.
        This method figures out
            (1) what spectra to read from evt_data in method:run, i.e. settle down attr:s2dmap
            (2) what quantities to accumulate over shots, i.e. settle down attr:Qnames
        """
        self.out_names = []
        # 1. Spectra to read
        for name in names:
            has_var, rname = self.check_keymap_complete(name)
            assert has_var, f"Missing crucial variable for {name} in config.keymap"
            self.out_names.append(rname)
        # 2. Quantities to accumulate
        self.Qnames = [] # Names of quantities to be accumulated
        self.cov_names = [] # Names of covariance to be calculated at the final output step
        for nm in names:
            s01, typ = parse_2var(nm)
            if typ == 'c':
                opnm = f"{s01[0]}t{s01[1]}"
                for qnm in list(s01) + [opnm]:
                    if not qnm in self.out_names: self.Qnames.append(qnm)
                # qids = (self.Qnames.index(qnm) for qnm in [s0n, s1n, opnm])
                self.cov_names.append(nm)
                continue
            if nm not in self.Qnames:
                self.Qnames.append(nm)

    def check_keymap_complete(self, name):
        #1 variable average
        rnam = parse_1var(name)
        if rnam != "":
            return (rnam in self.s2dmap), rnam
        #2 variable OP/cov
        s01, typ = parse_2var(name)
        if s01 != "":
            s0, s1 = s01[0], s01[1]
            has_var = (s0 in self.s2dmap) and (s1 in self.s2dmap)
            rnam = f"{s0}t{s1}"
            if typ == 'c':
                rnam = f"c{s0}{s1}"
            return has_var, rnam
        #3 variable OP
        s02, typ = parse_3var(name)
        if s02 == "":
            raise ValueError(f"Cannot parse {name} as an outerprod or a covariance expression")
        s0, s1, s2 = s02[0], s02[1], s02[2]
        has_var = (s0 in self.s2dmap) and (s1 in self.s2dmap) and (s2 in self.s2dmap)
        rnam = f'{s0}{s1}{s2}'
        return has_var, rnam

    def allocQ(self, evt_data):
        """ Allocate reusable memory
        3 lists of reusable caches are to be created here:
        In attr:Q there are the chunk results on each node
        In attr:Q_latest there are the sum across nodes in the latest chunk
        In attr:Q_tot there are the total of all the historical sum
        """
        # Total (across nodes) Number of shots accumulated
        # self.N_tot = 0 if self.isroot else -1 # this value only increases on the root node
        self.N_loctot = 0
        self.N_rejgmd = 0
        self.N_rejxgmd = 0
        self.N_rejwav8
        self.N_rejfzp = 0
        self.N_rejdest = 0
        self.N_rejimtt = 0
        self.N_rejfzproi = 0
        self.N_rejbinidx = 0
        self.timestamps = np.zeros(int(1e8), dtype=int)
        self.binidxs = np.zeros((int(1e8), self.bin_dims), dtype=int)
        sizes = {}
        self.sbuff = {} # buffers for chunk of spectra
        for sname, det in self.s2dmap.items():
            if type(det) == type([]):
                size = np.sum([len(evt_data[det_iter]) if hasattr(evt_data[det_iter],"__len__") else 1 for det_iter in det])
                sizes[sname] = size
                self.sbuff[sname] = tch.zeros((self.chunk_size, size), dtype=self.DTYPE, device=self._device)
            else:
                size = len(evt_data[det]) if hasattr(evt_data[det],"__len__") else 1
                sizes[sname] = size
                self.sbuff[sname] = tch.zeros((self.chunk_size, size), dtype=self.DTYPE, device=self._device)

        self.Q, self.Q_loctot, self.Q_tot = [], [], []
        for qn in self.Qnames:
            if len(qn) == 1:
                size = sizes[qn]
            elif (len(qn) == 3) and ('t' in qn):
                s0, s1 = qn[0], qn[2]
                size = (sizes[s0],sizes[s1])
            else:
                s0, s1, s2 = qn[0], qn[1], qn[2]
                size = (sizes[s0],sizes[s1],sizes[s2])
            self.Q.append(tch.zeros(size, dtype=self.DTYPE, device=self._device))
            self.Q_loctot.append(tch.zeros(size, dtype=self.DTYPE, device=self._device))
            if not self.isroot:
                size = 1
            self.Q_tot.append(tch.zeros(size, dtype=self.DTYPE))
            # self.Q_tot.append(np.zeros(size, dtype=np.float64))

    def run(self, evt_data):
        """
        Core function that interfaces with the single-shot data.
        evt_data: a dictionary or structured array that accepts keys
        The streamer will follow the speification in config['keymap']
            to read the corresponding entries in evt_data
        """
        if self.N_loctot is None:
            # First time seeing the data, need to allocate a few things
            self.allocQ(evt_data)
        for sname, det in self.s2dmap.items():
            if sname=='I' or sname == 'J' or sname == 'H':
                data = evt_data[det]
                self.sbuff[sname][self.chunk_pt] = data
            elif type(det) == type([]):
                data = tch.tensor([evt_data[det_iter] for det_iter in det], dtype=self.DTYPE).to(self._device)
                self.sbuff[sname][self.chunk_pt,:] = data[:]
            else:
                data = tch.tensor(evt_data[det], dtype=self.DTYPE).to(self._device)
            # exec(f"{sname} = data")
            # print(sname)
                self.sbuff[sname][self.chunk_pt,:] = data[:]
        self.chunk_pt += 1
        chunk_full = (self.chunk_size==self.chunk_pt)
        if chunk_full:
            # for q, qname in enumerate(self.Qnames):
            #     if len(qname) == 1:
            # #         exec(f"self.Q[q] = {qname}")
            #         continue
            #     s0n, s1n = qname[0], qname[2]
            #     # exec(f"tch.outer({s0n}, {s1n}, out=self.Q[q])")
            self.sum_chunk()
            self.addin_chunk()
            # self.update_output()
        # return self.output

    def run_chunk(self, evt_chunk):
        # if self.N_loctot is None:
        #     # First time seeing the data, need to allocate a few things
        #     evt_data = {ky: dat[0] for ky, dat in evt_chunk.items()}
        #     self.allocQ(evt_data)
        for sname, det in self.s2dmap.items():
            self.sbuff[sname] = tch.tensor(evt_chunk[det], dtype=self.DTYPE).to(self._device)
        self.chunk_pt = evt_chunk[det].shape[0]
        self.sum_chunk()
        self.addin_chunk()
    
    def sum_chunk(self):
        # sbuff = {s:bf.to(DTYPE) for s,bf in self.sbuff.items()}
        sbuff = self.sbuff
        for q, qname in enumerate(self.Qnames):
            tic = time.time()
            if len(qname) == 1:
                self.Q[q] = sbuff[qname].sum(dim=0)
                # print(f'{qname}: {time.time()-tic}')
                continue
            elif (len(qname) == 3) and ('t' in qname):
                s0n, s1n = qname[0], qname[2]
                tch.matmul(sbuff[s0n].T, sbuff[s1n],
                        out=self.Q[q])
                # print(f'{qname}: {time.time()-tic}')
                continue
            s0n, s1n, s2n = qname[0], qname[1], qname[2]
            self.Q[q] = tch.einsum('ai,aj,ak->ijk',sbuff[s0n],sbuff[s1n],sbuff[s2n])
            # print(f'{qname}: {time.time()-tic}')

    def addin_chunk(self):
        if self.N_loctot is None:
            raise RuntimeError(f"rank={self.comm.Get_rank()} tries to add in a chunk before seeing any shots.")
        self.N_loctot += self.chunk_pt
        for qt, Qloctot in zip(self.Q, self.Q_loctot):
            Qloctot += qt
        self.chunk_pt = 0

    def output(self) -> dict:
        N_tot = -1
        rej_gmd = -1
        rej_xgmd = -1
        rej_wav8 = -1
        rej_fzp = -1
        rej_dest = -1
        rej_imtt = -1
        rej_fzproi = -1
        rej_binidx = -1
        timestamps = -1
        binidxs = -1
        if self._summary:
            Nloctot = 0 if self.N_loctot is None else self.N_loctot
            rejgmd = 0 if self.N_rejgmd is None else self.N_rejgmd
            rejxgmd = 0 if self.N_rejxgmd is None else self.N_rejxgmd
            rejwav8 = 0 if self.N_rejwav8 is None else self.N_rejwav8
            rejfzp = 0 if self.N_rejfzp is None else self.N_rejfzp
            rejdest = 0 if self.N_rejdest is None else self.N_rejdest
            rejimtt = 0 if self.N_rejimtt is None else self.N_rejimtt
            rejfzproi = 0 if self.N_rejfzproi is None else self.N_rejfzproi
            rejbinidx = 0 if self.N_rejbinidx is None else self.N_rejbinidx
            timestamps = [] if self.timestamps is None else list(self.timestamps[:self.timestamps[-1]])
            binidxs = [] if self.binidxs is None else list(self.binidxs[:self.timestamps[-1]])
            N_tot = self.comm.reduce(Nloctot, root=self._root)
            rej_gmd = self.comm.reduce(rejgmd, root=self._root)
            rej_xgmd = self.comm.reduce(rejxgmd, root=self._root)
            rej_wav8 = self.comm.reduce(rejwav8, root=self._root)
            rej_fzp = self.comm.reduce(rejfzp, root=self._root)
            rej_dest = self.comm.reduce(rejdest, root=self._root)
            rej_imtt = self.comm.reduce(rejimtt, root=self._root)
            rej_fzproi = self.comm.reduce(rejfzproi, root=self._root)
            rej_binidx = self.comm.reduce(rejbinidx, root=self._root)
            timestamps = self.comm.reduce(timestamps, root=self._root)
            binidxs = self.comm.reduce(binidxs, root=self._root)
            timestamps = np.array(timestamps)
            binidxs = np.array(binidxs)
            assert len(self.Q_tot)>0, "No Q_tot has been allocated. Probably no shots have been seen yet."
            
            for Qloctot, Qtot in zip(self.Q_loctot, self.Q_tot):
                self.comm.Reduce(Qloctot.to("cpu"), Qtot, root=self._root)
                # self.comm.Reduce(Qloctot.numpy(), Qtot, root=self._root)
        if N_tot is None:
            N_tot = -1
        out = {qn: qtot/N_tot for qn, qtot in zip(self.Qnames, self.Q_tot)}
        if self._summary:
            for cname in self.cov_names:
                s01 = parse_2var(cname)[0]
                s0, s1 = s01[0], s01[1]
                cov = out[f"{s0}t{s1}"] - out[s0][:,None] * out[s1][None,:]
                if self.ddof > 0:
                    cov *= N_tot / (N_tot-self.ddof)
                out[cname] = cov
        out["Ntot"] = N_tot
        out['rej_gmd'] = rej_gmd
        out['rej_xgmd'] = rej_xgmd
        out['rej_wav8'] = rej_wav8
        out['rej_fzp'] = rej_fzp
        out['rej_dest'] = rej_dest
        out['rej_imtt'] = rej_imtt
        out['rej_fzproi'] = rej_fzproi
        out['rej_binidx'] = rej_binidx
        out['timestamps'] = timestamps
        out['binidxs'] = binidxs
        if self.isroot:
            return out
        return {}

    @property
    def isroot(self):
        if not self._summary:
            return False
        return self.comm.Get_rank() == self._root

    def set_root(self, root=0):
        self._root = root

    def conclude(self):
        """ Count in the last incomplete chunk after the data stream has ended """
        if self.chunk_pt > 0:
            for buff in self.sbuff.values():
                buff[self.chunk_pt:,:] = 0
            self.sum_chunk()
            self.addin_chunk()
        # self.update_output()
        if self._summary:
            self.comm.Barrier()
        return self.output()

    def trim_output(self, out:dict) -> dict:
        """Trim the output to the original input required names"""
        exist_keys = list(out.keys())
        for ky in exist_keys:
            if not (ky in self.out_names+["Ntot","rej_gmd","rej_xgmd","rej_wav8","rej_fzp","rej_dest","rej_imtt","rej_fzproi","rej_binidx","timestamps","binidxs"]):
                del out[ky]
        return out

def safe_comm(smd):
    if hasattr(smd, "_client_comm"):
        return smd._client_comm
    elif hasattr(smd, "Get_rank"):
        return smd
    return NoMPIWorld()

def parse_1var(nm:str) -> str:
    if len(nm) == 1:
        return nm.upper()
    return ""

def parse_2var(nm:str) -> tuple[str,str]:
    if len(nm) != 3:
        return "", ""
    if nm[1] == 't':
        return nm[0].upper()+nm[2].upper(), "t"
    if nm[0] == 'c':
        return nm[1:].upper(), "c"
    return "", ""

def parse_3var(nm:str) -> tuple[str,str]:
    if len(nm) != 3:
        return "", ""
    if (nm[1] == 't') or (nm[0] == 'c'):
        return "", ""
    return nm[0].upper()+nm[1].upper()+nm[2].upper(), 't'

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

def lookup_ndim(symbol, opconfig):
    opkymap = opconfig["keymap"]
    dims = opconfig["dims"]
    d = dims[opkymap[symbol]]
    if hasattr(d,'__len__'):
        return len(d)
    return 1