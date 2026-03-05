# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

This is a TMO (Time-resolved Molecular Orbital) shared memory analysis codebase for real-time data processing at SLAC National Accelerator Laboratory. The repository contains MPI-based parallel processing modules for analyzing experimental data from different scientific instruments (dream, mbes, mrco) in real-time during data collection.

## Architecture

### Experiment-Specific Modules
The codebase is organized around three main experiment types, each in its own directory:
- `dream/`: DREAM experiment analysis
- `mbes/`: MBES (Molecular Beam Electron Spectroscopy) analysis  
- `mrco/`: MRCO experiment analysis

Each experiment directory contains a similar structure:
- `online_analysis.py`: Main entry point that coordinates MPI processes and data flow
- `event_handler.py`: Real-time visualization and multi-shot data accumulation
- `event_processor.py`: Core data processing algorithms specific to the experiment
- `config_analysis.py`: Experiment-specific parameters and configuration

### Template System
- `templates/`: Contains base implementations that can be copied and modified for new experiments
- Use templates as starting points when creating analysis for new experiment types

### Core Dependencies
- **MPI (mpi4py)**: All analysis runs in parallel using MPI for distributed processing
- **PSANA**: LCLS data access framework - handles detector data streams
- **tmo_utils**: External library providing shared analysis components (ATMAnalyzer, EventProcessor, etc.)
- **psmon**: Real-time monitoring and visualization system

## Running Analysis

### MPI Execution
All online analysis scripts are designed to run with MPI:
```bash
# Example MPI execution (actual commands depend on SLAC environment)
mpirun -n <num_processes> python <experiment>/online_analysis.py
```

### Environment Setup
- Analysis typically runs on SLAC computing nodes (drp-neh-cmp007 for shared memory, psana for XTC files)
- The `locate_path.py` modules help find the external tmo_utils library path
- Scripts automatically append required paths to sys.path

## Development Patterns

### Adding New Experiments
1. Copy relevant files from `templates/` directory
2. Modify `config_analysis.py` for experiment-specific parameters
3. Update detector dictionary in `online_analysis.py` for your detectors
4. Customize processing logic in `event_processor.py`
5. Adjust visualization in `event_handler.py`

### Detector Configuration
Each experiment defines a `det_call_dict` that maps detector names to data sources:
- Format: `('detector', 'data_format', 'attribute')`
- Includes preallocation values for missing detectors
- DAQ_detector_checking() function validates detector availability

### Data Flow
1. MPI processes coordinate data collection from PSANA
2. Each process handles subset of detector data
3. EventHandler accumulates and visualizes results in real-time
4. Results published via psmon for live monitoring

## Code Conventions

- All scripts include MPI rank/size setup at the top
- Error handling includes preallocation for missing detectors
- Time-critical sections are optimized for real-time processing
- Configuration parameters separated into config_analysis.py files

## SLAC Environment

This codebase is specifically designed for SLAC National Accelerator Laboratory:
- Integrates with LCLS (Linac Coherent Light Source) data systems
- Uses SLAC computing infrastructure and job submission systems
- Follows SLAC software development practices and DOE compliance requirements