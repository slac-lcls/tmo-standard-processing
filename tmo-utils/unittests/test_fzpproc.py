import numpy as np
import sys
import h5py
import psana as ps
from pathlib import Path

import os
from mpi4py import MPI
comm = MPI.COMM_WORLD
rank = comm.Get_rank()
MPIsize = comm.Get_size()

UTIL_path= Path(str(os.getcwd())).parent.parent
sys.path.append(str(UTIL_path))
from tmo_utils.src.outprod import OutProdStreamer
from tmo_utils.tmo_analyzers import FZPAnalyzer

os.environ['PS_SRV_NODES'] = '1' #added for psana smalldata
os.environ['PS_EB_NODES'] = '4' # number of event builder nodes 

PSDSkwargs = {}
if MPIsize ==1:
    PSDSkwargs["max_events"] = 2000

fzp_a = FZPAnalyzer(200, pattern_period=8)

DETS = ["tmo_fzppiranha"]
ds = ps.DataSource(exp="tmol1043723", run=352, monitor=True,
                   detectors=["tmo_fzppiranha"], 
                   **PSDSkwargs
                   )
smd = ds.smalldata(filename='L10437r352.h5')

avgFZP = {"raw":0, "proc":0}
nshot = 0 
localsumFZP = {"raw": 0, "proc": 0}
localnshot = 0
for run in ds.runs():
    fzpr = run.Detector("tmo_fzppiranha")
    for nev, evt in enumerate(run.events()):
        data = {}
        fzpspec = fzpr.raw.raw(evt) 
        if fzpspec is None:
            continue
        fzpspec = fzpspec.astype(np.float64)
        fzpspec_raw = fzpspec.copy()
        fzpspec = fzp_a.rm_pattern(fzpspec)
        localsumFZP["raw"] = localsumFZP["raw"] + fzpspec_raw
        localsumFZP["proc"] = localsumFZP["proc"] + fzpspec
        localnshot += 1

nshot = smd.sum(localnshot)
for ky in avgFZP.keys():
    tmpsum = smd.sum(localsumFZP[ky])
    if tmpsum is not None:
        avgFZP[ky] = tmpsum / nshot

print(rank, nshot)

if smd.summary:
    smd.save_summary({"avgFZP":avgFZP}, nshot=nshot)
smd.done()