![logo](tmo-utils/logos/SLAC-lab-hires.png)

# TMO Standard Processing

Unified repository for TMO (Time-resolved atomic, Molecular, and Optical science) data processing at the [LCLS](https://lcls.slac.stanford.edu/) instrument, SLAC National Accelerator Laboratory. This combines three previously separate repositories into a single codebase:

- **tmo-preproc** — Preprocessing and tabulation of experimental data using psana
- **tmo-shmem** — Real-time shared-memory analysis with MPI-based parallel processing
- **tmo-utils** — Shared analysis libraries (ATMAnalyzer, OutProdStreamer, time-to-energy converters, etc.)

## Repository Structure

```
tmo-standard-processing/
├── tmo-preproc/          # Preprocessing scripts and configs
│   ├── configs/          # Experiment and general configuration
│   ├── notebooks/        # Analysis notebooks (dream, spook, etc.)
│   └── *.py / *.sh       # Preprocessing scripts and launchers
├── tmo-shmem/            # Real-time shared memory analysis
│   ├── common/           # Shared modules (event processors, histogram, scatterplot)
│   ├── dream/            # DREAM experiment analysis
│   ├── mbes/             # MBES experiment analysis
│   ├── mrco/             # MRCO experiment analysis
│   └── templates/        # Base templates for new experiments
├── tmo-utils/            # Shared utility library
│   ├── tmo_analyzers.py  # ATMAnalyzer, FZPAnalyzer, EventProcessor
│   ├── tmo_ana_tools.py  # FZP analysis, peak detection, hit finding
│   ├── utils.py          # DAQ detector checking, waveform utilities
│   ├── src/outprod.py    # OutProdStreamer — streaming outer product accumulator
│   └── *_t2e.py          # Time-to-energy conversion (mbes, mrco)
└── tmo_utils -> tmo-utils  # Symlink for Python imports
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

All consumer code imports `tmo-utils` via the `tmo_utils` symlink at the repo root:

```python
import os, sys
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))
from tmo_utils.tmo_analyzers import ATMAnalyzer
```

## Usage

### Shared Memory Analysis (tmo-shmem)

Online analysis scripts run with MPI on SLAC computing nodes:

```bash
mpirun -n <num_processes> python <experiment>/online_analysis.py
```

### Preprocessing (tmo-preproc)

Tabulate single-shot 1D data into h5 files:

```bash
# Via shell launchers (submit to SLAC batch system)
./preproc_tab_arp.sh

# Direct MPI execution
mpirun -n <num_processes> python preproc_tab.py -r <run_number>
```

See the [tmo-preproc README](tmo-preproc/README.md) for details on outer-product accumulation, binning, and available applications.

### Adding New Experiments (tmo-shmem)

1. Copy from `tmo-shmem/templates/`
2. Configure YAML files in `<experiment>/config/`
3. Customize `event_processor.py` and `event_handler.py`
4. The `common/` module provides shared architecture (ConfigLoader, AdaptiveDetectorManager, etc.)

## SLAC National Accelerator Laboratory

The SLAC National Accelerator Laboratory is operated by Stanford University for the US Department of Energy.
[DOE/Stanford Contract](https://legal.slac.stanford.edu/sites/default/files/Conformed%20Prime%20Contract%20DE-AC02-76SF00515%20as%20of%202022.10.01.pdf)

## License

We are beginning with the BSD-2 license but this is an open discussion between code authors, SLAC management, and DOE program managers along the funding line for the project.
