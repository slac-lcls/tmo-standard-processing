import argparse, importlib, os, sys, time

import psana

import numpy as np

from mpi4py import MPI
import h5py

import EP_dev as epd

from configs.config_utils import common_config_arguments, find_job_config_location, gen_fname


sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
          "..")
          )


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

job_config_location = find_job_config_location('preproc_tab',ARGS.config)

gen_cnfg = importlib.import_module("configs.general_config")
job_config = importlib.import_module(job_config_location)

rank = MPI.COMM_WORLD.Get_rank()
size = MPI.COMM_WORLD.Get_size()


# Shared-Memory or Offline tabulated processing : 
if getattr(job_config, 'mode', None) == 'shmem':

    outH5Fname = None

    os.environ['PS_SRV_NODES']='1' # one mpi core gathers/plots data

    mode = 'shmem'

    if rank ==size-1: # plotting callback only ran on the callback node
        import EH_dev as ehd

        evt_handler = ehd.EventHandler(job_config.dets)
        callbacks = [evt_handler.callback]
        
    else:
        callbacks = []

else:
    OUT_DIR = f"/sdf/data/lcls/ds/tmo/{ARGS.EXPERIMENT}/scratch/preproc"
    outH5Fname = f"{OUT_DIR}/{gen_fname(ARGS.RUN_NUM, ARGS.config)}.h5"

    os.environ["PS_SRV_NODES"] = str(job_config.PS_SRV_NODES)
    os.environ["PS_EB_NODES"] = str(job_config.PS_EB_NODES)

    mode = 'tab'

    callbacks = []


Nfound = 0

if getattr(job_config,'perform_op_tabulation',False):

    path = f'/sdf/data/lcls/ds/tmo/{ARGS.EXPERIMENT}/scratch/op/run{ARGS.RUN_NUM[0]}_{job_config.op_suffix}.h5'

    with h5py.File(path, 'r') as hf:
        op_ts = hf['timestamps'][...]
    timestamps = {'timestamps':np.array(op_ts[np.random.rand(op_ts.shape[0]) < 1/job_config.frac_tab], dtype=np.uint64)}
else:
    timestamps = {}


ds = psana.DataSource(
    exp=ARGS.EXPERIMENT, run=ARGS.RUN_NUM, live=ARGS.live_mode, xdetectors=["epics"], max_events = 1_000,**timestamps
    )

smd = ds.smalldata(filename=outH5Fname,callbacks = callbacks,
                   batch_size=getattr(job_config,'batch_size',1))

for run in ds.runs():

    if size == 1 or (size - int(os.environ['PS_SRV_NODES'])) > rank:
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

        if mode == 'shmem':
            if nevt % getattr(job_config, 'callback_rate', 1) == 0:
                evt_data.update(EP.accumulate_data())
                callback_q = True
            else:
                callback_q = False
        else:
            callback_q = True
        
        if callback_q:
            smd.event(evt, **evt_data)

        Nfound += 1


if smd.summary:

    Nfound = smd.sum(Nfound)

    # pretty-print timing summary
    timing_sum = {}
    for key in EP.timing:
        mean, std, n = EP._timing_stats(key)
        timing_sum[key] = smd.sum(mean)

    n_workers = smd.sum(1)  # each worker contributes 1, EB/server don't


    if timing_sum['evt_wait'] is not None:

        def to_scalar(x):
            return x.item() if hasattr(x, 'item') else float(x)

        n_workers_val = n_workers.item() if hasattr(n_workers, 'item') else n_workers
        timing_means = {key: val.item() / n_workers_val for key, val in timing_sum.items()}

        lines = []
        lines.append(f'\n {"*"*10} Rank {rank} sees the summary data ')
        lines.append('')
        lines.append('='*68)
        lines.append(f'  Timing Summary — averaged across {to_scalar(n_workers):.0f} worker ranks')
        lines.append('='*68)
        lines.append(f'  {"metric":<35} {"mean (ms)":>15}')
        lines.append(f'  {"-"*66}')
        lines.append(f'  {"evt_wait":<35} {timing_means["evt_wait"]:>15.3f}')
        lines.append(f'  {"-"*66}')
        lines.append('  per-analyzer breakdown')
        lines.append(f'  {"-"*66}')

        ana_total = 0.0
        for ana in EP.analyzers:
            key = ana.cnfg['key']
            val = timing_means[key]
            ana_total += val
            lines.append(f'  {key:<35} {val:>15.3f}')

        lines.append(f'  {"-"*66}')
        lines.append(f'  {"accumulate_data":<35} {timing_means["accumulate_data"]:>15.3f}')

        if ana_total > 0:
            bottleneck = max(EP.analyzers, key=lambda a: timing_means[a.cnfg['key']])
            b_key = bottleneck.cnfg['key']
            lines.append(f'\n  bottleneck : {b_key} ({timing_means[b_key]:.3f} ms, {100*timing_means[b_key]/ana_total:.1f}% of total)')
            lines.append(f'  total ana  : {ana_total:.3f} ms  →  max rate ~{1000/ana_total:.0f} Hz per rank')

        lines.append(f'{"="*68}\n')
        
        print('\n'.join(lines), flush=True)

    smd.save_summary(
        Nfound=Nfound,
    )
else:
    print(f'rank {rank} not seeing summary data')

smd.done()
