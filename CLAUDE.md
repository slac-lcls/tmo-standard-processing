# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Unified repository for TMO (Time-resolved Molecular Orbital) data processing at SLAC's LCLS instrument. Combines three sub-repos:

- **tmo_preproc** -- Preprocessing/tabulation of experimental data (batch jobs on XTC files). Importable Python package: `launchers/` (runnable mains + their Slurm `.sh` launchers), `configs/`, `tests/`, `docs/`, plus library modules (`event_processor.py`, `event_handler.py`) at the package root.
- **tmo-shmem** -- Real-time shared-memory analysis with MPI
- **tmo-utils** -- Shared analysis libraries (ATMAnalyzer, OutProdStreamer, time-to-energy converters)

A `tmo_utils` symlink at the repo root points to `tmo-utils/` for Python imports. Both `tmo_preproc` and `tmo_utils` resolve when the **repo root is on `PYTHONPATH`** (the package is not pip-installed; launchers export `PYTHONPATH` before `mpirun`).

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

## Running Analysis

Run from the repo root with the repo root on `PYTHONPATH`. tmo_preproc launchers are package modules, launched with `python -m`:

```bash
# Shared memory (tmo-shmem) -- online analysis with MPI
mpirun -n <N> python <experiment>/online_analysis.py

# Preprocessing (tmo_preproc) -- batch via shell launchers, or direct as a module
tmo_preproc/launchers/tab.sh -r <run_number> -e <experiment> -c <config_suffix>
PYTHONPATH=$PWD mpirun -n <N> python -m tmo_preproc.launchers.tab -r <run_number> -e <experiment> -c <config_suffix>

# Outer product accumulation
PYTHONPATH=$PWD mpirun -n <N> python -m tmo_preproc.launchers.op -r <run_number> -e <experiment> -c <config_suffix>
```

Shell launchers (`tmo_preproc/launchers/*.sh`) wrap `sbatch --wrap="export PYTHONPATH=...; mpirun python -m tmo_preproc.launchers.<name> ..."` for SLAC's Slurm batch system. They compute the repo root from `BASH_SOURCE` (two levels up), export `PYTHONPATH`, parse bash flags (`-e`, `-r`, `-c`, `-n`, `-t`), and remap to Python argparse flags. To run a development clone instead of an installed copy, prepend it to `PYTHONPATH`; each launcher prints its own `__file__` at startup so the job log records which code ran.

## Key Architectural Patterns

### MPI Initialization at Module Level

Both tmo_preproc and tmo-shmem initialize MPI globally before main (`comm = MPI.COMM_WORLD`). Rank 0 handles I/O, printing, and result aggregation; worker ranks process event chunks. There is no explicit master/worker abstraction -- just rank-based conditionals (`if rank == 0`).

### Import Pattern

**tmo_preproc** is a package: it uses absolute package imports and no `sys.path` manipulation. The repo root is supplied via `PYTHONPATH` (set by the launchers), which makes both `tmo_preproc` and `tmo_utils` importable.

```python
# Inside tmo_preproc launchers / library modules:
from tmo_preproc import event_processor as epd
from tmo_preproc.configs.config_utils import common_config_arguments
from tmo_utils.tmo_analyzers import ATMAnalyzer
```

A strict CI lint (`tmo_preproc/.github/workflows/check_disallowed_patterns.sh`) bans `sys.path.append(<variable>)` and `sys.path.append('/sdf/home/...')`; keep tmo_preproc free of path hacking.

**tmo-shmem** (not yet packaged) still bootstraps the repo root onto `sys.path`:

```python
# From tmo-shmem experiment dirs (two levels deep):
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))
from tmo_utils.tmo_analyzers import ATMAnalyzer
```

### Three-Layer Configuration

- **Layer 1** (`configs/general_config.py`): Global parameters (ATM/HSD settings, PS_SRV_NODES)
- **Layer 2** (e.g., `configs/op_mrco_config.py`): Experiment-specific detector lists, bin edges, scan variables
- **Layer 3** (runtime): Per-run modifications in online_analysis.py or config_analysis.py

Config modules are loaded dynamically via `load_job_config()` in `tmo_preproc/configs/config_utils.py`, which resolves the `-c` flag in two forms: a bare suffix (e.g., `-c streaking_msc`) maps to an in-package module like `tmo_preproc.configs.op_mrco_config_streaking_msc` (via `find_job_config_location()` / `gen_cnfg_name()`), while a value ending in `.py` or containing a path separator is loaded directly from disk (via `importlib.util.spec_from_file_location`), decoupling config *location* from code *location*. A path-loaded config can still import the in-package helpers through `PYTHONPATH`. Configs remain Python modules (YAML is a planned follow-up, see issue #35).

`common_config_arguments()` in `config_utils.py` provides a shared argparse builder for the `tab.py` and `op.py` launchers -- standardizing CLI as `-r RUN -e EXPERIMENT -c CONFIG`.

### Detector Validation and Readout

Detectors are specified as tuples: `('detector_name', 'data_format', 'attribute')` in `det_call_dict`. Before event processing:
1. `DAQ_detector_checking()` or `build_det_rollcall()` validates detector names against psana's DAQ config
2. `det_evt_readout()` fetches data for each detector per event

These functions live in `tmo_utils/utils.py` and are shared between tmo_preproc and tmo-shmem.

### tmo-shmem Experiment Structure

Each experiment (dream/, mbes/, mrco/) follows the same pattern:
- `online_analysis.py` -- MPI entry point, event loop, psana DataSource setup
- `event_processor.py` -- Per-event data extraction and preprocessing
- `event_handler.py` -- Stateful accumulation and psmon visualization (rolling averages, adaptive FZP averaging, deques for history)
- `config/` -- YAML configuration files

The `common/` directory provides shared architecture: ConfigLoader, AdaptiveDetectorManager, and base classes. New experiments should copy from `templates/`.

### OutProdStreamer (tmo-utils/src/outprod.py)

Streaming outer product accumulator using PyTorch tensors. Key concepts:
- `run_chunk()` accumulates outer products in configurable chunk sizes (default 10 shots) per MPI rank before cross-rank reduction
- `regnames` list defines what gets computed (e.g., `['A', 'AtA', 'B', 'AtB', 'cAtB']`) -- parsed by `parse_1var`/`parse_2var`/`parse_3var`
- Supports `NoMPIWorld` for non-MPI usage and optional GPU acceleration via CUDA
- `keymap` maps detector names to single-letter register names (e.g., `{'fzp': 'A', 'gmd': 'I'}`)

### Analyzer Classes (tmo-utils/tmo_analyzers.py)

`ATMAnalyzer` and `FZPAnalyzer` are mostly stateless transforms -- they only maintain calibration state (background rolling average, noise profile), no MPI awareness. `ATMAnalyzer.is_background()` classifies IR-only shots via event codes. These are reused across both preproc and shmem.

## Key Dependencies

- **psana**: LCLS data access framework (not pip-installable, SLAC environment only)
- **mpi4py**: MPI for distributed processing
- **PyTorch**: Tensor operations in OutProdStreamer
- **NumPy/SciPy**: Core scientific computing
- **psmon**: Real-time monitoring and visualization

## SLAC Environment

- Runs on SLAC computing nodes: drp-neh-cmp007 for shared memory, psana nodes for XTC files
- Calibration files at `/sdf/home/i/isele/shared/calibration/`
- Output typically written to `/sdf/data/lcls/ds/tmo/{exp}/scratch/`
