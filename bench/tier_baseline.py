"""Raw-psana baseline for the tmo_preproc scaling tests (SCALING_TEST_PLAN.md).

Tiers:
  0  bare event build          -- touch only the event object
  1  + detector fetch          -- call raw getters for the preset detector set, discard
  2  + SmallData plumbing      -- tier 1 plus smd.event() with one trivial scalar

Cold-read discipline: each repetition measures a disjoint per-rank event window
(--window K skips K * per-rank-quota events on every worker before timing starts),
so the measured bigdata bytes were never read by an earlier rep. Skip time is
excluded from the measurement and reported separately.

Run under mpirun; appends one CSV row (rank 0) per invocation.
"""
import argparse
import os
import sys
import time
from socket import gethostname

parser = argparse.ArgumentParser()
parser.add_argument('--tier', type=int, required=True, choices=[0, 1, 2])
parser.add_argument('--exp', required=True)
parser.add_argument('--run', type=int, required=True)
parser.add_argument('--window', type=int, default=0,
                    help='repetition index; window K measures per-rank events [K*quota, (K+1)*quota)')
parser.add_argument('--events', type=int, default=100_000,
                    help='target GLOBAL event count per measurement')
parser.add_argument('--preset', default='mbes24',
                    help='detector preset for tier>=1')
parser.add_argument('--eb-nodes', type=int, default=None)
parser.add_argument('--srv-nodes', type=int, default=1)
parser.add_argument('--batch-size', type=int, default=1000,
                    help='smalldata batch_size (tier 2 only)')
parser.add_argument('--csv', required=True, help='results CSV to append to')
ARGS = parser.parse_args()

# env knobs must be set before DataSource creation
if ARGS.eb_nodes is not None:
    os.environ['PS_EB_NODES'] = str(ARGS.eb_nodes)
if ARGS.tier == 2:
    os.environ['PS_SRV_NODES'] = str(ARGS.srv_nodes)

import numpy as np      # noqa: E402
from mpi4py import MPI  # noqa: E402
import psana            # noqa: E402

comm = MPI.COMM_WORLD
rank = comm.Get_rank()
size = comm.Get_size()

# (detector, attr_path) pairs fetched per event at tier >= 1
PRESETS = {
    'mbes24': [
        ('mbes_hsd', 'waveforms'),
        ('itof_hsd', 'waveforms'),
        ('tmo_fzppiranha', 'raw'),
        ('tmo_atmpiranha', 'raw'),
        ('gmd', 'milliJoulesPerPulse'),
        ('xgmd', 'milliJoulesPerPulse'),
        ('timing', 'eventcodes'),
    ],
    # matched to the L4 tab ladder's fetch list (padded, no itof) so the
    # tier-1 rate is a valid ceiling for the full-pipeline comparison
    'mbes24_l4': [
        ('mbes_hsd', 'padded'),
        ('tmo_fzppiranha', 'raw'),
        ('tmo_atmpiranha', 'raw'),
        ('gmd', 'milliJoulesPerPulse'),
        ('xgmd', 'milliJoulesPerPulse'),
        ('timing', 'eventcodes'),
    ],
    # r231 with sparse FEX peaks instead of padded reconstruction (10x cheaper
    # per serial probe: 0.16 vs 1.64 ms/event) — the optimization ceiling
    'mrco25_peaks': [
        ('mrco_hsd', 'peaks'),
        ('fzp_piranha', 'raw'),
        ('atm_piranha_ip1', 'raw'),
        ('gmd', 'milliJoulesPerPulse'),
        ('xgmd', 'milliJoulesPerPulse'),
        ('timing', 'eventcodes'),
    ],
    # tmo101204825 r231: production MRCO reads FEX-padded hsd (16 tofs)
    'mrco25': [
        ('mrco_hsd', 'padded'),
        ('fzp_piranha', 'raw'),
        ('atm_piranha_ip1', 'raw'),
        ('gmd', 'milliJoulesPerPulse'),
        ('xgmd', 'milliJoulesPerPulse'),
        ('timing', 'eventcodes'),
    ],
}


def read_io_bytes():
    """Actual bytes this process pulled from storage (page-cache misses)."""
    try:
        with open('/proc/self/io') as f:
            for line in f:
                if line.startswith('read_bytes:'):
                    return int(line.split()[1])
    except OSError:
        pass
    return 0


def nbytes_of(x):
    if x is None:
        return 0
    if hasattr(x, 'nbytes'):
        return x.nbytes
    if isinstance(x, dict):
        return sum(nbytes_of(v) for v in x.values())
    return 8


# global cap bounds the post-quota drain; later windows pay an event-build-speed
# skip through earlier windows (excluded from the timed measurement)
ds_kwargs = dict(exp=ARGS.exp, run=ARGS.run,
                 max_events=(ARGS.window + 1) * ARGS.events + 5000)
t_ds0 = time.time()
ds = psana.DataSource(**ds_kwargs)

smd = None
if ARGS.tier == 2:
    outfn = os.path.join(os.path.dirname(ARGS.csv),
                         f'tier2_{ARGS.exp}_r{ARGS.run}_n{size}_w{ARGS.window}.h5')
    smd = ds.smalldata(filename=outfn, batch_size=ARGS.batch_size)

