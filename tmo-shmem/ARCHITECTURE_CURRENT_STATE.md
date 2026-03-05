# TMO Shared Memory Analysis - Current State Assessment

**Date**: 2025-10-29
**Author**: Architecture Review
**Scope**: tmo-shmem (real-time analysis) and tmo-preproc (offline preprocessing)

---

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [Scientific Workflow Overview](#scientific-workflow-overview)
3. [HDF5 Data Products](#hdf5-data-products)
4. [Current Architecture Analysis](#current-architecture-analysis)
5. [MBES New Architecture Innovations](#mbes-new-architecture-innovations)
6. [MRCO Current Implementation](#mrco-current-implementation)
7. [TMO-Preproc Current Implementation](#tmo-preproc-current-implementation)
8. [Architecture Comparison](#architecture-comparison)

---

## Executive Summary

This document provides a comprehensive assessment of the TMO (Time-resolved Molecular Orbital) data analysis infrastructure at SLAC National Accelerator Laboratory. The analysis covers three interconnected codebases:

1. **tmo-shmem**: Real-time shared memory analysis (mbes, mrco, dream)
2. **tmo-preproc**: Offline preprocessing and correlation analysis
3. **tmo-utils**: External library providing shared components

### Key Findings

- **MBES** has undergone major architectural refactoring introducing modern software engineering patterns
- **MRCO** retains legacy monolithic architecture with ~200+ lines of redundant code
- **tmo-preproc** uses configuration-driven preprocessing with complex binning logic
- Estimated **830 lines of reusable infrastructure** can be extracted to shared library
- Migration will reduce code complexity by 40-87% in target areas

---

## Scientific Workflow Overview

### Complete Data Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                    LCLS Data Acquisition (DAQ)                   │
│         FZP, MBES/MRCO, GMD/XGMD, ATM, Timing, EPICS            │
└───────────────────────────┬─────────────────────────────────────┘
                            │
                            │ XTC Stream
                            │
        ┌───────────────────┴────────────────────┐
        │                                        │
        ▼                                        ▼
┌───────────────────┐                  ┌─────────────────────┐
│   REAL-TIME       │                  │   OFFLINE           │
│   tmo-shmem       │                  │   tmo-preproc       │
│                   │                  │                     │
│ • online_analysis │                  │ • preproc_tab.py    │
│ • Psmon plots     │                  │ • op.py             │
│ • Live feedback   │                  │                     │
└─────────┬─────────┘                  └──────────┬──────────┘
          │                                       │
          │ NO HDF5                               │ Writes HDF5
          │ (plots only)                          │
          ▼                                       ▼
    ┌─────────┐                    ┌──────────────────────────────┐
    │ Psmon   │                    │ HDF5 Data Products           │
    │ Display │                    │                              │
    │         │                    │ 1. Tabulated spectra         │
    │ Scientists                   │    - Event-by-event data     │
    │ monitor                      │    - run{N}.h5 (GB-TB)       │
    │ during                       │                              │
    │ beamtime                     │ 2. Outer products            │
    └─────────┘                    │    - Correlation matrices    │
                                   │    - run{N}.h5 (MB-GB)       │
                                   │    - Includes covariances    │
                                   └──────────┬───────────────────┘
                                              │
                                              ▼
                                   ┌──────────────────────────────┐
                                   │ Post-Analysis                │
                                   │ • Jupyter notebooks          │
                                   │ • Covariance spectroscopy    │
                                   │ • Publication plots          │
                                   └──────────────────────────────┘
```

### Workflow Stages

#### Stage 1: Real-Time Monitoring (During Beam Time)
**Purpose**: Immediate feedback to guide experimental decisions

**Tools**:
- `mbes/online_analysis.py`
- `mrco/online_analysis.py`
- `dream/online_analysis.py`

**Execution**:
```bash
# On drp-neh-cmp007 (shared memory node)
mpirun -n 16 python mbes/online_analysis.py
```

**Output**:
- Psmon real-time plots (not saved)
- Average spectra
- Hit rates
- Correlations
- Scan progress

**Performance Requirement**: Must keep up with DAQ (~1 kHz event rate)

**Key Point**: NO HDF5 files created - purely for live visualization

---

#### Stage 2: Data Tabulation (Post-Experiment)
**Purpose**: Archive single-shot data for flexible offline analysis

**Tool**: `tmo-preproc/preproc_tab.py`

**Execution**:
```bash
sbatch preproc_tab.sh -r 123
```

**Output**: `run123.h5` containing event-by-event datasets

**Processing Time**: Hours (not time-critical)

**Use Cases**:
- Downstream Dask-based correlation analysis (~5x faster)
- Reprocessing with different parameters
- Exploratory data analysis

---

#### Stage 3: Correlation Analysis (Post-Experiment)
**Purpose**: Compute outer products and covariances for spectroscopy

**Tool**: `tmo-preproc/op.py` (formerly `ops_mbesFZP.py`, `ops_mrco.py`)

**Execution**:
```bash
sbatch op.sh -r 123 --config suffix
```

**Output**: `run123_suffix.h5` containing:
- Averaged spectra
- Outer product matrices
- Covariances
- Metadata and configs

**Processing Time**: Hours (computationally intensive)

**Use Cases**:
- Electron-photon covariance spectroscopy
- Partial covariance analysis (remove intensity fluctuations)
- Binned analysis (GMD, LXT delay, motor scans)

---

#### Stage 4: Publication Analysis (Post-Experiment)
**Purpose**: Scientific interpretation and visualization

**Tools**: Jupyter notebooks in `tmo-preproc/notebooks/`

**Example**: `202411AngCovMRCO.ipynb` - Angle-resolved electron-photon correlations

**Workflow**:
```python
import h5py
from src.op import op2cov, cumsum_pmin

# Load outer products
with h5py.File('run123.h5') as fh:
    avg_A = fh['A'][...]  # Mean FZP spectrum
    avg_B = fh['B'][...]  # Mean MBES spectrum
    op_AtB = fh['AtB'][...]  # Outer product

# Compute covariance
cov_AB = op2cov(op_AtB, avg_A, avg_B)

# Plot and interpret
plt.imshow(cov_AB, aspect='auto')
```

---

## HDF5 Data Products

### Product 1: Tabulated Spectra

**File**: `{DROOT}/scratch/preproc/v5/run{N}.h5`
**Created by**: `preproc_tab.py`
**Size**: GB to TB (depending on run length and `-w` flag)

#### Structure
```
run123.h5
├── /mbes_inner_peaks      (Nevents × Npeaks) - Hit-found electron peaks
├── /mbes_outer_peaks      (Nevents × Npeaks) - Hit-found electron peaks
├── /fzp_spectrum          (Nevents × 2048) - Background-corrected X-ray spectra
├── /itof_peaks            (Nevents × Npeaks) - Ion time-of-flight
├── /atm_epos              (Nevents,) - ATM edge position (jitter correction)
├── /gmd_milliJoulesPerPulse  (Nevents,) - X-ray pulse energy
├── /xgmd_milliJoulesPerPulse (Nevents,) - X-ray pulse energy
├── /evr_codes             (Nevents × Ncodes) - Event receiver codes
├── /epics_motor_name      (Nevents,) - EPICS motor positions
└── /waveforms_*           (optional with -w flag) - Full digitizer traces
```

#### Key Features
- **Event-by-event granularity**: Every shot preserved
- **Hit-finding applied**: Waveforms → peak positions (saves space vs raw waveforms)
- **Background subtraction**: FZP spectra processed
- **Flexible reprocessing**: Can rebin, refilter, re-correlate offline
- **Dask compatibility**: Chunked for parallel processing

#### Downstream Usage
```python
# Example: Compute custom correlation from tabulated data
with h5py.File('run123.h5') as fh:
    fzp = fh['fzp_spectrum'][...]
    mbes = fh['mbes_inner_peaks'][...]
    gmd = fh['gmd_milliJoulesPerPulse'][...]

    # Custom filtering
    mask = (gmd > 0.5) & (gmd < 1.5)

    # Custom outer product
    outer = fzp[mask].T @ mbes[mask] / mask.sum()
```

---

### Product 2: Outer Product Accumulations

**File**: `{DROOT}/scratch/op/run{N}_{suffix}.h5`
**Created by**: `op.py` (using `OutProdStreamer` from tmo-utils)
**Size**: MB to GB (much smaller - pre-aggregated)

#### Structure (Non-Binned)
```
run123.h5
├── /A             (Nfzp,) - Mean FZP spectrum: <fzp>
├── /B             (Nmbes,) - Mean MBES inner: <mbes_in>
├── /D             (Nmbes,) - Mean MBES outer: <mbes_out>
├── /G             (1,) - Mean GMD: <gmd>
├── /AtA           (Nfzp × Nfzp) - FZP autocorrelation
├── /AtB           (Nfzp × Nmbes) - FZP × MBES inner correlation
├── /AtD           (Nfzp × Nmbes) - FZP × MBES outer correlation
├── /BtB           (Nmbes × Nmbes) - MBES inner autocorrelation
├── /BtD           (Nmbes × Nmbes) - MBES inner × outer correlation
├── /DtD           (Nmbes × Nmbes) - MBES outer autocorrelation
├── /GtG           (1 × 1) - GMD variance
├── /GtB           (1 × Nmbes) - GMD × MBES correlation
├── /Ntot          () - Total shots accumulated
├── /rej_gmd       () - Rejected due to bad GMD
├── /rej_fzp       () - Rejected due to bad FZP
├── /rej_fzproi    () - Rejected due to FZP ROI check
├── /rej_binidx    () - Rejected due to bin index out of range
├── /BINEDGES      (varies) - Bin definitions (if binning enabled)
├── /FZPcfg/...    (group) - FZP processing config
│   ├── margin     (attr: 200)
│   ├── roi        (attr: [500, 1300])
│   └── hwhm       (attr: 200)
├── /MBEScfg/...   (group) - MBES processing config
│   ├── roi        (attr: [0, 50000, 1])
│   ├── DT         (attr: 1.68e-10)
│   └── hit_inner/... (subgroup with hit-finding params)
├── /op_keymap     (attrs) - Nomenclature mapping
│   ├── A → "fzp"
│   ├── B → "hsd_in"
│   ├── D → "hsd_out"
│   └── G → "gmd"
├── /scripts/...   (datasets with source code as strings)
│   ├── calc_binidx_0  - Binning function source
│   ├── process_fzp    - FZP processing source
│   └── process_tofpeaks - TOF processing source
├── /gen_cnfg      (dataset) - Full general_config.py as string
└── /cnfg          (dataset) - Full op_config.py as string
```

#### Structure (Binned by GMD)
```
run123_gmd_binned.h5
├── /A             (Nbins × Nfzp) - Mean FZP per bin
├── /B             (Nbins × Nmbes) - Mean MBES inner per bin
├── /AtB           (Nbins × Nfzp × Nmbes) - Correlation per bin
├── /Ntot          (Nbins,) - Shots per bin
├── /BINEDGES      (Nbins+1,) - [0.3, 0.5, 0.7, 0.9, 1.1] mJ
└── ... (same structure, first dim = Nbins)
```

#### Structure (Binned with Cross-Validation Folds)
When `folds_num > 1` in config:
```
run123_folded.h5
├── /A             (Nbins,) - Mean across folds
├── /A_folds       (Nbins × Nfolds) - Per-fold means
├── /AtB           (Nbins × Nfzp × Nmbes) - Mean across folds
├── /AtB_folds     (Nbins × Nfolds × Nfzp × Nmbes) - Per-fold correlations
├── /Ntot          (Nbins,) - Total shots (summed across folds)
└── /Ntot_folds    (Nbins × Nfolds) - Shots per fold
```

#### Key Features
- **Pre-computed correlations**: Outer products already accumulated
- **Normalized**: All outer products divided by Ntot
- **Reproducibility**: Source code and configs embedded in HDF5
- **Covariance-ready**: Use `op2cov()` to convert outer products to covariances
- **Binning support**: Separate accumulation per intensity/delay/motor bin
- **Cross-validation**: Random fold assignment for overfitting prevention

#### Covariance Computation
```python
from tmo_preproc.src.op import op2cov

# Formula: cov(A,B) = <A⊗B> - <A>⊗<B>
# where ⊗ is outer product

with h5py.File('run123.h5') as fh:
    avg_A = fh['A'][...]      # Shape: (Nfzp,)
    avg_B = fh['B'][...]      # Shape: (Nmbes,)
    op_AtB = fh['AtB'][...]   # Shape: (Nfzp, Nmbes)

    # Compute covariance
    cov_AB = op2cov(op_AtB, avg_A, avg_B)
    # cov_AB[i,j] = how much fzp[i] and mbes[j] fluctuate together
```

#### Partial Covariance (Remove Intensity Fluctuations)
```python
from tmo_preproc.src.op import converto_covs

# Remove GMD-correlated fluctuations
avg, cov, pcov = converto_covs('run123.h5', pmin_select=50)

# pcov['BB'] = cov(B,B) - proj_{GMD}[cov(B,B)]
# Shows only fluctuations NOT explained by intensity
```

---

### Binning Patterns

The preprocessing supports multiple binning strategies defined in `bindefs.py`:

#### 1. GMD/XGMD Intensity Binning
**Function**: `calc_gmd_binidx()`, `prep_quantile_binedges()`

**Use Case**: Separate high vs low intensity shots

**Bin Edges**:
- Manual: `bins=(0.5, 1.5, 10)` → 10 bins from 0.5 to 1.5 mJ
- Quantile: Auto-generates equal-population bins from scan table

**Command**:
```bash
sbatch op.sh -r 123 --config "" --bintype gmd -b0 0.5 -b1 1.5 -n 10
```

#### 2. LXT Delay Binning
**Function**: `calc_gslxt_binidx()`, `prep_gslxt_binedges()`

**Use Case**: Pump-probe delay scans

**Bin Edges**: Extracted from scan table HDF5

**Special**: Includes goose reference (laser-off shots for background)

**Command**:
```bash
sbatch op.sh -r 123 --config lxt --bintype None -n -1
# -n -1 = auto-detect bins from scantab
```

#### 3. Motor Position Binning
**Function**: `calc_binidx()`, `prep_motor_binedges()`

**Use Case**: Scan over motor positions (e.g., gas pressure, beam position)

**Bin Edges**: Extracted from scan table HDF5

**Command**:
```bash
sbatch op.sh -r 123 --config "" --bintype motor_name
```

#### 4. EVR Code Separation
**Function**: `calc_goose_only_binidx()`

**Use Case**: Separate laser-on vs laser-off shots

**Bin Edges**: Two bins (duck/goose event codes)

**Command**:
```bash
# Configured via cnfg.evrs in config file
```

---

## Current Architecture Analysis

### Repository Structure

```
tmo-shmem/
├── mbes/                    # MBES experiment (NEW ARCHITECTURE)
│   ├── online_analysis.py   (326 lines) - Main MPI coordinator
│   ├── event_handler.py     (764 lines) - Plotting with managers
│   ├── event_processor.py   (252 lines) - Adaptive processors
│   ├── detector_manager.py  (214 lines) - Runtime detector discovery
│   ├── accumulator_manager.py (331 lines) - Accumulation lifecycle
│   ├── performance_monitor.py (289 lines) - Timing and logging
│   ├── analysis_helpers.py  (251 lines) - Utility functions
│   ├── config/
│   │   ├── config_loader.py (76 lines) - YAML config system
│   │   ├── user_config.yaml
│   │   ├── expert_config.yaml
│   │   └── display_config.yaml
│   └── config_analysis.py   (legacy fallback)
│
├── mrco/                    # MRCO experiment (LEGACY ARCHITECTURE)
│   ├── online_analysis.py   (583 lines) - Monolithic coordinator
│   ├── event_handler.py     (889 lines) - Monolithic callback
│   ├── config_analysis.py   (61 lines) - Python config
│   └── (no event_processor.py - uses tmo_utils directly)
│
├── dream/                   # DREAM experiment
│   └── (similar to mrco)
│
└── templates/               # Starting points for new experiments

tmo-preproc/
├── op.py                    (989 lines) - General outer product app
├── preproc_tab.py           - Tabulation preprocessing
├── mrco_preproc_tab.py      - MRCO-specific preprocessing
├── dream_preproc_tab.py     - DREAM-specific preprocessing
├── bindefs.py               - Binning function definitions
├── src/
│   ├── op.py                - Covariance utilities
│   └── preproc.py           - Preprocessing utilities
├── configs/
│   ├── general_config.py
│   ├── op_mbes_config.py
│   ├── op_mrco_config.py
│   └── op_dream_config.py
└── notebooks/               - Analysis notebooks
```

---

## MBES New Architecture Innovations

### Overview
The MBES module underwent comprehensive refactoring introducing **6 major architectural patterns** that modernize the TMO analysis infrastructure.

### Innovation 1: Adaptive Detector Discovery

**File**: `detector_manager.py` (214 lines)

**Problem Solved**:
- Legacy: Hardcoded detector dictionaries with preallocated null values
- Errors when detector missing: cryptic `None` failures deep in processing

**New Pattern**: Runtime capability-based discovery

**Implementation**:
```python
# OLD (mrco/online_analysis.py)
det_call_dict = OrderedDict([
    ('gmd', ('gmd', 'milliJoulesPerPulse', -1)),
    ('xgmd', ('xgmd', 'milliJoulesPerPulse', -1)),
    ('atm', ('tmo_atmpiranha', 'raw', np.zeros((2048,)))),
    # ... 15+ lines of manual preallocation
])

# NEW (mbes/detector_manager.py)
detector_manager = AdaptiveDetectorManager(run)
available_detectors = detector_manager.discover_available_detectors()
# Returns only what's actually in the DAQ
# Automatically creates SafeDetector wrappers with failure tracking
```

**Benefits**:
- Fail-fast with clear error messages
- Automatic adaptation to detector availability
- No manual preallocation of null values
- Capability-based processor creation

---

### Innovation 2: Manager-Based Lifecycle

**Files**:
- `accumulator_manager.py` (331 lines)
- `detector_manager.py` (214 lines)

**Problem Solved**:
- Legacy: Repetitive inline code for create/accumulate/clear/prepare patterns
- ~115 lines of manual accumulation logic in MRCO

**New Pattern**: Manager classes encapsulate lifecycle

**AccumulatorManager Eliminates**:
```python
# OLD mrco/online_analysis.py (lines 266-303, ~38 lines)
smd_dict_accum = {str+'_data': accum_data(np.arange(*data_to_accum_edges[str]))
                  for str in data_to_accum}
smd_dict_accum_hsd = {str+'_data': {
    chan: accum_data(np.arange(*data_to_accum_hsd_edges[str]))
    for chan in cnfg.hsd_slct} for str in data_to_accum_hsd}
# ... + 40 more lines of similar patterns

# NEW mbes/online_analysis.py (~1 line)
accumulator_mgr = AccumulatorManager(config, available_detectors)
```

**Impact**: ~115 lines → ~15 lines (87% reduction)

---

### Innovation 3: Declarative YAML Configuration

**Files**:
- `config/config_loader.py` (76 lines)
- `config/user_config.yaml`
- `config/expert_config.yaml`
- `config/display_config.yaml`

**Problem Solved**:
- Legacy: Python config files require code editing
- Scientists uncomfortable with Python syntax
- Hard to diff configs in version control

**New Pattern**: Separation of concerns

**user_config.yaml** (scientist-editable):
```yaml
# Simple, non-threatening syntax
experiment:
  run_number: 123

detectors:
  atm:
    roi: [500, 1500]

correlations:
  atm_eheight:
    - xgmd_energy
  hits_per_shot:
    - xgmd_energy
    - gmd_energy
```

**expert_config.yaml** (expert settings):
```yaml
hit_finding:
  atm:
    prominence: 20
    height: 15

accumulation:
  chunk_size: 100
  clear_interval: 1000
```

**display_config.yaml** (plot settings):
```yaml
plots:
  atm_spectrum:
    xlim: [500, 1500]
    ylim: [0, null]
    colormap: viridis
```

**Benefits**:
- Non-experts can change settings without touching code
- Clear separation: user vs expert vs display settings
- Version control friendly
- Nested attribute access with dot notation (`config.detectors.atm.roi`)

---

### Innovation 4: Specialized Processor Composition

**File**: `event_processor.py` (252 lines)

**Problem Solved**:
- Legacy: Monolithic processing in `EventProcessor` or inline code
- Hard to add new detector types
- Mixing of concerns

**New Pattern**: Single-responsibility processors composed at runtime

**Implementation**:
```python
class AdaptiveEventProcessor:
    """Coordinator that composes specialized processors"""
    def __init__(self, available_detectors, analyzers, config):
        self.processors = {}

        if 'atm' in detector_types:
            self.processors['atm'] = ATMProcessor(atm_analyzer, config.atm)
        if 'hsd' in detector_types:
            self.processors['hsd'] = HSDProcessor(hsd_analyzer, config.hsd)
        if 'fzp' in detector_types:
            self.processors['fzp'] = FZPProcessor(fzp_analyzer, config.fzp)

    def process_event(self, evt_data):
        results = {}
        for name, processor in self.processors.items():
            results.update(processor.process(evt_data))
        return results
```

**Processor Hierarchy**:
- `ATMProcessor`: Angular time multiplexing analysis
  - Jitter correction
  - Edge position finding
  - ROI-based spectrum extraction
- `HSDProcessor`: High-speed digitizer waveform analysis
  - Multi-channel hit-finding
  - Time-of-flight histogram generation
  - Baseline correction
- `FZPProcessor`: Fresnel zone plate X-ray spectroscopy
  - Background subtraction
  - ROI extraction
  - Optional FFT analysis

**Benefits**:
- Easy to add new detectors (new processor class)
- Clear separation of concerns
- Testable in isolation
- Composition over inheritance

---

### Innovation 5: Plot Manager Abstraction

**File**: `event_handler.py` (764 lines)

**Problem Solved**:
- Legacy: Monolithic `callback_smd()` with 600+ lines of nested plotting logic
- Hard to add new plot types
- Difficult to maintain

**New Pattern**: Pluggable plot managers

**Implementation**:
```python
class EventHandler:
    def __init__(self, config, available_detectors):
        self.plot_managers = []

        if 'atm' in detector_types:
            self.plot_managers.append(ATMPlotManager(config))
        if 'hsd' in detector_types:
            self.plot_managers.append(HSDPlotManager(config))
        if 'fzp' in detector_types:
            self.plot_managers.append(FZPPlotManager(config))

        # Always include basic plots
        self.plot_managers.append(BasicPlotManager(config))

    def callback_smd(self, data):
        for manager in self.plot_managers:
            manager.update_plots(data)
```

**Manager Classes**:
- `PlotManager` (base class): Common plot utilities
- `ATMPlotManager`: ATM-specific plots
  - 2D image with edge overlay
  - Jitter distribution
  - Correlation with energy
- `HSDPlotManager`: Multi-channel HSD plots
  - Per-channel time-of-flight
  - Hit rate tracking
  - Correlation plots
- `FZPPlotManager`: FZP spectrum plots
  - Background-corrected spectrum
  - ROI visualization
  - FFT analysis (optional)
- `BasicPlotManager`: Standard plots for all experiments
  - GMD/XGMD energy
  - Event rate vs rank
  - Scan progress

**Benefits**:
- Each manager is ~100-150 lines vs 600+ monolithic
- Easy to add new plot types
- Testable plot logic
- Conditional plot creation based on available detectors

---

### Innovation 6: Performance Monitoring & Analysis Helpers

**Files**:
- `performance_monitor.py` (289 lines)
- `analysis_helpers.py` (251 lines)

**Problem Solved**:
- Legacy: No visibility into bottlenecks
- Rate calculations had bugs
- Repetitive utility code scattered everywhere

**New Pattern**: Structured logging and reusable utilities

**Performance Monitoring**:
```python
from performance_monitor import PerformanceLogger, PerformanceTimer

logger = PerformanceLogger(rank)

with PerformanceTimer(logger, "detector_reading"):
    data = detector.read(evt)

with PerformanceTimer(logger, "accumulation"):
    accumulator_mgr.accumulate(processed_data)

logger.log_event_rate()  # Correct rate calculation with timing context
```

**Analysis Helpers** (selected examples):
```python
# From analysis_helpers.py

class BinHelpers:
    @staticmethod
    def create_bins(edges):
        """Create bin edges with consistent handling"""

    @staticmethod
    def find_bin_index(value, edges):
        """Fast bin lookup with edge cases"""

class ConfigHelpers:
    @staticmethod
    def get_nested(config, path, default=None):
        """Nested dict access: get_nested(cfg, 'detectors.atm.roi')"""

    @staticmethod
    def validate_roi(roi):
        """Consistent ROI validation"""

class EventCodeHelpers:
    @staticmethod
    def check_duck_goose(evt_codes, duck_seq, goose_seq):
        """Standardized pump-probe event code logic"""

class EfficientEventAccumulator:
    """Pre-allocated arrays (eliminates np.append())"""
    def __init__(self, bin_edges):
        self.histogram = np.zeros(len(bin_edges) - 1)

    def accumulate(self, value):
        idx = np.searchsorted(self.bin_edges, value) - 1
        self.histogram[idx] += 1
```

**Benefits**:
- Visibility into performance bottlenecks
- Correct timing and rate calculations
- DRY principle - no repetitive code
- Tested utility functions

---

### Quantitative Impact of New Architecture

| Metric | Legacy (MRCO) | New (MBES) | Improvement |
|--------|--------------|-----------|-------------|
| **online_analysis.py** | 583 lines | 326 lines | **44% reduction** |
| **Accumulation code** | ~115 lines | ~15 lines | **87% reduction** |
| **Config complexity** | 61 lines Python | 73 lines YAML | **More readable** |
| **Callback complexity** | ~600 lines monolithic | ~400 lines + managers | **Modular** |
| **Detector setup** | Hardcoded dict | Runtime discovery | **Adaptive** |
| **Reusable components** | None | ~830 lines | **Shareable** |

---

## MRCO Current Implementation

### File Overview

```
mrco/
├── online_analysis.py   (583 lines) - Monolithic
├── event_handler.py     (889 lines) - Monolithic callback
└── config_analysis.py   (61 lines) - Flat Python config
```

### Architecture Characteristics

#### Monolithic Coordinator
**File**: `online_analysis.py` (583 lines)

**Structure**:
- Lines 1-60: Imports and MPI setup
- Lines 61-100: Hardcoded detector dictionary
- Lines 101-265: Configuration from `config_analysis.py`
- Lines 266-303: Manual accumulator creation (~38 lines)
- Lines 304-400: Event loop setup
- Lines 401-532: Event loop with inline accumulation (~132 lines)
- Lines 533-583: Callback preparation and cleanup (~50 lines)

**Key Code Smells**:

1. **Hardcoded Detector Dictionary** (lines 61-100):
```python
det_call_dict = OrderedDict([
    ('gmd', ('gmd', 'milliJoulesPerPulse', -1)),
    ('xgmd', ('xgmd', 'milliJoulesPerPulse', -1)),
    ('atm', ('tmo_atmpiranha', 'raw', np.zeros((2048,)))),
    ('mbes_inner_hsd', ('mbes_hsd', 'waveforms', {0: np.zeros(1000)})),
    ('mbes_outer_hsd', ('mbes_hsd', 'waveforms', {1: np.zeros(1000)})),
    ('mrco_hsd_00', ('mrco_hsd', 'peaks', {'ch': 0, 'peaks': np.zeros(10)})),
    ('mrco_hsd_01', ('mrco_hsd', 'peaks', {'ch': 1, 'peaks': np.zeros(10)})),
    # ... 16 channels total
])
```

2. **Manual Accumulator Creation** (lines 266-303, ~38 lines):
```python
# Repeated pattern for each data type
smd_dict_accum = {str+'_data': accum_data(np.arange(*data_to_accum_edges[str]))
                  for str in data_to_accum}

smd_dict_accum_hsd = {str+'_data': {
    chan: accum_data(np.arange(*data_to_accum_hsd_edges[str]))
    for chan in cnfg.hsd_slct} for str in data_to_accum_hsd}

# Similar for correlations, scan accumulators, etc.
```

3. **Inline Accumulation** (lines 401-532, ~132 lines):
```python
# Inside event loop
[smd_dict_accum[data_str+'_data'].accumulate_data(data[data_str])
 for data_str in data_to_accum]

[smd_dict_accum_hsd[data_str+'_data'][chan].accumulate_data(data[data_str][chan])
 for data_str in data_to_accum_hsd for chan in cnfg.hsd_slct]

# Manual correlation accumulation
for corr_str in corr_to_accum:
    for data_str in data_to_accum:
        smd_dict_accum_corr[corr_str+'x'+data_str].accumulate_corr(
            data[corr_str], data[data_str])
# ... 60+ more lines
```

4. **Manual Callback Preparation** (lines 451-532, ~82 lines):
```python
# Prepare data for plotting
plot_data = {}
for data_str in data_to_accum:
    bins, vals = smd_dict_accum[data_str+'_data'].get_data()
    plot_data[data_str] = {'bins': bins, 'vals': vals}

for corr_str in corr_to_accum:
    for data_str in data_to_accum:
        xbins, ybins, corr = smd_dict_accum_corr[corr_str+'x'+data_str].get_corr()
        plot_data[corr_str+'x'+data_str] = {
            'xbins': xbins, 'ybins': ybins, 'corr': corr}
# ... repetitive dict building
```

#### Monolithic Callback
**File**: `event_handler.py` (889 lines)

**Structure**:
- Lines 1-50: Imports and setup
- Lines 51-150: Helper functions
- Lines 151-889: Single massive `callback_smd()` function (~738 lines!)

**Key Code Smells**:

1. **Deeply Nested Plotting Logic**:
```python
def callback_smd(data):
    # Line 200-300: ATM plots
    if 'atm_eheight' in data:
        # 50+ lines of ATM plotting

    # Line 301-450: MRCO multi-port plots
    for port in range(16):
        # Nested loops for each channel

    # Line 451-600: Correlation plots
    for corr in correlations:
        # Hardcoded correlation plotting

    # Line 601-738: Scan plots
    if scan_active:
        # Complex scan visualization
```

2. **Hardcoded Correlations**:
```python
# Lines 451-520: Hardcoded correlation pairs
plot_correlation(data['gmd'], data['atm_eheight'], 'GMD vs ATM')
plot_correlation(data['gmd'], data['mrco_port0'], 'GMD vs MRCO0')
# ... 20+ similar lines
```

3. **No Abstraction**: Every plot type implemented inline with copy-paste

---

### Technical Debt Summary

**Candidates for Refactoring**:

1. **Detector Management**: 40 lines → Use AdaptiveDetectorManager
2. **Accumulator Creation**: 38 lines → Use AccumulatorManager
3. **Accumulation Loops**: 132 lines → Use AccumulatorManager methods
4. **Callback Preparation**: 82 lines → Use AccumulatorManager.prepare_callback_data()
5. **Callback Plotting**: 738 lines → Use PlotManager composition
6. **Configuration**: Python module → YAML files

**Total Reduction Potential**: ~1030 lines → ~400 lines (~61% reduction)

---

## TMO-Preproc Current Implementation

### File Overview

```
tmo-preproc/
├── op.py                (989 lines) - General outer product app
├── preproc_tab.py       - Tabulation preprocessing
├── mrco_preproc_tab.py  - MRCO-specific tabulation
├── dream_preproc_tab.py - DREAM-specific tabulation
├── bindefs.py           - Binning definitions
├── src/
│   ├── op.py            (87 lines) - Covariance utilities
│   └── preproc.py       (150+ lines) - Preprocessing utilities
└── configs/
    ├── general_config.py
    ├── op_mbes_config.py
    ├── op_mrco_config.py
    └── op_dream_config.py
```

### Architecture Patterns

#### Configuration via importlib
```python
# op.py lines 28-30
import importlib
gen_cnfg = importlib.import_module('configs.general_config')

# op.py lines 299-300
cnfg_path = gen_cnfg_name(ARGS)
cnfg = importlib.import_module(cnfg_path)
```

**Problem**: Dynamic imports make IDE support poor, errors at runtime not import-time

#### OutProdStreamer Pattern
```python
# op.py lines 687-698
from tmo_utils.src.outprod import OutProdStreamer

opstreams = {}
for bin_index in range(n_bins):
    opstreams[bin_index] = OutProdStreamer(opconfig, smd)

# Event loop
for evt in run.events():
    evt_data = process_event(evt)
    binidx = calc_binidx(evt)
    opstreams[binidx].run(evt_data)

# Finalize
for opstream in opstreams.values():
    out = opstream.conclude()
    save_to_h5(out)
```

**Key Difference from Real-Time**: Accumulates outer products (matrices) not histograms

#### Complex Binning Logic
**File**: `op.py` lines 364-489 (~125 lines)

**Problem**: Repetitive if-elif chains for different binning strategies

```python
# Lines 396-434: GMD binning setup
if bintype in ['gmd', 'xgmd']:
    opconfig = bindefs.check_bindet(opconfig, vars=['timing', 'scan'], bintype=bintype)
    if all(arg is None for arg in [bin_iter[0], bin_iter[1]]):
        binedges_temp = bindefs.prep_quantile_binedges(get_scantab_fpath(), det=f'{bintype}_mj')
    elif all(arg is not None for arg in [bin_iter[0], bin_iter[1]]):
        binedges_temp = bindefs.prep_manual_binedges(bin_info=bin_iter)
    if cnfg.evrs == 1:
        binedges_temp = bindefs.add_goose_single(binedges=binedges_temp)
        calc_binidxs.append(partial(bindefs.calc_goose_single_binidx, det=bintype))
    # ... 40+ more lines

# Lines 437-453: No bintype (EVR only)
elif (bintype == 'None') or (bintype == None):
    if cnfg.evrs == 0:
        calc_binidxs.append(None)
    elif cnfg.evrs == 1:
        BINEDGES.append(bindefs.prep_goose_only_binedges())
    # ... 15+ more lines

# Lines 456-487: Motor binning
else:
    opconfig = bindefs.check_bindet(opconfig, vars=['timing','scan'], bintype=bintype)
    binedges_temp = bindefs.prep_motor_binedges(get_scantab_fpath(), bintype)
    # ... 30+ more lines
```

**Opportunity**: BinHelpers class could reduce this to ~30 lines

#### Event Processing Pattern
```python
# op.py lines 740-898: Event loop
for nev, evt in enumerate(run.events()):
    # Read detectors
    fzpspec = fzpr.raw.raw(evt)
    gmd = gmdr.raw.milliJoulesPerPulse(evt)

    # Process with EventProcessor
    evt_data = evt_processors[detector_name].process_smd_dict({
        'fzp': fzpspec,
        'gmd_energy': gmd,
        'hsd_padded': hsd_waveforms,
        # ...
    })

    # Calculate bin index
    binidx = calc_binidx(bindet=bindet, evt=evt, binedges=BINEDGES)

    # Stream to accumulator
    opstreams[binidx].run(evt_data)
```

**Similar to Real-Time**: Uses same EventProcessor from tmo_utils

---

### Key Characteristics

1. **Offline Processing**: No real-time constraints
2. **OutProdStreamer**: Different from AccumulatorManager (accumulates 2D matrices)
3. **Configuration-Driven**: Config files define what to accumulate
4. **Binning-Heavy**: Complex logic to handle multiple binning strategies
5. **MPI-Parallel**: Similar to real-time (uses psana smalldata)
6. **HDF5 Output**: Final output (vs real-time psmon plots)

---

## Architecture Comparison

### Feature Matrix

| Feature | MBES (New) | MRCO (Legacy) | tmo-preproc |
|---------|-----------|--------------|-------------|
| **Detector Discovery** | Runtime adaptive | Hardcoded dict | Hardcoded list |
| **Configuration** | YAML (3 files) | Python module | Python module (importlib) |
| **Accumulation** | AccumulatorManager | Manual inline (~115 lines) | OutProdStreamer |
| **Processing** | Specialized processors | tmo_utils.EventProcessor | tmo_utils.EventProcessor |
| **Plotting** | PlotManager composition | Monolithic callback | No plotting |
| **Performance** | PerformanceLogger | No monitoring | No monitoring |
| **Utilities** | analysis_helpers.py | Scattered/duplicated | Some in src/ |
| **Binning** | ConfigHelper support | Manual | Complex if-elif (~125 lines) |
| **Code Reuse** | High (managers) | Low (monolithic) | Medium (EventProcessor) |
| **Testability** | High (isolated classes) | Low (inline code) | Medium |

---

### Architectural Patterns - Applicability

| Pattern | MBES | MRCO (Potential) | tmo-preproc (Potential) |
|---------|------|-----------------|------------------------|
| **AdaptiveDetectorManager** | ✅ Implemented | ✅ Highly Applicable | ✅ Applicable (better errors) |
| **YAML Configuration** | ✅ Implemented | ✅ Highly Applicable | ✅ Highly Applicable |
| **AccumulatorManager** | ✅ Implemented | ✅ Highly Applicable | ❌ N/A (uses OutProdStreamer) |
| **Specialized Processors** | ✅ Implemented | ⚠️ Partial (already uses EventProcessor) | ⚠️ Partial (already uses EventProcessor) |
| **PlotManager Composition** | ✅ Implemented | ✅ Highly Applicable | ❌ N/A (no plotting) |
| **PerformanceMonitor** | ✅ Implemented | ✅ Highly Applicable | ✅ Highly Applicable |
| **AnalysisHelpers** | ✅ Implemented | ✅ Highly Applicable | ✅ Highly Applicable (BinHelpers!) |

---

### Shared Infrastructure Candidates

**Ready for Extraction** (~830 lines):

1. **config/config_loader.py** (76 lines)
   - Reusable by: MRCO, tmo-preproc
   - Benefit: Consistent YAML config across all codebases

2. **detector_manager.py** (214 lines)
   - Reusable by: MRCO, tmo-preproc
   - Benefit: Runtime detector discovery, better error messages

3. **performance_monitor.py** (289 lines)
   - Reusable by: MRCO, tmo-preproc
   - Benefit: Visibility into bottlenecks

4. **analysis_helpers.py** (251 lines)
   - Reusable by: MRCO, tmo-preproc
   - Benefit: DRY principle, especially BinHelpers for tmo-preproc

5. **accumulator_manager.py** (331 lines - partial)
   - Reusable by: MRCO
   - NOT applicable to: tmo-preproc (uses OutProdStreamer)

6. **Plot managers** (base classes ~150 lines)
   - Reusable by: MRCO, DREAM
   - NOT applicable to: tmo-preproc

---

## Next Steps

See companion document: **ARCHITECTURE_MIGRATION_PLAN.md**

