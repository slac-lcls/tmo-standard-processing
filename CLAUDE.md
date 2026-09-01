# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Unified repository for TMO (Time-resolved atomic, Molecular, and Optical science) data processing at SLAC's LCLS instrument. Two components live here:

- **tmo_preproc** -- Preprocessing/tabulation of experimental data (batch jobs on XTC files). Importable Python package: `launchers/` (runnable mains + the Slurm `submit.sh`), `configs/`, `tests/`, `docs/`, plus library modules (`event_processor.py`, `event_handler.py`) at the package root.
- **tmo-utils** -- Shared analysis libraries (ATMAnalyzer, OutProdStreamer, time-to-energy converters), imported as `tmo_utils`.

The standalone real-time shared-memory tree (`tmo-shmem/`, with `online_analysis.py` and per-endstation `dream/ mbes/ mrco/` directories) was removed in `3a82c7b`, but the capability was absorbed into the unified tab launcher: `tmo_preproc/launchers/tab.py` handles `mode = 'shmem'` from the job config and, on drp hosts, opens `psana.DataSource(shmem="tmo_meb1")` directly (see "tab.py modes" below). Treat references to the old `tmo-shmem/` tree itself in older docs and commit messages as historical.

A `tmo_utils` symlink at the repo root points to `tmo-utils/` for Python imports. Both `tmo_preproc` and `tmo_utils` resolve when the **repo root is on `PYTHONPATH`** (the package is not pip-installed; `submit.sh` exports `PYTHONPATH` before `mpirun`).

## Repository Structure

```
tmo-standard-processing/
├── tmo_preproc/               # Preprocessing package (importable: `import tmo_preproc`)
│   ├── __init__.py
│   ├── event_processor.py     # Per-event extraction/preprocessing (library module)
│   ├── event_handler.py       # psmon accumulation + plotting (library module)
│   ├── launchers/             # Runnable mains + the Slurm launcher
│   │   ├── op.py              # Outer-product accumulation
│   │   ├── tab.py             # Tabulation / preprocessing
│   │   ├── op_memory_check.py
│   │   ├── submit.sh          # sbatch wrapper, -m op|tab
│   │   └── setup_hosts_openmpi.sh
│   ├── configs/               # Python config modules (+ arp_configs/)
│   ├── tests/                 # Check scripts, run as modules
│   └── docs/                  # Analysis notes
├── tmo-utils/                 # Shared library
│   ├── tmo_analyzers.py       # ATMAnalyzer, FZPAnalyzer
│   ├── tmo_ana_tools.py       # FZP analysis, peak detection, hit finding
│   ├── utils.py               # DAQ detector checking, waveform utilities
│   ├── src/outprod.py         # OutProdStreamer
│   ├── *_t2e.py               # Time-to-energy conversion (mbes, mrco)
│   └── unittests/
└── tmo_utils -> tmo-utils     # Symlink for Python imports
```

## Running Analysis

Everything runs as a **package module** (`python -m tmo_preproc.launchers.<name>`) with the repo root on `PYTHONPATH`.

```bash
# Batch submission (SLAC Slurm) -- the normal path.
# -m selects op or tab; the launcher handles PYTHONPATH, venv, and log dirs.
tmo_preproc/launchers/submit.sh -m tab -e <experiment> -r <run> -c <config>
tmo_preproc/launchers/submit.sh -m op  -e <experiment> -r <run> -c <config>

# Optional submit.sh flags: -R True (onshift reservation), -l True (live/ffb data),
#                           -n <nodes>, -t <tasks-per-node>

# Direct MPI run from the repo root (no sbatch)
PYTHONPATH=$PWD mpirun -n <N> python -m tmo_preproc.launchers.tab -r <run> -e <experiment> -c <config>
PYTHONPATH=$PWD mpirun -n <N> python -m tmo_preproc.launchers.op  -r <run> -e <experiment> -c <config>
```

`submit.sh` computes the repo root from `BASH_SOURCE` (two levels up), exports `PYTHONPATH=${REPO_ROOT}`, sources the shared env (`/sdf/group/lcls/ds/tools/tmo/setup_env.sh`) and runs the venv interpreter so every rank uses the same Python regardless of the submitting user's home env. To run a development clone instead of the shared copy, prepend it to `PYTHONPATH`; `op.py` and `tab.py` each print their own `__file__` at startup so the job log records which code actually ran.

### tab.py modes

`tab.py` selects its data source and output from the config module's `mode` attribute plus the `-l` flag:

- **tab (default)** -- batch tabulation of XTC files into an h5 under `/sdf/data/lcls/ds/tmo/<exp>/scratch/preproc/`. With `-l True`, psana reads live from the FFB servers (`DataSource(..., live=True)`) while a run is still being taken.
- **shmem** (`mode = 'shmem'` in the config, e.g. `configs/preproc_tab_accum_test.py`) -- real-time monitoring, absorbed from the old `tmo-shmem/` tree: no h5 output; a server rank constructs `event_handler.EventHandler` and events stream to psmon callbacks. On drp hosts (hostname `drp*`) the data source is `psana.DataSource(shmem="tmo_meb1")`; on other hosts the same config replays a recorded run through the same callback path.

## Running Tests

