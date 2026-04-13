# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

This is a unified repository for TMO (Time-resolved Molecular Orbital) data processing at SLAC National Accelerator Laboratory. It combines three previously separate repos:

- **tmo-preproc**: Preprocessing and tabulation of experimental data using psana
- **tmo-shmem**: Real-time shared-memory analysis with MPI-based parallel processing
- **tmo-utils**: Shared analysis libraries (ATMAnalyzer, OutProdStreamer, time-to-energy converters, etc.)

## Repository Structure

```
tmo-standard-processing/
├── tmo-preproc/          # Preprocessing scripts and configs
│   ├── configs/          # Experiment and general configuration
│   ├── notebooks/        # Analysis notebooks (dream, spook, etc.)
│   └── *.py / *.sh       # Preprocessing scripts and launchers
├── tmo-shmem/            # Real-time shared memory analysis
│   ├── common/           # Shared analysis architecture (config loader, detector manager, etc.)
│   ├── dream/            # DREAM experiment analysis
│   ├── mbes/             # MBES experiment analysis
│   ├── mrco/             # MRCO experiment analysis
│   └── templates/        # Base templates for new experiments
├── tmo-utils/            # Shared utility library
│   ├── tmo_analyzers.py  # ATMAnalyzer, FZPAnalyzer, EventProcessor, AccumulateData
│   ├── tmo_ana_tools.py  # FZP analysis, peak detection, hit finding
│   ├── utils.py          # DAQ detector checking, waveform utilities
│   ├── atm_utils.py      # ATM utility functions, Gaussian fitting
│   ├── src/outprod.py    # OutProdStreamer - streaming outer product accumulator
│   ├── *_t2e.py          # Time-to-energy conversion (mbes, mrco)
│   └── unittests/        # Test files
└── tmo_utils -> tmo-utils  # Symlink for Python imports
```

## Import Pattern

tmo-utils is imported via a `tmo_utils` symlink at the repo root. All consumer files add the repo root to `sys.path`:

```python
# From tmo-shmem experiment dirs (e.g., dream/, mbes/, mrco/):
import os, sys
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))
from tmo_utils.tmo_analyzers import ATMAnalyzer

# From tmo-preproc scripts:
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
from tmo_utils.tmo_analyzers import ATMAnalyzer
```

## Running Analysis

### Shared Memory (tmo-shmem)
All online analysis scripts run with MPI:
```bash
mpirun -n <num_processes> python <experiment>/online_analysis.py
```
Runs on SLAC computing nodes (drp-neh-cmp007 for shared memory, psana for XTC files).

### Preprocessing (tmo-preproc)
```bash
# Via shell launchers (submit to SLAC batch system)
./dream_preproc_tab_backend.sh
./preproc_tab_arp.sh

# Direct MPI execution
mpirun -n <num_processes> python preproc_tab.py -r <run_number>
```

### Testing (tmo-utils)
```bash
python tmo-utils/unittests/test_op.py
mpirun -n 4 python tmo-utils/unittests/test_op.py  # MPI-enabled tests
```

## Key Dependencies

- **psana**: LCLS data access framework
- **mpi4py**: MPI for distributed processing
- **PyTorch**: Tensor operations in OutProdStreamer
- **NumPy/SciPy**: Core scientific computing
- **psmon**: Real-time monitoring and visualization

## Development Patterns

### Adding New Experiments (tmo-shmem)
1. Copy from `templates/` directory
2. Configure YAML files in `<experiment>/config/`
3. Customize event_processor.py and event_handler.py
4. The `common/` module provides shared architecture (ConfigLoader, AdaptiveDetectorManager, etc.)

### Detector Configuration
Each experiment defines detectors via YAML config or `det_call_dict`:
- Format: `('detector', 'data_format', 'attribute')`
- `DAQ_detector_checking()` validates detector availability

### Data Flow
1. MPI processes coordinate data collection from psana
2. Each process handles subset of detector data
3. EventHandler accumulates and visualizes results in real-time
4. Results published via psmon for live monitoring

## SLAC Environment

- Integrates with LCLS (Linac Coherent Light Source) data systems
- Uses SLAC computing infrastructure and batch job submission
- Calibration files referenced at `/sdf/home/i/isele/shared/calibration/`
