import argparse, importlib, os, re, sys, time

import psana
import numpy as np
from mpi4py import MPI
from socket import gethostname
import h5py

from tmo_preproc import event_processor as epd

from tmo_preproc.configs.config_utils import common_config_arguments, load_job_config, gen_fname, code_version
from tmo_utils.logging_utils import set_verbose, vprint


def to_scalar(x):
    return x.item() if hasattr(x, 'item') else float(x)


def out_size(d, is_var=False, acc=None):
    '''Bytes and dataset count one event sends to the SRV writers, split fixed vs variable
    length the way psana.smalldata does: a dataset is variable length when any part of its
    key path starts with var_ (nested dicts become groups). A variable length dataset costs
    one appended element per event regardless of its length.'''
    acc = acc if acc is not None else {'fixed': [0, 0], 'vlen': [0, 0]}
    for k, v in d.items():
        var = is_var or k.startswith('var_')
        if isinstance(v, dict):
            out_size(v, var, acc)
            continue
        kind = 'vlen' if var else 'fixed'
        acc[kind][0] += v.nbytes if hasattr(v, 'nbytes') else 8
        acc[kind][1] += 1
    return acc


def print_timing_snapshot(EP, event_build, event_building_timing_sum,
                          smd_sum=False, smd=None):
    '''
    Print per-rank or cross-rank timing snapshot.

    If smd_sum=True, aggregate across all worker ranks via smd.sum and only
    print on the rank that receives the sum (returns False on other ranks).
    Otherwise prints local per-rank stats.
    '''
    if smd_sum:
        timing_sum = {}
        for ana in EP.analyzers:
            key = ana.cnfg['key']
            for sub in ['read', 'analyze', 'accumulate', 'binning']:
                mean, std, n = ana._timing_stats(sub)
                timing_sum[f'{key}_{sub}'] = smd.sum(mean)

        n_workers               = smd.sum(1)
        event_building_total_ms = smd.sum(event_building_timing_sum)
        total_event_builds      = smd.sum(event_build)

        if timing_sum[f'{EP.analyzers[0].cnfg["key"]}_read'] is None:
            return False

        n_workers_val = to_scalar(n_workers)
        timing_means  = {k: to_scalar(v) / n_workers_val for k, v in timing_sum.items()}
        mean_build    = to_scalar(event_building_total_ms) / to_scalar(total_event_builds)
        header        = f'Timing Summary — averaged across {n_workers_val:.0f} worker ranks'
    else:
        timing_means = {}
        for ana in EP.analyzers:
            key = ana.cnfg['key']
            for sub in ['read', 'analyze', 'accumulate', 'binning']:
                mean, _, _ = ana._timing_stats(sub)
                timing_means[f'{key}_{sub}'] = mean
        mean_build = event_building_timing_sum / event_build if event_build > 0 else 0.0
        header     = f'Timing Snapshot — rank {rank} @ {event_build} events'

    lines = []
    lines.append('')
    lines.append('='*80)
    lines.append(f'  {header}')
    lines.append(f'  event building time per event = {mean_build:.3f} ms')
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

    vprint(1, '\n'.join(lines))
    return True

parser = argparse.ArgumentParser(description="Preprocessing Tabulation Application")
parser = common_config_arguments(parser)
parser.add_argument(
    "--max_events",
    type=int,
    default=0,
    help="Stop after N events (0 = full run); for config tests and benchmarks",
)
ARGS = parser.parse_args()

gen_cnfg   = importlib.import_module("tmo_preproc.configs.general_config")
job_config = load_job_config('tab', ARGS.config)

rank = MPI.COMM_WORLD.Get_rank()
size = MPI.COMM_WORLD.Get_size()

if rank == 0:
    print(f"[tmo_preproc] running {__file__}", flush=True)
    print(f"[tmo_preproc] code version: {code_version()}", flush=True)

verbose = getattr(job_config, 'verbose', 1)
set_verbose(verbose)

vprint(1, f'rank {rank}/{size} initializing')


# ----- mode setup ----------------------------------------------------------

is_shmem = getattr(job_config, 'mode', None) == 'shmem'
is_drp   = gethostname()[:3] == "drp"

vprint(2, f'rank {rank}: is_shmem={is_shmem}, is_drp={is_drp}')


