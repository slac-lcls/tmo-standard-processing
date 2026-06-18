import argparse, importlib, os, sys, time

import psana

import numpy as np

from functools import partial
from mpi4py import MPI
import h5py


from configs.config_utils import common_config_arguments, find_job_config_location, gen_fname

sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
          "..")
          )

from tmo_utils.tmo_analyzers import ATMAnalyzer
import tmo_utils.event_processor as epd


parser = argparse.ArgumentParser(description="Preprocessing Tabulation Application")
parser = common_config_arguments(parser)
parser.add_argument(
    "-l",
    "--live_mode",
    type=bool,
    help="Run in live mode reading from the ffb servers",
    default=False,
)
ARGS = parser.parse_args()

job_config_location = find_job_config_location('preproc',ARGS.config)

gen_cnfg = importlib.import_module("configs.general_config")
job_config = importlib.import_module(job_config_location)

os.environ["PS_SRV_NODES"] = str(job_config.PS_SRV_NODES)
os.environ["PS_EB_NODES"] = str(job_config.PS_EB_NODES)

rank = MPI.COMM_WORLD.Get_rank()
size = MPI.COMM_WORLD.Get_size()

mode = os.environ.get("PS_PARALLEL", "mpi")


OUT_DIR = f"/sdf/data/lcls/ds/tmo/{ARGS.EXPERIMENT}/scratch/preproc"

outH5Fname = f"{OUT_DIR}/{gen_fname(ARGS.RUN_NUM, ARGS.config)}.h5"



Nfound = 0

if getattr(job_config,'perform_op_tabulation',False):

    path = f'/sdf/data/lcls/ds/tmo/{ARGS.EXPERIMENT}/scratch/op/run{ARGS.RUN_NUM[0]}_{job_config.op_suffix}.h5'

    with h5py.File(path, 'r') as hf:
        op_ts = hf['timestamps'][...]
    timestamps = {'timestamps':np.array(op_ts[np.random.rand(op_ts.shape[0]) < 1/job_config.frac_tab], dtype=np.uint64)}
else:
    timestamps = {}


ds = psana.DataSource(
    exp=ARGS.EXPERIMENT, run=ARGS.RUN_NUM, live=ARGS.live_mode, xdetectors=["epics"], **timestamps
    )

smd = ds.smalldata(filename=outH5Fname, 
                   batch_size=getattr(job_config,'batch_size',100))

for run in ds.runs():

    if size == 1 or (size - (job_config.PS_SRV_NODES)) > rank:
        EP = epd.EventProcessor(run, job_config.dets)

    t0_timestamp = time.time()

    for nevt, evt in enumerate(run.events()):
        if nevt % 1000 == 0:
            print(
                f" time since start : {int((time.time() - t0_timestamp))} seconds : {nevt} : on rank {rank} ~ "
            )
        
        evt_data = EP.evt_loop(evt)
        if evt_data is None:
            continue
        smd.event(evt, **evt_data)

        Nfound += 1


if smd.summary:

    Nfound = smd.sum(Nfound)
    summary_info = {}  # a nested dictionary that will be flattened within smd.save_summary

    # for i in range(2, len(scaninfo)):
    #     summary_info["scan_var_name_" + str(i - 2)] = str(scaninfo[i][0][0])
    # summary_info["ATMdesc"] = atm_analyzer.export_state


    # with open(gen_cnfg.__file__, "r") as f:
    #     gen_cnfg_txt = f.read()
    #     summary_info["gen_cnfg"] = np.array(gen_cnfg_txt.encode("utf-8"), dtype="S")
    # with open(cnfg.__file__, "r") as f:
    #     cnfg_txt = f.read()
    #     summary_info["cnfg"] = np.array(cnfg_txt.encode("utf-8"), dtype="S")

    smd.save_summary(
        summary_info,
        Nfound=Nfound,
    )


smd.done()
