![logo](tmo-utils/logos/SLAC-lab-hires.png)

# TMO Standard Processing

Unified repository for TMO (Time-resolved atomic, Molecular, and Optical science) data processing at the [LCLS](https://lcls.slac.stanford.edu/) instrument, SLAC National Accelerator Laboratory.

- **tmo_preproc** — Preprocessing, tabulation, and outer-product accumulation of experimental data using psana. An importable Python package.
- **tmo-utils** — Shared analysis libraries (ATMAnalyzer, FZPAnalyzer, OutProdStreamer, time-to-energy converters), imported as `tmo_utils`.

> Real-time shared-memory monitoring is built into the tab launcher: with `mode = 'shmem'` in the job config, `tmo_preproc/launchers/tab.py` reads directly from the DAQ shared memory (`psana.DataSource(shmem="tmo_meb1")` on drp hosts) and streams events to psmon via `event_handler.EventHandler` instead of writing h5 files. Live mode (`-l`) is separate — it reads a run from the FFB servers.

## Repository Structure

```
tmo-standard-processing/
├── tmo_preproc/               # Preprocessing package (importable: `import tmo_preproc`)
│   ├── __init__.py
│   ├── event_processor.py     # Per-event extraction and preprocessing
│   ├── event_handler.py       # psmon accumulation and plotting
│   ├── launchers/             # Runnable mains + the Slurm launcher
│   │   ├── op.py              # Outer-product accumulation
│   │   ├── tab.py             # Tabulation / preprocessing
│   │   ├── op_memory_check.py
│   │   ├── submit.sh          # sbatch wrapper — `-m op` or `-m tab`
│   │   └── setup_hosts_openmpi.sh
│   ├── configs/               # Python config modules (+ arp_configs/)
│   ├── tests/                 # Check scripts, run as modules
│   ├── docs/                  # Analysis notes
│   └── notebooks/             # Exploratory scripts (dream, spook, etc.)
├── tmo-utils/                 # Shared utility library
│   ├── tmo_analyzers.py       # ATMAnalyzer, FZPAnalyzer
│   ├── tmo_ana_tools.py       # FZP analysis, peak detection, hit finding
│   ├── utils.py               # DAQ detector checking, waveform utilities
│   ├── src/outprod.py         # OutProdStreamer — streaming outer product accumulator
│   ├── *_t2e.py               # Time-to-energy conversion (mbes, mrco)
│   └── unittests/             # Test files
└── tmo_utils -> tmo-utils     # Symlink for Python imports
```

## Getting Started

### Prerequisites

This software runs on the SLAC computing infrastructure and depends on:

- **psana** — LCLS data access framework
- **mpi4py** — MPI for distributed processing
- **PyTorch** — Tensor operations in OutProdStreamer
- **NumPy / SciPy** — Core scientific computing
- **psmon** — Real-time monitoring and visualization

### Import Pattern

`tmo_preproc` is a package and is **not** pip-installed. Both it and `tmo_utils` resolve as long as the **repository root is on `PYTHONPATH`** — which `submit.sh` does for you. There is no `sys.path` manipulation anywhere in `tmo_preproc`:

```python
from tmo_preproc import event_processor as epd
from tmo_preproc.configs.config_utils import common_config_arguments, load_job_config
from tmo_utils.tmo_analyzers import ATMAnalyzer
```

A CI lint (`tmo_preproc/.github/workflows/check_disallowed_patterns.sh`) enforces this by rejecting `sys.path.append(<variable>)` and `sys.path.append('/sdf/home/...')`.

## Usage

Both applications are package modules under `tmo_preproc.launchers`, run as `python -m tmo_preproc.launchers.<name>`.

### Batch submission (the normal path)

`submit.sh` is a single launcher for both applications; `-m` picks which one:

```bash
# Tabulate single-shot 1D data into h5 files
tmo_preproc/launchers/submit.sh -m tab -e <experiment> -r <run> -c <config>

# Outer-product accumulation
tmo_preproc/launchers/submit.sh -m op  -e <experiment> -r <run> -c <config>
```

| Flag | Meaning | Default |
|---|---|---|
| `-m` | Application: `op` or `tab` | `op` |
| `-e` | Experiment (e.g. `tmo101633126`) | — |
| `-r` | Run number | — |
| `-c` | Config: a bare suffix (`mrco`) or a path to a `.py` file | `""` |
| `-R` | `True` to run on the `lcls:onshift` reservation | regular queue |
| `-l` | `True` for live mode (reads from the ffb servers) | `False` |
| `-n` | Number of nodes | `1` |
| `-t` | Tasks per node | `10` |

`submit.sh` derives the repository root from its own location, exports `PYTHONPATH`, sources the shared environment, runs the shared venv interpreter under `mpirun`, and creates the log directory under `/sdf/data/lcls/ds/tmo/<experiment>/scratch/<mode>/logs`.

### Direct MPI execution

Run from the repository root with the root on `PYTHONPATH`:

```bash
PYTHONPATH=$PWD mpirun -n <N> python -m tmo_preproc.launchers.tab -r <run> -e <experiment> -c <config>
PYTHONPATH=$PWD mpirun -n <N> python -m tmo_preproc.launchers.op  -r <run> -e <experiment> -c <config>
```

To run a development clone instead of the shared copy, prepend it to `PYTHONPATH`. `op.py` and `tab.py` each print their own `__file__` at startup, so the job log records exactly which code ran.

### Configuration

The `-c` flag accepts two forms:

```bash
# Name form — resolves to an in-package module, e.g. tmo_preproc/configs/op_mrco_config.py
-c mrco

# Path form — loads a config from anywhere on disk
-c /sdf/data/lcls/ds/tmo/<experiment>/scratch/my_config.py
```

The path form decouples where a config lives from where the code lives; a config loaded by path can still `from tmo_preproc.configs.config_utils import ...`, since that resolves via `PYTHONPATH`.

See the [tmo_preproc README](tmo_preproc/README.md) for details on outer-product accumulation, binning, and available applications.

### Tests

```bash
python tmo-utils/unittests/test_op.py
mpirun -n 4 python tmo-utils/unittests/test_op.py

PYTHONPATH=$PWD python3 -m tmo_preproc.tests.keymap_parser
PYTHONPATH=$PWD python3 -m tmo_preproc.tests.arg_parser_checking
```

### Performance expectations

Measured on milano (September 2026, see `tmo_preproc/docs/scaling_tests_2026.md`
for methodology and full tables). At the defaults — **1 node × 100 tasks**,
`batch_size=1000` — for a ~40 KB/event run:

| workload | expected rate |
|---|---|
| tab, MBES-style, scalar output | ~20 kHz |
| tab, with full traces/waveforms in the h5 | ~15 kHz |
| tab, MRCO-style (16-tof FEX-padded) | ~10 kHz |
| op covariance accumulation | keeps up with tab |

Do **not** request multiple nodes: multi-node MPI jobs cap at ~12 kHz total on
this fabric regardless of size. To work through a backlog, submit several
independent single-node jobs instead — they scale linearly.

## SLAC National Accelerator Laboratory

The SLAC National Accelerator Laboratory is operated by Stanford University for the US Department of Energy.
[DOE/Stanford Contract](https://legal.slac.stanford.edu/sites/default/files/Conformed%20Prime%20Contract%20DE-AC02-76SF00515%20as%20of%202022.10.01.pdf)

## License

We are beginning with the BSD-2 license but this is an open discussion between code authors, SLAC management, and DOE program managers along the funding line for the project.