if is_shmem:
    outH5Fname = None
    events_per_callback = getattr(job_config, 'events_per_callback', 1)

    outCSVname = (
        os.path.expanduser(f"~/{ARGS.config}_m_{size}_cb_{events_per_callback}.csv")
        if getattr(job_config, 'write_csv', False) else None
    )

    reset_pv_name = 'TMO:VARS:INT:10'
    elog_pv_name  = 'TMO:VARS:STRING:10'
        

    os.environ['PS_SRV_NODES'] = '1'

    if is_drp:
        server_rank = 0
    else:
        server_rank = size-1

    vprint(2, f'rank {rank}: server_rank={server_rank}, outCSVname={outCSVname}')

    if rank == server_rank:
        vprint(1, f'rank {rank} constructing EventHandler')
        from tmo_preproc import event_handler as ehd

        evt_handler = ehd.EventHandler(
            job_config.dets,
            CSV_file=outCSVname,
            reset_pv_name=reset_pv_name,
            elog_pv_name=elog_pv_name,
            verbose=verbose,
        )

        callbacks = [evt_handler.callback]
    
    else:
        callbacks = []

else:
    suff = getattr(job_config, 'v', ARGS.config)
    # a config may redirect the h5 (benchmarks write under scratch/bench); {exp} is filled in
    OUT_DIR    = getattr(job_config, 'output_dir',
                         '/sdf/data/lcls/ds/tmo/{exp}/hdf5/smalldata/preproc').format(exp=ARGS.EXPERIMENT)
    outH5Fname = f'{OUT_DIR}/{gen_fname(ARGS.RUN_NUM, suff)}.h5'
    os.makedirs(OUT_DIR, exist_ok=True)

    os.environ["PS_SRV_NODES"] = str(getattr(job_config, 'PS_SRV_NODES', 3))
    os.environ["PS_EB_NODES"]  = str(getattr(job_config, 'PS_EB_NODES',  3))

    callbacks = []

    vprint(1, f'rank {rank}: output file {outH5Fname}')

    # optional op tabulation
    if getattr(job_config, 'perform_op_tabulation', False):
        path = f'/sdf/data/lcls/ds/tmo/{ARGS.EXPERIMENT}/hdf5/smalldata/op/run{ARGS.RUN_NUM[0]}_{job_config.op_suffix}.h5'
        vprint(2, f'rank {rank} reading op tabulation from {path}')
        with h5py.File(path, 'r') as hf:
            op_ts = hf['timestamps'][...]
        timestamps = {'timestamps': np.array(op_ts[np.random.rand(op_ts.shape[0]) < 1/job_config.frac_tab], dtype=np.uint64)}
    else:
        timestamps = {}


# ----- data source ---------------------------------------------------------

# config PSDSKwargs first, then the CLI bound on top so --max_events wins
ds_kwargs = dict(getattr(job_config, 'PSDSKwargs', {}))
if ARGS.max_events:
    ds_kwargs['max_events'] = ARGS.max_events
# batch_size=1 sends one MPI message per event and costs about 8x in
# throughput (2.1 vs 16.4 kHz measured at 1 node x 40 tasks on r298).
# shmem keeps 1 so the callback sees every event as it arrives; a config
# can still override either default with batch_size
batch_size = getattr(job_config, 'batch_size', 1 if is_shmem else 1000)

# ----- provenance ----------------------------------------------------------
# One block per job naming what has changed under a measurement before: the
# psana release, the interpreter, the node set, the rank layout and the data
# source arguments. The code version is printed above.
hosts = sorted(set(MPI.COMM_WORLD.allgather(gethostname())))
_rel = re.search(r'rel/ana/([^/]+)/', psana.__file__)
psana_release = _rel.group(1) if _rel else os.path.dirname(psana.__file__)
if rank == 0:
    print(f"[tmo_preproc] psana release: {psana_release}", flush=True)
    print(f"[tmo_preproc] python: {sys.version.split()[0]} ({sys.executable})", flush=True)
    print(f"[tmo_preproc] ranks: {size} on {len(hosts)} host(s): {' '.join(hosts)}", flush=True)
    print(f"[tmo_preproc] PS_EB_NODES={os.environ.get('PS_EB_NODES')} PS_SRV_NODES={os.environ.get('PS_SRV_NODES')} "
          f"batch_size={batch_size} max_events={ARGS.max_events or 'all'} live={bool(ARGS.live_mode)}", flush=True)
    print(f"[tmo_preproc] DataSource kwargs: {ds_kwargs}", flush=True)

vprint(1, f'rank {rank} creating DataSource')
if is_shmem and is_drp:
    ds = psana.DataSource(shmem="tmo_meb1")
