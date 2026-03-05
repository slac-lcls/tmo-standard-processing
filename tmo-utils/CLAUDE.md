# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Overview

This is a SLAC (Stanford Linear Accelerator Center) scientific computing repository focused on time-resolved molecular orbital (TMO) analysis tools and utilities. The codebase contains:

- **Outer Product Accumulator**: Core streaming module for accumulating outer products between multidimensional quantities over large shot datasets
- **ATM Analyzer**: Arrival Time Monitor analysis tools for X-ray timing diagnostics
- **FZP Analysis Tools**: Fresnel Zone Plate spectrum analysis utilities
- **Regularization Tools**: K-fold cross validation and regularization utilities
- **TMO Analyzers**: Time-resolved molecular orbital analysis components

## Key Architecture Components

### Core Modules
- `src/outprod.py`: `OutProdStreamer` class - main streaming accumulator for outer products and covariance calculations
- `tmo_analyzers.py`: `ATMAnalyzer` class for arrival time monitor analysis
- `tmo_ana_tools.py`: FZP analysis functions including `fzp_analyze_v2()` and peak detection
- `regularization_tools.py`: Cross-validation utilities including `downbin()` function
- `atm_utils.py`: Utility functions for ATM analysis including Gaussian fitting
- `utils.py`: General utility functions

### Analysis Tools
- `mbes_t2e.py` & `mrco_t2e.py`: Time-to-energy conversion utilities
- `streak_diag.py`: Streak camera diagnostic tools

## Testing

Run tests using MPI (tests are designed for distributed computing):
```bash
# Run individual test files
python unittests/test_op.py
mpirun -n 4 python unittests/test_op.py  # For MPI-enabled tests

# Available test files:
python unittests/test_fzpproc.py
python unittests/fzpcom_test.py
python unittests/vistest_fzpproc.py
```

## Development Setup

This repository uses:
- **MPI**: Most analysis tools are designed for distributed computing with `mpi4py`
- **PyTorch**: Used for tensor operations in the outer product accumulator
- **NumPy/SciPy**: Core scientific computing libraries
- **Standard Python**: No special build system - direct Python execution

Key dependencies based on imports:
- `mpi4py` - MPI support for distributed computing
- `torch` - PyTorch for tensor operations
- `numpy`, `scipy` - Scientific computing
- Standard library modules

## Key Patterns

### OutProdStreamer Usage Pattern
```python
config = {"keymap": {'A': 'fzp', 'B': 'hsd11'},
          "regnames": ["A", "AtA", "B", "AtB", "cAB"],
          "chunk_size": 50}
opstream = OutProdStreamer(config)
for evt_data in shot_iterator():
    opstream.run(evt_data)
output = opstream.summary()  # Get final accumulated results
```

### MPI Distribution Pattern
Tests and analysis tools expect MPI distribution across multiple processes. Single-shot data is distributed across MPI ranks, with final reduction on rank 0.

## File Organization

- `/src/`: Core library modules
- `/unittests/`: Test files with MPI support
- `/notebooks/`: Jupyter analysis notebooks
- `/notes/`: Documentation and analysis notes
- `/figures/`, `/logos/`: Static assets
- `/references/`: Reference materials
- `/mwe/`: Minimal working examples

## Notes

- This is scientific computing code for X-ray physics experiments at SLAC
- Many operations are designed for high-performance computing with MPI
- The OutProdStreamer is the central component for streaming analysis of large experimental datasets
- Tests validate numerical accuracy against NumPy baselines using distributed computing patterns