```bash
# OutProdStreamer unit tests (single process or MPI)
python tmo-utils/unittests/test_op.py
mpirun -n 4 python tmo-utils/unittests/test_op.py

# FZP processing tests
python tmo-utils/unittests/test_fzpproc.py
bash tmo-utils/unittests/test_fzpproc.sh

# Preproc check scripts (run as modules from the repo root)
PYTHONPATH=$PWD python3 -m tmo_preproc.tests.keymap_parser
PYTHONPATH=$PWD python3 -m tmo_preproc.tests.arg_parser_checking
```

## Key Architectural Patterns

### MPI Initialization at Module Level

The launchers initialize MPI globally before main (`comm = MPI.COMM_WORLD`). Rank 0 handles I/O, printing, and result aggregation; worker ranks process event chunks. There is no explicit master/worker abstraction -- just rank-based conditionals (`if rank == 0`).

### Import Pattern

`tmo_preproc` is a package: it uses absolute package imports and no `sys.path` manipulation. The repo root is supplied via `PYTHONPATH` (set by `submit.sh`), which makes both `tmo_preproc` and `tmo_utils` importable.

```python
# Inside tmo_preproc launchers / library modules / configs:
from tmo_preproc import event_processor as epd
from tmo_preproc.configs.config_utils import common_config_arguments, load_job_config
from tmo_utils.tmo_analyzers import ATMAnalyzer
```

A strict CI lint (`tmo_preproc/.github/workflows/check_disallowed_patterns.sh`) bans `breakpoint()`, `sys.path.append(<variable>)`, and `sys.path.append('/sdf/home/...')`; keep tmo_preproc free of path hacking.

### Three-Layer Configuration

- **Layer 1** (`configs/general_config.py`): Global parameters (ATM/HSD settings, PS_SRV_NODES)
- **Layer 2** (e.g., `configs/op_mrco.py`): Experiment-specific detector lists, bin edges, scan variables
- **Layer 3** (runtime): Per-run modifications inside the layer-2 config module

Config modules are loaded dynamically via `load_job_config()` in `tmo_preproc/configs/config_utils.py`, which resolves the `-c` flag in two forms:

- **name form** (default): a bare suffix like `-c mrco` maps to an in-package module such as `tmo_preproc.configs.op_mrco_config` via `find_job_config_location()` / `gen_cnfg_name()`.
- **path form**: a value ending in `.py` or containing a path separator is loaded straight from disk via `importlib.util.spec_from_file_location`, decoupling config *location* from code *location* -- run the shared code against a config in scratch or a home directory. A path-loaded config can still import the in-package helpers, since those resolve through `PYTHONPATH`.

Configs remain Python modules (YAML is a planned follow-up, see issue #35; a proposed `configs/` subdivision is issue #69).

`common_config_arguments()` in `config_utils.py` provides a shared argparse builder for the `tab.py` and `op.py` launchers -- standardizing CLI as `-r RUN -e EXPERIMENT -c CONFIG`.

### Detector Validation and Readout

Detectors are specified as tuples: `('detector_name', 'data_format', 'attribute')` in `det_call_dict`. Before event processing:
1. `DAQ_detector_checking()` or `build_det_rollcall()` validates detector names against psana's DAQ config
2. `det_evt_readout()` fetches data for each detector per event

These functions live in `tmo_utils/utils.py`.

### OutProdStreamer (tmo-utils/src/outprod.py)

Streaming outer product accumulator using PyTorch tensors. Key concepts:
- `run_chunk()` accumulates outer products in configurable chunk sizes (default 10 shots) per MPI rank before cross-rank reduction
- `regnames` list defines what gets computed (e.g., `['A', 'AtA', 'B', 'AtB', 'cAtB']`) -- parsed by `parse_1var`/`parse_2var`/`parse_3var`
- Supports `NoMPIWorld` for non-MPI usage and optional GPU acceleration via CUDA
- `keymap` maps detector names to single-letter register names (e.g., `{'fzp': 'A', 'gmd': 'I'}`)

### Analyzer Classes (tmo-utils/tmo_analyzers.py)

`ATMAnalyzer` and `FZPAnalyzer` are mostly stateless transforms -- they only maintain calibration state (background rolling average, noise profile), no MPI awareness. `ATMAnalyzer.is_background()` classifies IR-only shots via event codes. Each analyzer exposes a `get_axes()` method that `event_processor` calls to build output axes.

## Key Dependencies

- **psana**: LCLS data access framework (not pip-installable, SLAC environment only)
- **mpi4py**: MPI for distributed processing
- **PyTorch**: Tensor operations in OutProdStreamer
- **NumPy/SciPy**: Core scientific computing
- **psmon**: Real-time monitoring and visualization

## SLAC Environment

- Runs on SLAC psana nodes against XTC files; submitted through Slurm (`partition=milano`)
- Shared env / interpreter: `/sdf/group/lcls/ds/tools/tmo/setup_env.sh`, `/sdf/group/lcls/ds/tools/tmo/venv/bin/python`
- Calibration files at `/sdf/home/i/isele/shared/calibration/`
- Output written to `/sdf/data/lcls/ds/tmo/{exp}/scratch/{op,tab}/`, logs under `.../scratch/{op,tab}/logs`