else:
    ds = psana.DataSource(
        exp=ARGS.EXPERIMENT, run=ARGS.RUN_NUM,
        live=ARGS.live_mode, #xdetectors=["epics"],
        **ds_kwargs,
        **timestamps if not is_shmem else {},
    )

vprint(1, f'rank {rank} creating smalldata')
smd = ds.smalldata(
    filename=outH5Fname,
    callbacks=callbacks,
    batch_size=batch_size,
)

# ----- event loop ----------------------------------------------------------

last_snapshot_time = time.time()
SNAPSHOT_INTERVAL_S = 10
PROM_SCRAPE_GRACE_S = 20   # longer than Prometheus' scrape interval, so the final values are recorded

# Optional Grafana gauges. When the config sets PSDSKwargs = {'monitor': True}, psana pushes
# its own registry to the Prometheus push gateway every 5 s from every rank (job = Slurm id,
# label rank). Gauges registered in that same registry ride along, so these show up next to
# psana_bd_rate etc. on the psana Grafana dashboard. Everything here is per worker rank over
# the last SNAPSHOT_INTERVAL_S window.
GAUGES = None
if ds_kwargs.get('monitor') if not (is_shmem and is_drp) else False:
    try:
        from prometheus_client import Gauge
        from psana.psexp import prometheus_manager as _prom
        from psana.psexp.prometheus_manager import PrometheusManager
        _reg = PrometheusManager.registry
        # psana pushes from every rank every 5 s with no timeout and no error handling. The
        # gateway serves about 50 pushes/s when clean, so past ~250 ranks the pushes queue up,
        # the threads block and nothing reaches Grafana. Stretch the interval with the rank
        # count to stay near 20 pushes/s (5 s up to 100 ranks, 20 s at 400).
        _prom.PUSH_INTERVAL_SECS = max(5, size // 20)
        if rank == 0:
            vprint(1, f'Prometheus push interval {_prom.PUSH_INTERVAL_SECS} s for {size} ranks')
        GAUGES = {
            'rate':   Gauge('tmo_bd_events_per_s', 'events built per second on this worker rank', registry=_reg),
            'build':  Gauge('tmo_bd_build_ms',     'mean ms per event waiting for the next event', registry=_reg),
            'loop':   Gauge('tmo_bd_loop_ms',      'mean ms per event in the analyzers', registry=_reg),
            'send':   Gauge('tmo_bd_send_ms',      'mean ms per event inside smd.event (send to the SRV writers)', registry=_reg),
            'ana':    Gauge('tmo_ana_ms', 'mean ms per event per analyzer, cumulative', ['analyzer', 'stage'], registry=_reg),
            # output shape, for sizing the writers: sampled on one event per window
            'sent':     Gauge('tmo_bd_sent_per_s', 'events sent to the SRV writers per second on this worker rank', registry=_reg),
            'bytes':    Gauge('tmo_out_bytes_per_event', 'bytes one event sends to the writers (in memory, before hdf5), sampled', ['kind'], registry=_reg),
            'datasets': Gauge('tmo_out_datasets_per_event', 'datasets one event sends to the writers, sampled', ['kind'], registry=_reg),
            # job layout as labels, value always 1; identical on every rank
            'info':     Gauge('tmo_job_info', 'job layout, value is always 1',
                              ['config', 'code_version', 'psana', 'nodes', 'ranks_per_node', 'eb', 'srv', 'batch_size'], registry=_reg),
        }
        GAUGES['info'].labels(
            config=os.path.splitext(os.path.basename(ARGS.config))[0], code_version=code_version(), psana=psana_release,
            nodes=len(hosts), ranks_per_node=size // len(hosts),
            eb=os.environ.get('PS_EB_NODES', ''), srv=os.environ.get('PS_SRV_NODES', ''), batch_size=batch_size,
        ).set(1)
        vprint(1, f'rank {rank}: tmo_* gauges registered in the psana Prometheus registry')
    except Exception as _e:
        vprint(1, f'rank {rank}: Grafana gauges disabled ({_e})')

def publish_window(win, now, EP):
    '''Set the tmo_* gauges from one window's sums and start the next window at now.'''
    n  = max(win['n'], 1)
    dt = max(now - win['t0'], 1e-6)
    GAUGES['rate'].set(win['n'] / dt)
    GAUGES['build'].set(win['build'] / n)
    GAUGES['loop'].set(win['loop'] / n)
    GAUGES['send'].set(win['send'] / n)
    GAUGES['sent'].set(win['sent'] / dt)
    if win['size'] is not None:
        for kind, (nbytes, ndatasets) in win['size'].items():
            GAUGES['bytes'].labels(kind=kind).set(nbytes)
            GAUGES['datasets'].labels(kind=kind).set(ndatasets)
    for ana in EP.analyzers:
        for stage in ('read', 'analyze'):
            GAUGES['ana'].labels(analyzer=ana.cnfg['key'], stage=stage).set(ana._timing_stats(stage)[0] or 0.0)
    win.update(n=0, sent=0, size=None, build=0.0, loop=0.0, send=0.0, t0=now)


event_build     = 0
loop_first_wall = None
loop_last_wall  = None

for run in ds.runs():

    if not run.detinfo:
        vprint(2, f'rank {rank} skipping run with no detectors')
        continue  # helper rank or transitional run with no detectors

    vprint(1, f'rank {rank} entered runs loop, {len(run.detinfo)} detectors')
    EP = epd.EventProcessor(run, job_config.dets)

    event_build              = 0
    event_building_timing_sum = 0.0
    event_build_tic          = time.time()
    events_since_callback    = 0
    callback_N = 0
    loop_first_wall = None   # wall clock at this rank's first and last event, for the delivered rate
    loop_last_wall  = None
    # gauge window: sums over the last SNAPSHOT_INTERVAL_S of events, plus one sampled output size
    win = {'n': 0, 'sent': 0, 'size': None, 'build': 0.0, 'loop': 0.0, 'send': 0.0, 't0': time.time()}

    for nevt, evt in enumerate(run.events()):
        evt_building_timing = (time.time() - event_build_tic)*1_000
        event_building_timing_sum += (evt_building_timing) 
        event_build += 1
        loop_last_wall = time.time()
        if loop_first_wall is None:
            loop_first_wall = loop_last_wall

        # Analysis
        loop_tic = time.time()
        evt_data = EP.evt_loop(evt)
        loop_timing = (time.time()-loop_tic) * 1_000
        win['n'] += 1; win['build'] += evt_building_timing; win['loop'] += loop_timing

        # Damage Handling
        if evt_data is None:
            vprint(3, f'rank {rank} EVT {nevt}: damage detected, skipping')
            event_build_tic       = time.time()
            events_since_callback += 1
            continue

        vprint(3, f'rank {rank} EVT {nevt}: processed in {loop_timing:.3f} ms')

        # Shared-memory processing
        if is_shmem:

            if rank == size-1 and (time.time() - last_snapshot_time) > SNAPSHOT_INTERVAL_S:
                print_timing_snapshot(EP, event_build, event_building_timing_sum)
                last_snapshot_time = time.time()
        
            events_since_callback += 1
            if events_since_callback >= events_per_callback:
                evt_data.update(EP.bin_data())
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
            evt_data['callback_N'] = callback_N
            vprint(2, f'rank {rank} CB {callback_N}: sending {len(evt_data)} keys')
            if GAUGES is not None and win['size'] is None:
                win['size'] = out_size(evt_data)      # first sent event of the window, before it goes
            smd.event(evt, **evt_data)
            win['send'] += (time.time() - evt_data['walltime']) * 1_000
            win['sent'] += 1
            vprint(3, f'rank {rank} CB {callback_N}: sent, transit time {(time.time()-evt_data["walltime"])*1_000:.3f} ms')
            callback_N+=1

        event_build_tic = time.time()

        # publish the window to Grafana
        if GAUGES is not None and (event_build_tic - win['t0']) >= SNAPSHOT_INTERVAL_S:
            publish_window(win, event_build_tic, EP)

    # flush the last, partial window so a short job still reports its output shape
    if GAUGES is not None and win['n'] > 0:
        publish_window(win, time.time(), EP)

    # one line per worker rank; aggregate over the log for the delivered rate:
    # events = sum(n_events), wall = max(last) - min(first)
    if loop_first_wall is not None:
        print(f'LOOPWALL rank={rank} host={gethostname()} n_events={event_build} '
              f'first={loop_first_wall:.3f} last={loop_last_wall:.3f}', flush=True)

# ----- timing summary ------------------------------------------------------

    if smd.summary:
        vprint(1, f'rank {rank} gathering summary data')
        printed = print_timing_snapshot(
            EP, event_build, event_building_timing_sum,
            smd_sum=True, smd=smd
        )
        if not printed:
            vprint(2, f'rank {rank} not receiving summary data')

        #Write config files
        with open(gen_cnfg.__file__, 'r') as f:
            gen_cnfg_txt = f.read()
        with open(job_config.__file__, 'r') as f:
            job_config_txt = f.read()

        summary_info = {
            'code_version': np.array(code_version().encode('utf-8'), dtype='S'),
            'gen_cnfg': np.array(gen_cnfg_txt.encode('utf-8'), dtype='S'),
            'job_cnfg': np.array(job_config_txt.encode('utf-8'), dtype='S')
        }

        smd.save_summary(summary_info)

smd.done()

# ----- delivered rate ------------------------------------------------------
# Every rank reports here, so this is the whole job in one place: events the
# workers built, the wall from the first event anywhere to the last anywhere
# (the delivered rate, including every wait), the per rank sum (capacity,
# immune to rank skew), and the last storage read rates psana sampled on the
# index reader and the event builders. A run on the cold storage tier shows
# there as tens of MB/s, and above as a large event building time per event.

def _last_gauge(name):
    try:
        from psana.psexp.prometheus_manager import PrometheusManager
        g = PrometheusManager.registry._names_to_collectors.get(name)
        return g._value.get() if g is not None else None
    except Exception:
        return None

def _pusher_alive():
    '''Whether psana's Prometheus push thread is still running on this rank (None if monitoring is off).
    The push loop has no error handling, so a failed push kills it silently.'''
    try:
        from psana.psexp import prometheus_manager as _pm
        return _pm._pusher_thread.is_alive() if _pm._pusher_thread is not None else None
    except Exception:
        return None

report = MPI.COMM_WORLD.gather({
    'host': gethostname(), 'n': event_build, 'first': loop_first_wall, 'last': loop_last_wall,
    'smd0_read': _last_gauge('psana_smd0_read'), 'bd_read': _last_gauge('psana_bd_read'),
    'pusher': _pusher_alive(),
}, root=0)

if rank == 0:
    workers = [r for r in report if r['first'] is not None and r['n'] > 0 and r['last'] > r['first']]
    if workers:
        n     = sum(r['n'] for r in workers)
        first = sorted(r['first'] for r in workers)
        last  = sorted(r['last'] for r in workers)
        wall  = last[-1] - first[0]
        per   = sorted(r['n'] / (r['last'] - r['first']) for r in workers)
        reads = [r['bd_read'] for r in report if r['bd_read']]
        smd0  = [r['smd0_read'] for r in report if r['smd0_read']]
        lines = ['', '=' * 80, '  Delivered rate — whole job',
                 f'  worker ranks that built events: {len(workers)} on {len(set(r["host"] for r in workers))} host(s)',
                 f'  events built: {n}',
                 f'  loop wall (first event anywhere to last anywhere): {wall:.1f} s  ->  delivered {n / wall / 1000:.1f} kHz',
                 f'  per rank: median {per[len(per) // 2]:.0f} Hz  min {per[0]:.0f}  max {per[-1]:.0f}  ->  sum {sum(per) / 1000:.1f} kHz',
                 f'  rank start spread: {first[-1] - first[0]:.1f} s   rank end spread: {last[-1] - last[0]:.1f} s']
        if smd0 or reads:
            lines.append('  storage, last psana sample: '
                         + (f'index reader {smd0[0]:.0f} MB/s' if smd0 else 'index reader n/a')
                         + (f', event builders {min(reads):.0f}-{max(reads):.0f} MB/s' if reads else ''))
        pushers = [r['pusher'] for r in report if r['pusher'] is not None]
        if pushers:
            lines.append(f'  Grafana push threads alive at the end: {sum(pushers)} of {len(pushers)} ranks')
        lines += ['=' * 80, '']
        print('\n'.join(lines), flush=True)

# Remove this job's groups from the push gateway once Prometheus has had time to scrape the
# final values (its history keeps them). psana never deletes groups, every push is checked
# against everything stored, and a few thousand stale groups slow the gateway from 20 ms to
# 250 ms per push, which is what makes large jobs vanish from Grafana.
if rank == 0 and GAUGES is not None and not is_shmem:
    try:
        from prometheus_client import delete_from_gateway
        from psana.psexp.prometheus_manager import PUSH_GATEWAY, my_auth_handler, get_prom_manager
        _job = get_prom_manager().job
        time.sleep(PROM_SCRAPE_GRACE_S)
        for r in range(size):
            delete_from_gateway(PUSH_GATEWAY, job=_job, grouping_key={'rank': r}, handler=my_auth_handler)
        vprint(1, f'removed {size} gateway groups for job {_job} after a {PROM_SCRAPE_GRACE_S} s grace period')
    except Exception as _e:
        vprint(1, f'gateway cleanup skipped ({_e})')
