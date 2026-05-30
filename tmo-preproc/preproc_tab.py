import argparse, importlib, os, sys, time

import psana
import numpy as np
from mpi4py import MPI
from socket import gethostname
import h5py

import EP_dev as epd

from configs.config_utils import common_config_arguments, find_job_config_location, gen_fname


sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
        ".."
    )
)


def to_scalar(x):
    return x.item() if hasattr(x, 'item') else float(x)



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

job_config_location = find_job_config_location('preproc_tab', ARGS.config)

gen_cnfg   = importlib.import_module("configs.general_config")
job_config = importlib.import_module(job_config_location)

rank = MPI.COMM_WORLD.Get_rank()
size = MPI.COMM_WORLD.Get_size()


# ----- mode setup ----------------------------------------------------------

if getattr(job_config, 'mode', None) == 'shmem':
    outH5Fname = None
    callback_rate = getattr(job_config, 'callback_rate',1)

    if getattr(job_config, 'write_csv', False):
        outCSVname = os.path.expanduser(f"~/{ARGS.config}_m_{size}_cb_{callback_rate}.csv")
    else:
        outCSVname = None

    os.environ['PS_SRV_NODES'] = '1'
    mode = 'shmem'

    import EH_dev as ehd
    evt_handler = ehd.EventHandler(job_config.dets,
                                    CSV_file = outCSVname)
    callbacks = [evt_handler.callback]

else:
    OUT_DIR = f"/sdf/data/lcls/ds/tmo/{ARGS.EXPERIMENT}/scratch/preproc"
    outH5Fname = f"{OUT_DIR}/{gen_fname(ARGS.RUN_NUM, ARGS.config)}.h5"

    os.environ["PS_SRV_NODES"] = str(job_config.PS_SRV_NODES)
    os.environ["PS_EB_NODES"]  = str(job_config.PS_EB_NODES)

    mode = 'tab'

    callbacks = []

    # optional op tabulation
    if getattr(job_config, 'perform_op_tabulation', False):
        path = f'/sdf/data/lcls/ds/tmo/{ARGS.EXPERIMENT}/scratch/op/run{ARGS.RUN_NUM[0]}_{job_config.op_suffix}.h5'
        with h5py.File(path, 'r') as hf:
            op_ts = hf['timestamps'][...]
        timestamps = {'timestamps': np.array(op_ts[np.random.rand(op_ts.shape[0]) < 1/job_config.frac_tab], dtype=np.uint64)}
    else:
        timestamps = {}





# ----- data source ---------------------------------------------------------

if gethostname()[:3] == "drp":
    ds = psana.DataSource(shmem="tmo_meb1")
else:
    ds = psana.DataSource(
        exp=ARGS.EXPERIMENT, run=ARGS.RUN_NUM,
        live=ARGS.live_mode, xdetectors=["epics"],
        max_events=1_000, **timestamps
    )

smd = ds.smalldata(
    filename=outH5Fname,
    callbacks=callbacks,
    batch_size=getattr(job_config, 'batch_size', 1)
)


# ----- event loop ----------------------------------------------------------

for run in ds.runs():

    EP = epd.EventProcessor(run, job_config.dets)

    event_build              = 0
    event_building_timing_sum = 0.0
    event_build_tic          = time.time()
    events_since_callback    = 0

    for nevt, evt in enumerate(run.events()):

        evt_building_timing = (time.time() - event_build_tic)*1_000
        event_building_timing_sum += (evt_building_timing) 
        event_build += 1

        # Analysis
        loop_tic = time.time()
        evt_data = EP.evt_loop(evt)
        loop_timing = (time.time()-loop_tic) * 1_000

        # Damage Handling
        if evt_data is None:
            event_build_tic       = time.time()
            events_since_callback += 1
            continue

        # Shared-memory processing
        if mode == 'shmem':

            if event_build > 0 and event_build % 10_000 == 0:

                lines = [f'\n--- rank {rank} timing snapshot @ {event_build} events ---']

                # psana event delivery (build) time
                mean_build = event_building_timing_sum / event_build
                lines.append(f'  {"event_build (psana delivery)":<25} {mean_build:.3f} ms')

                for ana in EP.analyzers:
                    key = ana.cnfg['key']
                    r, _, _ = ana._timing_stats('read')
                    a, _, _ = ana._timing_stats('analyze')
                    ac, _, _ = ana._timing_stats('accumulate')
                    lines.append(f'  {ana.cnfg["analyzer"]:<25} r={r:.3f} a={a:.3f} ac={ac:.3f} ms')
                # print('\n'.join(lines), flush=True)

            events_since_callback += 1
            if nevt % callback_rate == 0:
                evt_data.update(EP.accumulate_data())
                evt_data['evt_building_timing'] = evt_building_timing
                evt_data['loop_timing'] = loop_timing
                evt_data['rank'] = rank
                evt_data['n_events_in_batch'] = events_since_callback
                events_since_callback = 0
                callback_q = True
            else:
                callback_q = False
        else:
            callback_q = True

        if callback_q:
            evt_data['walltime'] = time.time()
            smd.event(evt, **evt_data)

        event_build_tic = time.time()


# ----- timing summary ------------------------------------------------------

    if smd.summary:

        print(f'rank {rank} gathering summary data')

        timing_sum = {}
        for ana in EP.analyzers:
            key = ana.cnfg['key']
            for sub in ['read', 'analyze', 'accumulate', 'binning']:
                mean, std, n = ana._timing_stats(sub)
                timing_sum[f'{key}_{sub}'] = smd.sum(mean)

        n_workers               = smd.sum(1)
        event_building_total_ms = smd.sum(event_building_timing_sum)
        total_event_builds      = smd.sum(event_build)

        if timing_sum[f'{EP.analyzers[0].cnfg["key"]}_read'] is not None:
            n_workers_val = to_scalar(n_workers)
            timing_means  = {k: to_scalar(v) / n_workers_val for k, v in timing_sum.items()}

            mean_event_build_ms = to_scalar(event_building_total_ms) / to_scalar(total_event_builds)

            lines = []
            lines.append(f'\n {"*"*10} Rank {rank} sees the summary data ')
            lines.append('')
            lines.append('='*80)
            lines.append(f'  Timing Summary — averaged across {n_workers_val:.0f} worker ranks')
            lines.append(f'  event building time per event = {mean_event_build_ms:.3f} ms')
            lines.append('='*80)
            lines.append(f'  {"analyzer":<25} {"read":>10} {"analyze":>10} {"accumulate":>10} {"binning":>10}  (ms)')
            lines.append(f'  {"-"*78}')

            ana_total = 0.0
            for ana in EP.analyzers:
                key      = ana.cnfg['key']
                analyzer = ana.cnfg['analyzer']
                r  = timing_means[f'{key}_read']
                a  = timing_means[f'{key}_analyze']
                ac = timing_means[f'{key}_accumulate']
                b  = timing_means[f'{key}_binning']
                ana_total += r + a + ac
                lines.append(f'  {analyzer:<25} {r:>10.3f} {a:>10.3f} {ac:>10.3f} {b:>10.3f}')

            lines.append(f'  {"-"*78}')
            if ana_total > 0:
                lines.append(f'  total per-event time : {ana_total:.3f} ms  →  max rate ~{1000/ana_total:.0f} Hz per rank')
            lines.append(f'{"="*80}\n')

            print('\n'.join(lines), flush=True)

        smd.save_summary()
    else:
        print(f'rank {rank} not seeing summary data')


    smd.done()

    if rank==size-1: print('closing file')
    sys.exit()