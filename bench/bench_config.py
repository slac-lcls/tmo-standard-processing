"""Benchmark overlay: run any production config with the benchmark knobs taken from the
environment, so one file serves a whole sweep and the production config is measured as it is.
tab.py sees an ordinary config module; nothing in the launchers knows this file exists.

  BENCH_BASE     production config to measure: a name under tmo_preproc.configs (tab_mrco,
                 bench.mbes_confirm), a fully dotted module, or a path to a .py file (required)
  BENCH_SRV      h5 writer ranks, PS_SRV_NODES                   (default: the base config's)
  BENCH_EB       event builder ranks, PS_EB_NODES                (default: the base config's)
  BENCH_MONITOR  1 = push psana and tmo_* gauges to the Prometheus push gateway  (default 0)
  BENCH_XTC_DIR  directory holding the run's xtc2 files and its smalldata/ index files,
                 for an assembled copy when the run is on the cold tier
                 (see tmo_preproc/docs/storage_tiers.md)        (default: psana's own lookup)
  BENCH_OUT_DIR  where the h5 goes, {exp} is the experiment  (default .../<exp>/scratch/bench)

The h5 is named after the Slurm job id, so concurrent jobs never clobber each other's part
files. Submit through submit.sh with the path form of -c:

  BENCH_BASE=tab_mrco BENCH_SRV=16 BENCH_EB=4 BENCH_MONITOR=1 \\
  tmo_preproc/launchers/submit.sh -m tab -e <exp> -r <run> -c bench/bench_config.py \\
      -n 4 -t 100 -A lcls:data -- --max_events 1000000
"""
import importlib
import importlib.util
import os


def _load_base(spec):
    if spec.endswith('.py') or os.sep in spec:
        s = importlib.util.spec_from_file_location('bench_base', spec)
        m = importlib.util.module_from_spec(s)
        s.loader.exec_module(m)
        return m
    try:                                   # a name under tmo_preproc.configs, dots allowed (bench.mbes_confirm)
        return importlib.import_module('tmo_preproc.configs.' + spec)
    except ModuleNotFoundError:
        return importlib.import_module(spec)   # a fully dotted module anywhere on PYTHONPATH


if 'BENCH_BASE' not in os.environ:
    raise RuntimeError('bench_config.py needs BENCH_BASE=<production config> in the environment')

_base = _load_base(os.environ['BENCH_BASE'])
globals().update({k: v for k, v in vars(_base).items() if not k.startswith('__')})

PS_SRV_NODES = int(os.environ.get('BENCH_SRV', globals().get('PS_SRV_NODES', 3)))
PS_EB_NODES  = int(os.environ.get('BENCH_EB',  globals().get('PS_EB_NODES',  3)))

PSDSKwargs = dict(globals().get('PSDSKwargs', {}))
PSDSKwargs['monitor'] = os.environ.get('BENCH_MONITOR', '0') == '1'
if os.environ.get('BENCH_XTC_DIR'):
    PSDSKwargs['dir'] = os.environ['BENCH_XTC_DIR']

output_dir = os.environ.get('BENCH_OUT_DIR', '/sdf/data/lcls/ds/tmo/{exp}/scratch/bench')
v = 'bench_' + os.environ.get('SLURM_JOB_ID', 'local')