t_start_local = None      # wall time of first measured event on this rank
t_end_local = None        # wall time of last measured event on this rank
n_measured = 0
n_skipped = 0
bytes_fetched = 0
io_start_local = None
t_first_evt = None        # first event of any kind (startup boundary)
is_worker = 0

for run in ds.runs():
    if not run.detinfo:
        continue
    is_worker = 1

    dets = []
    if ARGS.tier >= 1:
        for name, attr in PRESETS[ARGS.preset]:
            try:
                d = run.Detector(name)
                getter = getattr(d.raw, attr)
                if attr == 'eventcodes' and hasattr(d.raw, '_info'):
                    # match the pipeline's vectorized bypass of psana's
                    # per-event Python bit-unpack (~1 ms/event otherwise)
                    def getter(evt, _raw=d.raw):
                        info = _raw._info(evt)
                        if info is None:
                            return None
                        seq = np.asarray(info.sequenceValues, dtype=np.uint16)[:18]
                        return ((seq[:, None] >> np.arange(16, dtype=np.uint16)) & 1).ravel()
                dets.append((name, getter))
            except Exception as e:
                if rank == 1:
                    print(f'preset detector {name}.{attr} unavailable: {e}', flush=True)

    # per-rank quota; worker count isn't knowable before the run starts, so
    # size the quota from total ranks (overcounts helpers -> quota is an
    # upper bound per rank; the global measured count is reported exactly).
    quota = max(1, ARGS.events // max(1, size - 1))
    skip_target = ARGS.window * quota

    for nevt, evt in enumerate(run.events()):
        if t_first_evt is None:
            t_first_evt = time.time()
        if nevt < skip_target:
            n_skipped += 1
            continue
        if n_measured >= quota:
            # quota met: keep draining cheaply so shutdown is clean
            continue
        if t_start_local is None:
            t_start_local = time.time()
            io_start_local = read_io_bytes()
        if ARGS.tier >= 1:
            for _name, getter in dets:
                try:
                    bytes_fetched += nbytes_of(getter(evt))
                except Exception:
                    pass
        if ARGS.tier == 2:
            smd.event(evt, bench_scalar=float(n_measured))
        n_measured += 1
        t_end_local = time.time()

if smd is not None:
    smd.done()

# ---- aggregate ------------------------------------------------------------
big = 1e30
t_start = comm.reduce(t_start_local if t_start_local else big, op=MPI.MIN, root=0)
t_end = comm.reduce(t_end_local if t_end_local else 0.0, op=MPI.MAX, root=0)
tot_meas = comm.reduce(n_measured, op=MPI.SUM, root=0)
tot_skip = comm.reduce(n_skipped, op=MPI.SUM, root=0)
tot_bytes = comm.reduce(bytes_fetched, op=MPI.SUM, root=0)
io_delta_local = (read_io_bytes() - io_start_local) if io_start_local is not None else 0
tot_disk = comm.reduce(io_delta_local, op=MPI.SUM, root=0)
# skew-immune throughput: sum of per-rank rates over each rank's own active
# span (deep skips desynchronize ranks, inflating the global min/max wall)
rate_local = (n_measured / max(t_end_local - t_start_local, 1e-9)
              if t_start_local is not None and n_measured > 1 else 0.0)
rate_sum = comm.reduce(rate_local, op=MPI.SUM, root=0)
n_workers = comm.reduce(is_worker, op=MPI.SUM, root=0)
startup_local = (t_first_evt - t_ds0) if t_first_evt else big
startup_min = comm.reduce(startup_local, op=MPI.MIN, root=0)
hosts = comm.gather(gethostname(), root=0)

if rank == 0:
    wall = max(t_end - t_start, 1e-9) if t_start < big else float('nan')
    startup = startup_min if startup_min < big else float('nan')
    rate = tot_meas / wall
    gbps = tot_bytes / wall / 1e9
    release = os.path.realpath(psana.__file__).split('/rel/')[-1].split('/')[0]
    hostset = ','.join(sorted(set(hosts)))
    row = (f'{os.environ.get("SLURM_JOB_ID", "-")},{ARGS.tier},{ARGS.exp},{ARGS.run},'
           f'{os.environ.get("SLURM_JOB_NUM_NODES", "-")},{size},{n_workers},'
           f'{os.environ.get("PS_EB_NODES", "-")},{os.environ.get("PS_SRV_NODES", "-")},'
           f'{ARGS.batch_size if ARGS.tier == 2 else "-"},{ARGS.window},{ARGS.events},'
           f'{tot_meas},{tot_skip},{wall:.3f},{rate:.1f},{gbps:.3f},{startup:.2f},'
           f'{release},{hostset},{tot_disk / wall / 1e9:.3f},{rate_sum:.1f}')
    header = ('jobid,tier,exp,run,nodes,ranks,workers,eb_nodes,srv_nodes,batch_size,'
              'window,events_target,events_measured,events_skipped,wall_s,rate_hz,'
              'read_gb_s,startup_s,psana_release,hosts,disk_gb_s,rate_sum_hz')
    new = not os.path.exists(ARGS.csv)
    with open(ARGS.csv, 'a') as f:
        if new:
            f.write(header + '\n')
        f.write(row + '\n')
    print('RESULT ' + row, flush=True)
