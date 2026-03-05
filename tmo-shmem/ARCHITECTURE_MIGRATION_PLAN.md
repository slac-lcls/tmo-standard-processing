# TMO Architecture Migration Plan

**Date**: 2025-10-29
**Goal**: Scale MBES architecture to MRCO and tmo-preproc, then refactor to pipeline-based architecture
**Approach**: Pragmatic incremental migration with future pipeline vision
**Companion Document**: ARCHITECTURE_CURRENT_STATE.md

---

## Table of Contents

1. [Migration Strategy](#migration-strategy)
2. [Phase 1: Shared Infrastructure Library](#phase-1-shared-infrastructure-library)
3. [Phase 2: MBES Migration to Common](#phase-2-mbes-migration-to-common)
4. [Phase 3: MRCO Modernization](#phase-3-mrco-modernization)
5. [Phase 4: tmo-preproc Modernization](#phase-4-tmo-preproc-modernization)
6. [Phase 5: Pipeline-Based Architecture Refactor](#phase-5-pipeline-based-architecture-refactor)
7. [Testing Strategy](#testing-strategy)
8. [Rollback Plan](#rollback-plan)
9. [Success Metrics](#success-metrics)

---

## Migration Strategy

### Overall Approach

**Phases 1-4**: Migrate to current MBES architecture (detector-oriented)
- **Rationale**: Straightforward, well-understood patterns from MBES
- **Benefit**: Immediate code reduction and consistency
- **Risk**: Low - MBES architecture already validated

**Phase 5**: Refactor to pipeline-based architecture (stage-oriented)
- **Rationale**: Requires architectural decisions, better done after stabilization
- **Benefit**: Long-term maintainability, lineage tracking, feature store readiness
- **Risk**: Medium - new patterns, but all code already using shared infrastructure

### Guiding Principles

1. **Quick Wins First**: MRCO and tmo-preproc use proven MBES patterns
2. **Extract Before Migrate**: Create shared library first
3. **No Regression**: Each phase delivers working code
4. **Design Time for Pipelines**: Phase 5 gets proper architectural planning
5. **Incremental Value**: Each phase independently valuable

### Timeline Estimate

- **Phase 1**: 3-4 days (shared library extraction)
- **Phase 2**: 2-3 days (MBES migration validation)
- **Phase 3**: 5-7 days (MRCO refactoring)
- **Phase 4**: 4-5 days (tmo-preproc modernization)
- **Phase 5**: 10-15 days (pipeline architecture design + implementation)
- **Total**: 24-34 days (~5-7 weeks)

---

## Phase 1: Shared Infrastructure Library

### Goal
Extract reusable components from MBES into `tmo-shmem/common/` directory for use by all codebases.

### Deliverables

```
tmo-shmem/common/
├── __init__.py
├── config_loader.py          (76 lines from mbes)
├── detector_manager.py       (214 lines from mbes)
├── performance_monitor.py    (289 lines from mbes)
├── analysis_helpers.py       (251 lines from mbes)
├── accumulator_manager.py    (331 lines from mbes)
├── plot_managers/
│   ├── __init__.py
│   ├── base.py              (PlotManager base class)
│   ├── atm.py               (ATMPlotManager)
│   ├── hsd.py               (HSDPlotManager)
│   ├── fzp.py               (FZPPlotManager)
│   └── basic.py             (BasicPlotManager)
└── README.md                (Usage documentation)
```

### Step-by-Step Tasks

#### Task 1.1: Create Directory Structure
```bash
cd /sdf/scratch/users/a/ajshack/tmo-shmem
mkdir -p common/plot_managers
touch common/__init__.py
touch common/plot_managers/__init__.py
```

#### Task 1.2: Extract config_loader.py
**Source**: `mbes/config/config_loader.py`
**Destination**: `common/config_loader.py`

**Changes Required**:
- Update import paths (if any relative imports)
- Add comprehensive docstrings with usage examples
- Add validation for required config fields

**Validation**:
```python
from common.config_loader import ConfigLoader
config = ConfigLoader.from_yaml('mbes/config/user_config.yaml')
assert config.experiment.name == 'mbes'
```

#### Task 1.3: Extract detector_manager.py
**Source**: `mbes/detector_manager.py`
**Destination**: `common/detector_manager.py`

**Changes Required**:
- Ensure no MBES-specific hardcoding
- Parameterize any experiment-specific logic
- Add comprehensive docstrings

**Key Classes**:
- `AdaptiveDetectorManager`
- `DetectorCapability`
- `SafeDetector`

#### Task 1.4: Extract performance_monitor.py
**Source**: `mbes/performance_monitor.py`
**Destination**: `common/performance_monitor.py`

**Changes Required**: None expected (already generic)

**Key Classes**:
- `PerformanceLogger`
- `PerformanceTimer`
- `EventHandlerTiming`

#### Task 1.5: Extract analysis_helpers.py
**Source**: `mbes/analysis_helpers.py`
**Destination**: `common/analysis_helpers.py`

**Changes Required**:
- Ensure all helper classes are experiment-agnostic
- Add unit tests for critical functions

**Key Classes**:
- `BinHelpers`
- `ConfigHelpers`
- `EventCodeHelpers`
- `EfficientEventAccumulator`

#### Task 1.6: Extract accumulator_manager.py
**Source**: `mbes/accumulator_manager.py`
**Destination**: `common/accumulator_manager.py`

**Changes Required**:
- Ensure detector-agnostic accumulation logic
- Parameterize any MBES-specific accumulators

**Note**: This is for real-time analysis only. tmo-preproc uses OutProdStreamer (not migrating in Phase 4).

#### Task 1.7: Extract Plot Managers
**Source**: `mbes/event_handler.py` (extract classes)
**Destination**: `common/plot_managers/*.py`

**Files to Create**:

1. **base.py**: `PlotManager` base class
```python
class PlotManager:
    """Base class for all plot managers"""
    def __init__(self, config):
        self.config = config
        self.plots = {}

    def update_plots(self, data):
        """Override in subclasses"""
        raise NotImplementedError

    def _create_plot(self, name, **kwargs):
        """Helper to create psmon plot"""
        # Common plot creation logic
```

2. **atm.py**: `ATMPlotManager`
3. **hsd.py**: `HSDPlotManager`
4. **fzp.py**: `FZPPlotManager`
5. **basic.py**: `BasicPlotManager`

#### Task 1.8: Create common/__init__.py
```python
"""
TMO Shared Analysis Infrastructure

Provides reusable components for real-time analysis and preprocessing:
- Configuration loading (YAML-based)
- Detector discovery and management
- Performance monitoring
- Analysis utilities
- Accumulator management (real-time analysis)
- Plot managers (real-time analysis)
"""

from .config_loader import ConfigLoader
from .detector_manager import AdaptiveDetectorManager, DetectorCapability, SafeDetector
from .performance_monitor import PerformanceLogger, PerformanceTimer
from .analysis_helpers import BinHelpers, ConfigHelpers, EventCodeHelpers
from .accumulator_manager import AccumulatorManager

__all__ = [
    'ConfigLoader',
    'AdaptiveDetectorManager',
    'DetectorCapability',
    'SafeDetector',
    'PerformanceLogger',
    'PerformanceTimer',
    'BinHelpers',
    'ConfigHelpers',
    'EventCodeHelpers',
    'AccumulatorManager',
]
```

#### Task 1.9: Create Documentation
**File**: `common/README.md`

**Contents**:
- Purpose of shared library
- Usage examples for each component
- Import patterns
- Migration guide for legacy code

**Example Section**:
```markdown
## Configuration Loading

The `ConfigLoader` provides YAML-based configuration with nested attribute access.

### Basic Usage

```python
from common.config_loader import ConfigLoader

# Load from directory (loads user_config.yaml, expert_config.yaml, display_config.yaml)
config = ConfigLoader.from_yaml_dir('mbes/config')

# Access nested values with dot notation
roi = config.detectors.atm.roi
channels = config.detectors.hsd.channels
```

### YAML Structure

```yaml
# user_config.yaml
detectors:
  atm:
    enabled: true
    roi: [500, 1500]
```
```

#### Task 1.10: Add Unit Tests
**Directory**: `common/tests/`

**Test Files**:
- `test_config_loader.py`
- `test_detector_manager.py`
- `test_analysis_helpers.py`
- `test_accumulator_manager.py`

**Example Test**:
```python
# common/tests/test_analysis_helpers.py
import pytest
import numpy as np
from common.analysis_helpers import BinHelpers

def test_bin_helpers_create_bins():
    edges = BinHelpers.create_bins([0, 1, 2, 3, 4])
    assert len(edges) == 5
    assert edges[0] == 0
    assert edges[-1] == 4

def test_bin_helpers_find_bin_index():
    edges = np.array([0, 1, 2, 3, 4])

    assert BinHelpers.find_bin_index(0.5, edges) == 0
    assert BinHelpers.find_bin_index(1.5, edges) == 1
    assert BinHelpers.find_bin_index(3.5, edges) == 3

    # Out of range
    assert BinHelpers.find_bin_index(-1, edges) == -1
    assert BinHelpers.find_bin_index(5, edges) == -1
```

**Run Tests**:
```bash
cd /sdf/scratch/users/a/ajshack/tmo-shmem
pytest common/tests/ -v
```

### Validation Criteria

- [ ] All files extracted with no syntax errors
- [ ] Unit tests pass for critical components
- [ ] Documentation complete with examples
- [ ] No MBES-specific hardcoding in common/
- [ ] Code review approved

### Git Workflow

```bash
git checkout -b feature/shared-infrastructure-library
# Extract files
git add common/
git commit -m "feat: create shared infrastructure library

- Extract config_loader from mbes
- Extract detector_manager from mbes
- Extract performance_monitor from mbes
- Extract analysis_helpers from mbes
- Extract accumulator_manager from mbes
- Extract plot_managers from mbes
- Add unit tests and documentation

Refs #<issue-number>"
git push origin feature/shared-infrastructure-library
# Create PR for review
```

---

## Phase 2: MBES Migration to Common

### Goal
Update MBES to import from `common/` instead of local files, proving the shared library works.

### Deliverables

- MBES imports updated to use `common/`
- Original mbes files removed (now in common/)
- MBES analysis runs successfully with no regressions

### Step-by-Step Tasks

#### Task 2.1: Update mbes/online_analysis.py Imports
```python
# OLD
from detector_manager import AdaptiveDetectorManager
from accumulator_manager import AccumulatorManager
from performance_monitor import PerformanceLogger
from analysis_helpers import BinHelpers

# NEW
from common.detector_manager import AdaptiveDetectorManager
from common.accumulator_manager import AccumulatorManager
from common.performance_monitor import PerformanceLogger
from common.analysis_helpers import BinHelpers
```

#### Task 2.2: Update mbes/event_handler.py Imports
```python
# OLD
from detector_manager import SafeDetector
from performance_monitor import EventHandlerTiming
# (internal plot manager classes)

# NEW
from common.detector_manager import SafeDetector
from common.performance_monitor import EventHandlerTiming
from common.plot_managers import (
    ATMPlotManager,
    HSDPlotManager,
    FZPPlotManager,
    BasicPlotManager
)
```

#### Task 2.3: Update mbes/event_processor.py Imports
```python
# OLD
from analysis_helpers import ConfigHelpers

# NEW
from common.analysis_helpers import ConfigHelpers
```

#### Task 2.4: Update Config Loading
```python
# OLD
from config.config_loader import ConfigLoader

# NEW
from common.config_loader import ConfigLoader
```

#### Task 2.5: Remove Redundant Files
```bash
# Files now in common/, remove from mbes/
rm mbes/detector_manager.py
rm mbes/accumulator_manager.py
rm mbes/performance_monitor.py
rm mbes/analysis_helpers.py
rm mbes/config/config_loader.py
# Note: Keep config YAML files!
```

#### Task 2.6: Run Test Analysis
**Execution**:
```bash
# On psana node with test run
cd /sdf/scratch/users/a/ajshack/tmo-shmem
# Get available run number for testing
# mpirun -n 4 python mbes/online_analysis.py --exp <exp> --run <run> --max-events 1000
```

**Validation**:
- [ ] No import errors
- [ ] Detector discovery works
- [ ] Accumulation works
- [ ] Psmon plots appear
- [ ] Performance logging works
- [ ] Results match original MBES output

#### Task 2.7: Compare Output
```bash
# Run old MBES (before migration) - from git tag
git checkout main
# Run test and save output
mpirun -n 4 python mbes/online_analysis.py ... > old_output.log 2>&1

# Run new MBES (after migration)
git checkout feature/mbes-uses-common
mpirun -n 4 python mbes/online_analysis.py ... > new_output.log 2>&1

# Compare (ignore timing differences)
diff old_output.log new_output.log
# Should show identical detector discovery, accumulation, etc.
```

### Validation Criteria

- [ ] MBES imports from common/ successfully
- [ ] No regressions in functionality
- [ ] Test run completes successfully
- [ ] Psmon plots identical to pre-migration
- [ ] Performance metrics similar to pre-migration
- [ ] Code review approved

### Git Workflow

```bash
git checkout -b feature/mbes-uses-common
# Update imports, remove redundant files
git add mbes/
git commit -m "refactor: migrate mbes to use shared infrastructure

- Update imports to common/ library
- Remove duplicate files (now in common/)
- Validate no regressions with test run

Refs #<issue-number>"
git push origin feature/mbes-uses-common
# Create PR, wait for review and CI
# Merge only after validation
```

---

## Phase 3: MRCO Modernization

### Goal
Refactor MRCO to adopt MBES architecture patterns using the shared infrastructure library.

### Scope

1. **Replace detector dictionary** with AdaptiveDetectorManager
2. **Convert config_analysis.py** to YAML
3. **Replace manual accumulation** with AccumulatorManager
4. **Extract plot managers** from monolithic callback
5. **Add performance monitoring**
6. **Add analysis helpers**

### Expected Impact

- `online_analysis.py`: 583 lines → ~350 lines (**40% reduction**)
- `event_handler.py`: 889 lines → ~500 lines (**44% reduction**)
- Total reduction: ~622 lines
- Improved maintainability, testability, and consistency with MBES

### Step-by-Step Tasks

#### Task 3.1: Create MRCO Config YAMLs

**File**: `mrco/config/user_config.yaml`
```yaml
experiment:
  name: mrco
  run_number: null  # Set via command line

detectors:
  atm:
    enabled: true
    roi: [500, 1500]

  mrco_hsd:
    enabled: true
    channels: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]
    roi: [0, 50000, 1]

  mbes_hsd:
    enabled: true
    channels: [0, 1]  # inner, outer
    roi: [0, 50000, 1]

  gmd:
    enabled: true

  xgmd:
    enabled: true

correlations:
  atm_eheight:
    - xgmd_energy
    - gmd_energy

  mrco_ports:
    - xgmd_energy
    - gmd_energy

  mbes_inner:
    - xgmd_energy

  mbes_outer:
    - xgmd_energy

scan:
  enabled: true
  update_interval: 10  # events
```

**File**: `mrco/config/expert_config.yaml`
```yaml
hit_finding:
  atm:
    prominence: 20
    height: 15

  mrco:
    prominence: 15
    height: 10

  mbes:
    inner:
      prominence: 22
      height: 15
    outer:
      prominence: 30
      height: 20

accumulation:
  chunk_size: 100
  clear_interval: 1000
  callback_interval: 100

performance:
  log_interval: 500  # events
  enable_timing: true
```

**File**: `mrco/config/display_config.yaml`
```yaml
plots:
  atm_image:
    xlim: null
    ylim: null
    colormap: viridis

  mrco_tof:
    xlim: [0, 50000]
    ylim: [0, null]
    colors: tab20  # 16 channels

  correlations:
    xlim: null
    ylim: null
    colormap: RdBu_r

  scan:
    show_progress: true
    update_lines: true
```

**Conversion Reference**:
| config_analysis.py | YAML |
|--------------------|------|
| `cnfg.atm_roi` | `detectors.atm.roi` |
| `cnfg.hsd_slct` | `detectors.mrco_hsd.channels` |
| `cnfg.callback_interval` | `accumulation.callback_interval` |

#### Task 3.2: Update mrco/online_analysis.py - Detector Discovery

**Remove** (lines 61-100): Hardcoded detector dictionary

**Add** (after imports):
```python
from common.config_loader import ConfigLoader
from common.detector_manager import AdaptiveDetectorManager
from common.performance_monitor import PerformanceLogger, PerformanceTimer
from common.accumulator_manager import AccumulatorManager
from common.analysis_helpers import BinHelpers, ConfigHelpers

# Load config
config = ConfigLoader.from_yaml_dir('mrco/config')

# Performance monitoring
perf_logger = PerformanceLogger(rank)

# Inside run loop
detector_manager = AdaptiveDetectorManager(run, config)
available_detectors = detector_manager.discover_available_detectors()

if rank == 0:
    print(f"Discovered detectors: {list(available_detectors.keys())}")
```

#### Task 3.3: Update mrco/online_analysis.py - AccumulatorManager

**Remove** (lines 266-303): Manual accumulator creation
**Remove** (lines 401-532): Manual accumulation and callback prep

**Add**:
```python
# After detector discovery
accumulator_mgr = AccumulatorManager(config, available_detectors)

# In event loop (replace ~115 lines with ~5 lines)
with PerformanceTimer(perf_logger, "process_event"):
    processed_data = process_event_data(evt, available_detectors)

with PerformanceTimer(perf_logger, "accumulation"):
    accumulator_mgr.accumulate(processed_data)

# Callback
if event_count % config.accumulation.callback_interval == 0:
    callback_data = accumulator_mgr.prepare_callback_data()
    smd.event(callback_data)
    if config.accumulation.clear_interval:
        accumulator_mgr.clear_accumulators()
```

#### Task 3.4: Create mrco/event_processor.py

**New File**: `mrco/event_processor.py`

```python
"""
MRCO-specific event processing

Multi-port MRCO detector with 16 channels
"""
from tmo_utils.tmo_analyzers import EventProcessor
from common.analysis_helpers import ConfigHelpers

class MRCOProcessor:
    """Process MRCO 16-channel time-of-flight data"""

    def __init__(self, atm_analyzer, hsd_hitfinder, config):
        self.atm_analyzer = atm_analyzer
        self.hsd_hitfinder = hsd_hitfinder
        self.config = config

        # Reuse tmo_utils EventProcessor for hit-finding
        self.event_processor = EventProcessor(
            atm_analyzer=atm_analyzer,
            hsd_hitfind_analyzer=hsd_hitfinder,
            hsd_chans=config.detectors.mrco_hsd.channels,
            # ... other params
        )

    def process(self, evt_data):
        """
        Process MRCO event

        Returns dict with keys:
        - mrco_port_{i}_tof: Histogram for each port
        - atm_eheight: ATM edge height (if enabled)
        - hits_per_shot: Total hits across ports
        """
        # Use EventProcessor for heavy lifting
        processed = self.event_processor.process_smd_dict(evt_data)

        # MRCO-specific post-processing
        results = {}
        for i, channel in enumerate(self.config.detectors.mrco_hsd.channels):
            if 'var_hsd_hf_times' in processed:
                tof_hist, _ = np.histogram(
                    processed['var_hsd_hf_times'][channel],
                    bins=self.config.detectors.mrco_hsd.roi
                )
                results[f'mrco_port_{i}_tof'] = tof_hist

        if 'atm_eheight' in processed:
            results['atm_eheight'] = processed['atm_eheight']

        results['hits_per_shot'] = sum(len(processed['var_hsd_hf_times'][ch])
                                       for ch in self.config.detectors.mrco_hsd.channels)

        return results
```

#### Task 3.5: Create Plot Managers for MRCO

**New File**: `common/plot_managers/mrco.py`

```python
"""
MRCO-specific plot managers
"""
from .base import PlotManager
import psana.psmon as psmon

class MRCOPlotManager(PlotManager):
    """
    Manages plots for 16-channel MRCO detector

    Plots:
    - Multi-panel time-of-flight (16 subplots)
    - Hit rate per port
    - Correlations with GMD/XGMD
    """

    def __init__(self, config):
        super().__init__(config)
        self.num_ports = len(config.detectors.mrco_hsd.channels)
        self._setup_mrco_plots()

    def _setup_mrco_plots(self):
        """Create MRCO-specific plots"""
        # Multi-panel TOF
        self.plots['mrco_tof_multi'] = psmon.MultiPlot(
            self.num_ports,
            title='MRCO Multi-Port TOF'
        )

        # Hit rate
        self.plots['mrco_hit_rate'] = psmon.XYPlot(
            title='MRCO Hit Rate per Port',
            xlabel='Port Number',
            ylabel='Hits/Shot'
        )

    def update_plots(self, data):
        """Update MRCO plots with new data"""
        # Update multi-panel TOF
        for i in range(self.num_ports):
            if f'mrco_port_{i}_tof' in data:
                self.plots['mrco_tof_multi'].set(
                    i,
                    data[f'mrco_port_{i}_tof']
                )

        # Update hit rate
        hit_rates = [data.get(f'mrco_port_{i}_hits', 0)
                     for i in range(self.num_ports)]
        self.plots['mrco_hit_rate'].set(
            range(self.num_ports),
            hit_rates
        )

        self.publish_plots()
```

#### Task 3.6: Update mrco/event_handler.py

**Remove**: Monolithic callback (~738 lines)

**Replace with**:
```python
from common.plot_managers import (
    ATMPlotManager,
    BasicPlotManager
)
from common.plot_managers.mrco import MRCOPlotManager
from common.performance_monitor import EventHandlerTiming

class EventHandler:
    def __init__(self, config, available_detectors):
        self.config = config
        self.timing = EventHandlerTiming()

        # Compose plot managers based on available detectors
        self.plot_managers = []

        if 'mrco_hsd' in available_detectors:
            self.plot_managers.append(MRCOPlotManager(config))

        if 'atm' in available_detectors:
            self.plot_managers.append(ATMPlotManager(config))

        # Always include basic plots
        self.plot_managers.append(BasicPlotManager(config))

    def callback_smd(self, data):
        """
        Callback for plotting

        Now ~50 lines instead of 738!
        """
        self.timing.update()

        # Delegate to specialized managers
        for manager in self.plot_managers:
            manager.update_plots(data)

        # Update rate display
        if self.timing.should_update_rate():
            rate = self.timing.get_event_rate()
            print(f"Event rate: {rate:.1f} Hz")
```

#### Task 3.7: Add Performance Monitoring

**In mrco/online_analysis.py**:
```python
# After event loop
if rank == 0:
    perf_logger.print_summary()
    # Output:
    # === Performance Summary ===
    # detector_reading: 12.3 ms avg (10234 calls)
    # event_processing: 5.7 ms avg (10234 calls)
    # accumulation: 0.8 ms avg (10234 calls)
    # callback: 45.2 ms avg (102 calls)
    # Total event rate: 850 Hz
```

#### Task 3.8: Update Imports and Remove Old Code

**Summary of Changes**:
- Delete `config_analysis.py` (replaced by YAML)
- Update all imports to use `common/`
- Remove manual accumulator code
- Remove hardcoded detector dictionary
- Keep detector reading logic (still needs psana calls)

### Validation Criteria

- [ ] MRCO config converted to YAML correctly
- [ ] Detector discovery works for MRCO detectors
- [ ] AccumulatorManager handles 16-channel MRCO
- [ ] Plot managers display correctly in psmon
- [ ] Performance monitoring shows bottlenecks
- [ ] Test run produces same results as legacy MRCO
- [ ] Code review approved

### Git Workflow

```bash
git checkout -b feature/mrco-modernization
# Incremental commits:
git commit -m "feat(mrco): add YAML configuration"
git commit -m "refactor(mrco): adopt detector discovery"
git commit -m "refactor(mrco): adopt AccumulatorManager"
git commit -m "feat(mrco): add plot managers"
git commit -m "feat(mrco): add performance monitoring"
git push origin feature/mrco-modernization
# PR with detailed testing notes
```

---

## Phase 4: tmo-preproc Modernization

### Goal
Modernize tmo-preproc with applicable patterns from shared infrastructure (config, detector discovery, performance monitoring, helpers).

### Scope

**Applicable**:
1. YAML configuration (replace importlib)
2. Detector discovery (better error messages)
3. Performance monitoring (identify bottlenecks)
4. Analysis helpers (especially BinHelpers)

**NOT Applicable in Phase 4**:
- AccumulatorManager (uses OutProdStreamer from tmo_utils)
- Plot managers (no plotting in preprocessing)

**Note**: Phase 5 will introduce pipeline architecture which WILL affect preprocessing.

### Expected Impact

- Cleaner configuration management
- Better error messages for missing detectors
- Visibility into performance bottlenecks
- Reduced binning logic: ~125 lines → ~40 lines (**68% reduction**)

### Step-by-Step Tasks

#### Task 4.1: Create YAML Configs for Preprocessing

**File**: `tmo-preproc/configs/general_config.yaml`
```yaml
# Replace configs/general_config.py

experiment:
  name: tmolw6523  # changeme per experiment
  endstation: mbes  # mbes, mrco, dream

paths:
  droot: /sdf/data/lcls/ds/tmo
  scratch_op: scratch/op
  scantab: results/scantab

psana:
  PS_SRV_NODES: 1
  PS_EB_NODES: 1
  live_mode: false

detectors:
  FZP_roi: [500, 1300]

atm:
  enabled: true
  roi: [500, 1500]
  pix2fs: 5.2
  pix0: 1024

event_codes:
  duck_seq:
    - [evr, 280]
    - [evr, 282]
    - [dest, 4]
  goose_seq:
    - [evr, 281]
    - [evr, 282]
    - [dest, 4]

performance:
  memory_check_interval: 1000
  print_interval: 1000
```

**File**: `tmo-preproc/configs/op_mbes_config.yaml`
```yaml
# Replace configs/op_mbes_config.py

experiment:
  suffix: ""  # Added to output filename

detectors:
  ETOF_roi: [0, 50000, 1]
  ITOF_roi: [0, 10000]

outer_product:
  keymap:
    A: fzp
    B: hsd_in_0
    D: hsd_out_1
    G: gmd

  regnames:
    - A
    - B
    - D
    - G
    - AtA
    - AtB
    - AtD
    - BtB
    - BtD
    - DtD
    - GtG
    - GtB
    - GtD

  dims:
    fzp: 800
    hsd_in_0: 50000
    hsd_out_1: 50000
    gmd: 1

  chunk_size: 100

binning:
  bin_type: gmd  # gmd, xgmd, lxt, motor_name, None
  bins: [null, null, 10]  # [min, max, nbins] or null for auto
  evrs: 0  # 0=no goose, 1=single goose, 2=multiple goose
  folds_num: 1  # Cross-validation folds

fzp:
  reject_roi: [600, 1200]  # Reject shots with bad FZP in this range

hit_finding:
  read_raw: false  # true=raw waveforms, false=FEX peaks
  hf_cnfg:
    height: 20
    prominence: 15
```

#### Task 4.2: Update op.py - Configuration Loading

**Add to imports** (top of file):
```python
import sys
sys.path.insert(0, '/sdf/scratch/users/a/ajshack/tmo-shmem')  # Add tmo-shmem to path

from common.config_loader import ConfigLoader
```

**Remove** (lines 28-30, 299-300):
```python
# DELETE
import importlib
gen_cnfg = importlib.import_module('configs.general_config')
cnfg = importlib.import_module(cnfg_path)
```

**Add**:
```python
# Early in script (after argparse)
gen_cnfg = ConfigLoader.from_yaml('configs/general_config.yaml')

# Determine which config to load based on endstation
cnfg_name = f'op_{gen_cnfg.experiment.endstation}_config'
if ARGS.config:
    cnfg_name += f'_{ARGS.config}'
cnfg = ConfigLoader.from_yaml(f'configs/{cnfg_name}.yaml')

# Access with dot notation
EXPNAME = gen_cnfg.experiment.name
FZP_roi = gen_cnfg.detectors.FZP_roi
```

**Benefits**:
- No runtime `importlib` imports
- IDE autocomplete works
- Easier for users to edit configs
- Version control friendly

#### Task 4.3: Update op.py - Detector Discovery

**Add to imports**:
```python
from common.detector_manager import AdaptiveDetectorManager
```

**Add** (after run starts, around line 717):
```python
for run in ds.runs():
    # Add detector discovery
    detector_manager = AdaptiveDetectorManager(run, gen_cnfg)
    available_detectors = detector_manager.discover_available_detectors()

    if rank == 0:
        print(f"Discovered detectors: {list(available_detectors.keys())}")

    # Validate required detectors
    fzp_det_name = 'fzp_piranha' if int(EXPNAME[-2:]) >= 25 else 'tmo_fzppiranha'
    required = [fzp_det_name, 'gmd', 'xgmd', 'timing']

    for det in required:
        if det not in available_detectors:
            raise RuntimeError(
                f"Required detector '{det}' not found in run {RUNNUM}. "
                f"Available: {list(available_detectors.keys())}"
            )

    # Continue with processing...
```

**Benefits**:
- Fail-fast with clear error messages
- Better than current `if fzpspec is None: continue` pattern
- Validates at start of run, not deep in event loop

#### Task 4.4: Update op.py - Performance Monitoring

**Add to imports**:
```python
from common.performance_monitor import PerformanceLogger, PerformanceTimer
```

**Add**:
```python
perf_logger = PerformanceLogger(rank)

# In event loop (around line 784)
for nev, evt in enumerate(run.events()):
    with PerformanceTimer(perf_logger, "event_total"):

        with PerformanceTimer(perf_logger, "detector_reading"):
            fzpspec = fzpr.raw.raw(evt)
            gmd = gmdr.raw.milliJoulesPerPulse(evt)
            xgmd = xgmdr.raw.milliJoulesPerPulse(evt)
            # ... other detectors

        with PerformanceTimer(perf_logger, "event_processing"):
            evt_data = evt_processors[detector_name].process_smd_dict(evt_data_raw)

        with PerformanceTimer(perf_logger, "binning"):
            if BIN:
                binidx = calc_binidx(bindet, evt, BINEDGES)

        with PerformanceTimer(perf_logger, "accumulation"):
            opstreams[binidx].run(evt_data)

    # Log rate periodically
    if (nev + 1) % gen_cnfg.performance.print_interval == 0:
        if rank == 0:
            perf_logger.log_event_rate()

# After event loop
if rank == 0:
    perf_logger.print_summary()
    # Output shows which operation is slowest
```

**Benefits**:
- Identify bottlenecks (hit-finding? binning? I/O?)
- Quantify impact of optimizations
- Memory tracking at bin instantiation (already partially done)

#### Task 4.5: Refactor Binning Logic with BinHelpers

**Add to imports**:
```python
from common.analysis_helpers import BinHelpers
```

**Current** (lines 364-489, ~125 lines): Complex if-elif chains for GMD/motor/LXT binning

**New** (~40 lines):
```python
# Replace 125 lines with structured approach
binning_configs = []

for bintype, bin_params in zip(bintypes, bins):
    bin_config = BinHelpers.create_binning_config(
        bintype=bintype,
        bin_params=bin_params,
        scantab_path=get_scantab_fpath() if bintype not in ['None', None] else None,
        evr_mode=cnfg.binning.evrs,
        goose_code=gen_cnfg.event_codes.goose_seq[0][1] if cnfg.binning.evrs > 0 else None,
        opconfig=opconfig
    )
    binning_configs.append(bin_config)

# Extract bin edges and calculator functions
BINEDGES = [bc['edges'] for bc in binning_configs]
calc_binidxs = [bc['calculator'] for bc in binning_configs]
n_bins = [bc['n_bins'] for bc in binning_configs]
```

**Extend BinHelpers** in `common/analysis_helpers.py`:
```python
class BinHelpers:
    @staticmethod
    def create_binning_config(bintype, bin_params, scantab_path=None,
                              evr_mode=0, goose_code=None, opconfig=None):
        """
        Unified binning configuration

        Args:
            bintype: 'gmd', 'xgmd', 'motor_name', or None
            bin_params: (min, max, nbins) or (None, None, nbins) for auto
            scantab_path: Path to scantab H5 file (if needed)
            evr_mode: 0=no goose, 1=single goose, 2=multiple goose
            goose_code: EVR code for goose events
            opconfig: Outer product config dict (updated with bindet if needed)

        Returns:
            dict with keys:
                - 'edges': Bin edges array
                - 'calculator': Function(bindet, evt, binedges) -> bin_index
                - 'n_bins': Number of bins
        """
        # Import bindefs for compatibility (will be refactored in Phase 5)
        import sys
        sys.path.insert(0, '/sdf/scratch/users/a/ajshack/tmo-preproc')
        import bindefs

        if bintype in ['gmd', 'xgmd']:
            return BinHelpers._create_intensity_binning(
                bintype, bin_params, scantab_path, evr_mode, goose_code, opconfig, bindefs
            )
        elif bintype is None or bintype == 'None':
            return BinHelpers._create_evr_binning(evr_mode, goose_code, opconfig, bindefs)
        else:
            return BinHelpers._create_motor_binning(
                bintype, bin_params, scantab_path, evr_mode, goose_code, opconfig, bindefs
            )

    @staticmethod
    def _create_intensity_binning(bintype, bin_params, scantab_path, evr_mode, goose_code, opconfig, bindefs):
        """Helper for GMD/XGMD binning - consolidates lines 396-434 from op.py"""
        from functools import partial

        # Check/update opconfig
        if opconfig is not None:
            opconfig = bindefs.check_bindet(opconfig=opconfig, vars=['timing', 'scan'], bintype=bintype)

        # Determine bin edges
        min_val, max_val, nbins = bin_params

        if min_val is None and max_val is None:
            # Auto quantile binning
            if nbins is None:
                nbins = 10
            binedges_temp = bindefs.prep_quantile_binedges(scantab_path, det=f'{bintype}_mj', num_bins=nbins)
        elif min_val is not None and max_val is not None:
            # Manual binning
            binedges_temp = bindefs.prep_manual_binedges(bin_info=bin_params)
        else:
            raise RuntimeError(f'Invalid bin_params for {bintype}: {bin_params}')

        # Add EVR binning if requested
        if evr_mode == 1:
            binedges_temp = bindefs.add_goose_single(binedges=binedges_temp)
            calculator = partial(bindefs.calc_goose_single_binidx, det=bintype, goose_code=goose_code)
            n_bins = len(binedges_temp) - 1
        elif evr_mode > 1:
            binedges_temp = bindefs.add_goose_multiple(binedges=binedges_temp)
            calculator = partial(bindefs.calc_goose_multiple_binidx, det=bintype, goose_code=goose_code)
            n_bins = len(binedges_temp) - 2
        else:
            calculator = partial(bindefs.calc_binidx, det=bintype)
            n_bins = len(binedges_temp) - 1

        return {
            'edges': binedges_temp,
            'calculator': calculator,
            'n_bins': n_bins
        }

    @staticmethod
    def _create_evr_binning(evr_mode, goose_code, opconfig, bindefs):
        """Helper for EVR-only binning - consolidates lines 437-453 from op.py"""
        from functools import partial

        if evr_mode == 0:
            # No binning
            if opconfig is not None and 'bindet' not in opconfig:
                opconfig['bindet'] = []
            return {
                'edges': None,
                'calculator': None,
                'n_bins': None
            }
        elif evr_mode == 1:
            # Single goose binning
            if opconfig is not None:
                opconfig = bindefs.check_bindet(opconfig=opconfig, vars=['timing'])
            binedges = bindefs.prep_goose_only_binedges()
            calculator = partial(bindefs.calc_goose_only_binidx, goose_code=goose_code)
            return {
                'edges': binedges,
                'calculator': calculator,
                'n_bins': len(binedges) - 1
            }
        else:
            raise RuntimeError(f'Invalid evr_mode for None bintype: {evr_mode}')

    @staticmethod
    def _create_motor_binning(motor_name, bin_params, scantab_path, evr_mode, goose_code, opconfig, bindefs):
        """Helper for motor position binning - consolidates lines 456-487 from op.py"""
        from functools import partial

        # Check/update opconfig
        if opconfig is not None:
            opconfig = bindefs.check_bindet(opconfig=opconfig, vars=['timing','scan'], bintype=motor_name)

        # Get bin edges from scantab
        min_val, max_val, nbins = bin_params

        if min_val is None and max_val is None:
            if nbins is None:
                # Auto from scantab
                binedges_temp = bindefs.prep_motor_binedges(scantab_path, motor_name)
            else:
                raise NotImplementedError('Quantile bins are not implemented for scanmotor')
        else:
            raise NotImplementedError('Manual bin edges not implemented for scan motor')

        # Add EVR binning if requested
        if evr_mode == 1:
            binedges_temp = bindefs.add_goose_single(binedges=binedges_temp)
            calculator = partial(bindefs.calc_goose_single_binidx, det=motor_name, goose_code=goose_code)
            n_bins = len(binedges_temp) - 1
        elif evr_mode > 1:
            binedges_temp = bindefs.add_goose_multiple(binedges=binedges_temp)
            calculator = partial(bindefs.calc_goose_multiple_binidx, det=motor_name, goose_code=goose_code)
            n_bins = len(binedges_temp) - 2
        else:
            calculator = partial(bindefs.calc_binidx, det=motor_name)
            n_bins = len(binedges_temp) - 1

        return {
            'edges': binedges_temp,
            'calculator': calculator,
            'n_bins': n_bins
        }
```

**Benefits**:
- 125 lines → ~40 lines in op.py
- Binning logic centralized (prepares for Phase 5 refactor)
- Easier to add new binning strategies
- Reusable across preprocessing scripts

#### Task 4.6: Update Other Preprocessing Scripts

**Files to Update**:
- `preproc_tab.py`
- `mrco_preproc_tab.py`
- `dream_preproc_tab.py`

**Changes**:
- Convert hardcoded configs to YAML (similar to op.py)
- Add detector discovery for early validation
- Add performance monitoring (optional for tabulation)

### Validation Criteria

- [ ] YAML configs load correctly
- [ ] Detector discovery validates required detectors
- [ ] Performance monitoring shows timing breakdown
- [ ] BinHelpers produces same bin edges as legacy code
- [ ] Test outer product run produces identical HDF5 output (bit-for-bit)
- [ ] Code review approved

### Git Workflow

```bash
cd /sdf/scratch/users/a/ajshack/tmo-preproc
git checkout -b feature/tmo-preproc-modernization

# Incremental commits
git commit -m "feat(preproc): add YAML configuration support"
git commit -m "feat(preproc): add detector discovery validation"
git commit -m "feat(preproc): add performance monitoring"
git commit -m "refactor(preproc): use BinHelpers for binning logic"

git push origin feature/tmo-preproc-modernization
# PR with validation results showing identical HDF5 output
```

---

## Phase 5: Pipeline-Based Architecture Refactor

### Goal
Refactor all codebases to use stage-based processing pipelines for maximum code reuse, lineage tracking, feature store readiness, and long-term maintainability.

### Strategic Vision

**Current State (After Phase 4)**:
- MBES, MRCO using detector-oriented processors
- tmo-preproc using EventProcessor from tmo_utils
- Some code duplication in processing logic

**Target State (After Phase 5)**:
- **Stage-based pipelines**: All processing as composable stages
- **Configuration-driven**: Pipelines defined in YAML
- **Lineage tracking**: Full provenance for every data product
- **Feature store ready**: Data products with metadata
- **Cataloging infrastructure**: Discover and reuse processing stages

### Why Pipeline Architecture?

#### Problem with Current Architecture

Even with detector processors, we still have:
- **Code duplication**: Baseline correction reimplemented per detector
- **Testing difficulty**: Hard to test processing logic in isolation
- **No provenance**: Can't trace exactly how data was processed
- **Inflexible**: Changing processing requires code changes
- **Not reusable**: Can't easily compose new pipelines

#### Pipeline Architecture Benefits

1. **True Code Reuse**
   - Write baseline correction once, use everywhere
   - Share feature extraction across detectors
   - Compose new detectors from existing stages

2. **Configuration-Driven Science**
   - Scientists modify pipelines in YAML without code changes
   - Try different processing strategies without redeployment
   - Version control captures analysis methodology

3. **Lineage Tracking**
   - Know exactly how every data point was processed
   - Reproduce results years later
   - Debug processing issues by inspecting stage outputs

4. **Feature Store Integration**
   - Data products automatically cataloged with metadata
   - Discover available features across experiments
   - Reuse features in ML pipelines

5. **Testing & Validation**
   - Each stage tested independently
   - Synthetic data validation
   - Easy to add quality checks between stages

### Architecture Overview

```
tmo-shmem/common/
├── processing/
│   ├── __init__.py
│   ├── stages/
│   │   ├── __init__.py
│   │   ├── base.py              # ProcessingStage ABC
│   │   ├── baseline.py          # Baseline correction strategies
│   │   ├── features.py          # Feature extraction (peaks, edges)
│   │   ├── filters.py           # Quality filters (SNR, prominence)
│   │   ├── transforms.py        # Unit conversions, ROI extraction
│   │   └── aggregation.py       # Histogramming, accumulation
│   │
│   ├── pipelines/
│   │   ├── __init__.py
│   │   ├── base.py              # ProcessingPipeline class
│   │   ├── builder.py           # Build from YAML config
│   │   └── lineage.py           # Provenance tracking
│   │
│   └── registry.py              # Stage discovery & cataloging
│
└── (existing: config_loader, detector_manager, etc.)
```

### Key Architectural Decisions to Make

Before implementing Phase 5, the following design decisions need to be made:

#### Decision 1: Stage Interface Design

**Question**: Should stages be stateful or stateless?

**Option A: Stateless Stages**
```python
class ProcessingStage(ABC):
    def process(self, data: np.ndarray) -> np.ndarray:
        """Pure function: input -> output"""
        pass
```
- **Pro**: Easy to parallelize, no side effects
- **Con**: Can't accumulate state (e.g., running statistics)

**Option B: Stateful Stages**
```python
class ProcessingStage(ABC):
    def __init__(self, **params):
        self.params = params
        self.state = {}  # Can accumulate statistics

    def process(self, data: np.ndarray) -> np.ndarray:
        """May update self.state"""
        pass
```
- **Pro**: Can implement adaptive algorithms (rolling baseline)
- **Con**: Harder to parallelize, must manage state carefully

**Recommendation**: **Stateful with explicit state management**
- Most processing needs some state (baseline estimation, running averages)
- Provide `.reset()` method to clear state between runs
- Document when state is updated

---

#### Decision 2: Data Format Between Stages

**Question**: What format should data flow between stages?

**Option A: NumPy arrays only**
```python
def process(self, data: np.ndarray) -> np.ndarray:
    pass
```
- **Pro**: Simple, fast, well-understood
- **Con**: Loses metadata (units, uncertainties, quality flags)

**Option B: Structured data objects**
```python
@dataclass
class StageData:
    values: np.ndarray
    metadata: Dict[str, Any]
    quality: np.ndarray  # Quality flags per point
    units: str

def process(self, data: StageData) -> StageData:
    pass
```
- **Pro**: Preserves metadata, enables quality tracking
- **Con**: More complex, overhead

**Option C: Xarray DataArrays**
```python
import xarray as xr

def process(self, data: xr.DataArray) -> xr.DataArray:
    # data.attrs contains metadata
    # data.coords contains dimensions
    pass
```
- **Pro**: Standard scientific data format, rich metadata
- **Con**: Learning curve, dependency

**Recommendation**: **Xarray DataArrays**
- Industry standard for scientific computing
- Built-in metadata, coordinates, units
- Easy conversion to/from NumPy
- Enables labeled dimensions (time, channel, energy)
- **Decision Point**: Confirm team familiarity with xarray

---

#### Decision 3: Lineage Tracking Granularity

**Question**: How much provenance do we track?

**Option A: Minimal (stage names + params)**
```python
lineage = [
    {'stage': 'BaselineCorrection', 'params': {'method': 'rolling', 'window': 50}},
    {'stage': 'EdgeDetector', 'params': {'sigma': 3}},
]
```
- **Pro**: Lightweight, easy to implement
- **Con**: Can't reproduce exact results (missing intermediate data)

**Option B: Full (stage + params + intermediate outputs)**
```python
lineage = [
    {
        'stage': 'BaselineCorrection',
        'params': {'method': 'rolling', 'window': 50},
        'input_hash': 'a1b2c3...',
        'output_hash': 'd4e5f6...',
        'output_stats': {'mean': 1024.5, 'std': 12.3},
    },
    # ...
]
```
- **Pro**: Can verify reproduction, debug issues
- **Con**: Larger HDF5 files

**Option C: Optional full (configurable)**
```python
pipeline.process(data, lineage_mode='full')  # or 'minimal'
```
- **Pro**: Flexibility - full for critical runs, minimal for routine
- **Con**: More complex implementation

**Recommendation**: **Option C - Configurable lineage**
- Default to minimal for performance
- Enable full for publication-quality runs
- Store in HDF5 group: `/lineage/`
- **Decision Point**: Define what goes in "full" mode

---

#### Decision 4: Stage Registry & Discovery

**Question**: How do users discover and select stages?

**Option A: Manual registration**
```python
STAGE_REGISTRY = {
    'baseline_correction': {
        'rolling': RollingBaseline,
        'fixed': FixedBaseline,
    },
}
```
- **Pro**: Explicit, simple
- **Con**: Manual maintenance, easy to forget to register

**Option B: Automatic (decorator-based)**
```python
@register_stage('baseline_correction', 'rolling')
class RollingBaseline(ProcessingStage):
    pass

# Auto-populated registry
```
- **Pro**: No manual maintenance
- **Con**: Implicit, harder to debug

**Option C: Plugin system (entrypoints)**
```python
# setup.py
entry_points={
    'tmo.processing.stages': [
        'baseline.rolling = common.processing.stages.baseline:RollingBaseline',
    ]
}
```
- **Pro**: Extensible by external packages, discovery
- **Con**: Complex, overkill for single codebase

**Recommendation**: **Option B - Decorator-based**
- Automatic registration reduces errors
- Clear stage taxonomy in decorators
- Can iterate registry for cataloging
- Add CLI tool: `tmo-stage-list` to show all stages
- **Decision Point**: Agree on stage taxonomy (categories)

---

#### Decision 5: Configuration Schema

**Question**: How are pipelines defined in YAML?

**Option A: Flat list of stages**
```yaml
detectors:
  atm:
    pipeline:
      - type: baseline_correction
        method: rolling
        params: {window: 50}
      - type: edge_detection
        method: gaussian_derivative
        params: {sigma: 3}
```
- **Pro**: Simple, readable
- **Con**: No branching, no conditional logic

**Option B: DAG (directed acyclic graph)**
```yaml
detectors:
  atm:
    pipeline:
      nodes:
        - id: baseline
          type: baseline_correction
          method: rolling
          params: {window: 50}

        - id: edge_detect
          type: edge_detection
          method: gaussian_derivative
          params: {sigma: 3}
          depends_on: [baseline]

      output: edge_detect
```
- **Pro**: Supports branching, parallel processing
- **Con**: More complex, harder to read

**Option C: Flat with conditionals**
```yaml
detectors:
  atm:
    pipeline:
      - type: baseline_correction
        method: rolling
        params: {window: 50}

      - type: edge_detection
        method: gaussian_derivative
        params: {sigma: 3}
        enabled_if: config.atm.perform_edge_detection
```
- **Pro**: Simple with some flexibility
- **Con**: Limited to simple conditionals

**Recommendation**: **Start with Option A, plan for Option B**
- Phase 5.1: Implement flat sequential pipelines
- Phase 5.2: Add DAG support if needed (most detectors are sequential)
- **Decision Point**: Identify use cases that need branching

---

#### Decision 6: Feature Store Integration

**Question**: How do we catalog and reuse processed features?

**Option A: Manual HDF5 organization**
```
run123.h5
├── /raw/atm/imtt
├── /processed/atm/baseline_corrected
├── /processed/atm/edge_height
└── /features/atm/edge_height  # Cataloged feature
```
- **Pro**: Full control, simple
- **Con**: No discovery, manual bookkeeping

**Option B: Feature metadata sidecar**
```
run123.h5  # Data
run123_features.json  # Metadata catalog
{
  "features": [
    {
      "name": "atm_edge_height",
      "path": "/features/atm/edge_height",
      "lineage": [...],
      "created": "2025-10-29T12:00:00Z",
      "version": "pipeline_v1.2"
    }
  ]
}
```
- **Pro**: Searchable catalog, versioning
- **Con**: Two files to manage

**Option C: Embedded metadata + central catalog**
```python
# In HDF5
f['/features/atm/edge_height'].attrs['feature_metadata'] = json.dumps({...})

# Central catalog (SQLite or similar)
INSERT INTO features (run, name, path, lineage, version) VALUES (...)
```
- **Pro**: Queryable across runs, discovery
- **Con**: Infrastructure overhead

**Recommendation**: **Option C - Central catalog (Phase 5.3)**
- Phase 5.1: Embed metadata in HDF5
- Phase 5.2: Validate metadata completeness
- Phase 5.3: Build central catalog for discovery
- **Decision Point**: Choose catalog technology (SQLite, PostgreSQL, MongoDB)

---

#### Decision 7: Performance & Overhead

**Question**: Can pipeline overhead be acceptable for real-time?

**Concerns**:
- Stage abstraction adds function call overhead
- Metadata tracking adds memory/time cost
- Must maintain ~1 kHz event rate

**Mitigation Strategies**:

1. **JIT compilation**
   ```python
   @numba.jit
   def _inner_loop(data, params):
       # Hot loop in compiled code
       pass
   ```

2. **Lazy evaluation**
   ```python
   # Don't execute until .compute() called
   pipeline = build_pipeline(config)
   future = pipeline.process_lazy(data)
   result = future.compute()  # Only when needed
   ```

3. **Caching**
   ```python
   @lru_cache
   def build_pipeline(config):
       # Expensive stage instantiation cached
       pass
   ```

4. **Profiling-driven optimization**
   - Measure overhead with PerformanceTimer
   - Optimize hottest stages first
   - Accept some overhead for massive maintainability gain

**Recommendation**: **Implement with performance validation**
- Phase 5.1: Build pipeline infrastructure
- Phase 5.2: Profile vs current code
- Phase 5.3: Optimize if overhead > 10%
- **Decision Point**: Define acceptable overhead threshold

---

### Implementation Phases

#### Phase 5.1: Core Pipeline Infrastructure (5 days)

**Deliverables**:
- `ProcessingStage` base class
- `ProcessingPipeline` class
- YAML pipeline builder
- Basic lineage tracking

**Tasks**:
1. Implement base classes
2. Create 3-4 example stages (baseline, edge detection, ROI extraction)
3. Update MBES config to define pipeline in YAML
4. Run MBES with pipeline, validate identical output
5. Write unit tests for stages and pipeline

---

#### Phase 5.2: Migrate Real-Time Analysis (5 days)

**Deliverables**:
- MBES using pipelines (all detectors)
- MRCO using pipelines
- Common stages library (10-15 stages)

**Tasks**:
1. Extract all processing from MBES into stages
2. Define MBES pipelines in YAML
3. Extract all processing from MRCO into stages (reuse many from MBES)
4. Define MRCO pipelines in YAML
5. Validation: identical output to Phase 4

---

#### Phase 5.3: Migrate Preprocessing (3 days)

**Deliverables**:
- tmo-preproc using pipelines
- Lineage tracking in HDF5 outputs

**Tasks**:
1. Update `op.py` to use pipelines (EventProcessor → Pipeline)
2. Add lineage tracking to HDF5 outputs
3. Validation: identical numerical output + provenance metadata

---

#### Phase 5.4: Feature Store & Cataloging (2 days)

**Deliverables**:
- Feature metadata embedded in HDF5
- CLI tool for feature discovery
- Documentation for feature reuse

**Tasks**:
1. Define feature metadata schema
2. Embed metadata in HDF5 `/features/` group
3. Create `tmo-feature-list` CLI tool
4. Document feature discovery workflow

---

### Architectural Decisions Summary

**Before starting Phase 5, decide**:

| Decision | Options | Recommendation | Priority |
|----------|---------|----------------|----------|
| Stage statefulness | Stateless vs Stateful | **Stateful with reset()** | High |
| Data format | NumPy vs Dataclass vs Xarray | **Xarray DataArrays** | High |
| Lineage granularity | Minimal vs Full vs Configurable | **Configurable** | Medium |
| Stage registry | Manual vs Decorator vs Plugin | **Decorator-based** | High |
| Config schema | Flat vs DAG vs Conditionals | **Flat, plan for DAG** | High |
| Feature store | Manual vs Sidecar vs Central | **Central catalog (Phase 5.3)** | Low |
| Performance | Overhead threshold | **<10% vs current** | High |

---

### Benefits Summary

Adopting pipeline architecture in Phase 5 will provide:

#### 1. Code Reuse (Quantified)
- **Baseline correction**: Written once (~30 lines), eliminates ~90 lines across MBES, MRCO, FZP
- **Feature extraction**: Written once (~50 lines), eliminates ~150 lines across detectors
- **Total savings**: ~500+ lines after initial investment

#### 2. Configuration-Driven Science
- Scientists change processing without code changes
- Try different parameters in YAML
- Compare processing strategies easily
- **Time saved**: ~hours to days per experiment iteration

#### 3. Lineage Tracking & Reproducibility
- Know exactly how every data point was processed
- Reproduce publication results years later
- Debug processing issues by inspecting stage outputs
- **Critical for**: Publications, debugging, reproducibility

#### 4. Feature Store Readiness
- Automatic cataloging of processed features
- Discover features across experiments
- Reuse features in ML pipelines
- **Enables**: Cross-experiment analysis, ML workflows

#### 5. Testing & Quality
- Each stage tested independently
- Synthetic data validation
- Quality checks between stages
- **Benefit**: Fewer bugs, faster debugging

#### 6. Long-Term Maintainability
- New detectors = compose existing stages
- Add new processing = add single stage
- Clear separation of concerns
- **Benefit**: Easier onboarding, faster development

---

### Phase 5 Success Metrics

- [ ] All MBES/MRCO detectors use pipelines
- [ ] tmo-preproc uses pipelines with lineage
- [ ] 10-15 reusable stages in common/processing/stages/
- [ ] Code reduction: ~500 lines vs Phase 4
- [ ] Performance: <10% overhead vs current
- [ ] HDF5 files include full lineage metadata
- [ ] Documentation complete for pipeline development
- [ ] Feature discovery CLI tool working

---

### Phase 5 Risks & Mitigation

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Performance overhead too high | Medium | High | Profile early, optimize hot paths, JIT compilation |
| Xarray learning curve | Medium | Medium | Provide examples, training session |
| Pipeline complexity confuses users | Low | Medium | Clear docs, simple examples, CLI tools |
| Lineage tracking breaks HDF5 compatibility | Low | High | Use separate `/lineage/` group, optional |
| Feature store unused | Medium | Low | Defer to Phase 5.4, validate use cases first |

---

## Testing Strategy

### Unit Tests

**Location**: `common/tests/`

**Coverage**:
- `test_config_loader.py`: YAML loading, nested access, validation
- `test_detector_manager.py`: Capability detection, SafeDetector wrappers
- `test_analysis_helpers.py`: BinHelpers, ConfigHelpers, EventCodeHelpers
- `test_accumulator_manager.py`: Accumulation, clearing, callback prep
- **Phase 5**: `test_processing_stages.py`, `test_pipelines.py`

**Run**:
```bash
pytest common/tests/ -v --cov=common --cov-report=html
```

### Integration Tests

**Test Data**: Use recent TMO runs with known good outputs

**MBES Integration Test**:
```bash
# Run with test data
mpirun -n 4 python mbes/online_analysis.py \
  --exp <exp> --run <run> --max-events 1000 > mbes_test.log

# Verify output
grep "Discovered detectors" mbes_test.log
grep "Event rate" mbes_test.log
# Check psmon plots (manual visual inspection)
```

**MRCO Integration Test**:
```bash
# Run with test data
mpirun -n 4 python mrco/online_analysis.py \
  --exp <exp> --run <run> --max-events 1000 > mrco_test.log

# Compare with legacy output (if available)
```

**tmo-preproc Integration Test**:
```bash
cd /sdf/scratch/users/a/ajshack/tmo-preproc

# Run outer product accumulation
sbatch op.sh -r <run> --config test

# Compare HDF5 output
python -c "
import h5py
import numpy as np

with h5py.File('old_run<run>.h5') as fold, \
     h5py.File('new_run<run>.h5') as fnew:

    # Check all datasets match
    for key in fold.keys():
        if isinstance(fold[key], h5py.Dataset):
            assert np.allclose(fold[key][...], fnew[key][...]), f'{key} mismatch'

    print('All datasets match!')
"
```

### Regression Tests

**Objective**: Ensure new code produces identical results to legacy code

**Process**:
1. Tag current main as `pre-phase-X`
2. Run test analysis with legacy code: save output
3. Run test analysis with new code: save output
4. Compare outputs (diff logs, compare HDF5 datasets)
5. Expected: Only differences should be added features (perf logging, lineage, etc.)

---

## Rollback Plan

### If Phase 1 Fails
**Symptoms**: Shared library has critical bugs, unit tests fail

**Rollback**:
```bash
git checkout main
# Delete feature branch
# MBES unaffected (still uses local files)
```

**Re-attempt**: Fix bugs, re-run unit tests, retry Phase 1

---

### If Phase 2 Fails
**Symptoms**: MBES breaks when using common/, regressions found

**Rollback**:
```bash
git checkout main
# MBES restored to working state (uses local files)
```

**Re-attempt**:
1. Identify breaking change in common/
2. Fix in feature/shared-infrastructure-library
3. Cherry-pick fix to feature/mbes-uses-common
4. Re-test

---

### If Phase 3 Fails
**Symptoms**: MRCO refactoring breaks functionality, can't match legacy output

**Rollback**:
```bash
git checkout main
# MRCO restored to legacy monolithic code
# MBES unaffected (already migrated)
```

**Re-attempt**:
1. Identify failing component
2. Incremental fix: one component at a time
3. Validate each component independently
4. Re-test full integration

---

### If Phase 4 Fails
**Symptoms**: tmo-preproc produces different HDF5 outputs, binning errors

**Rollback**:
```bash
cd /sdf/scratch/users/a/ajshack/tmo-preproc
git checkout main
# tmo-preproc restored to legacy config system
```

**Re-attempt**:
1. Validate YAML config conversion
2. Test BinHelpers in isolation
3. Incremental adoption: config first, then binning, then perf monitoring

---

### If Phase 5 Fails
**Symptoms**: Pipeline overhead too high, or incorrect results

**Rollback**:
```bash
# Phase 4 code still works
git checkout <phase-4-tag>
# All codebases using detector processors
```

**Re-attempt**:
1. Profile to identify performance bottleneck
2. Optimize hot paths (JIT, caching)
3. If architectural issue: revisit decisions, redesign
4. Phase 5 is optional enhancement - Phase 4 is fully functional

---

## Success Metrics

### Quantitative Metrics

| Metric | Baseline (Legacy) | Phase 4 Target | Phase 5 Target | Measurement |
|--------|------------------|----------------|----------------|-------------|
| **MBES online_analysis.py** | 326 lines | ~326 lines | ~250 lines | No regression, then reduction |
| **MRCO online_analysis.py** | 583 lines | ~350 lines | ~300 lines | 40% then 48% reduction |
| **MRCO event_handler.py** | 889 lines | ~500 lines | ~400 lines | 44% then 55% reduction |
| **tmo-preproc binning logic** | ~125 lines | ~40 lines | ~20 lines | 68% then 84% reduction |
| **Shared infrastructure** | 0 lines | ~830 lines | ~1200 lines | Extracted + pipelines |
| **Reusable stages** | 0 | 0 | 10-15 | New in Phase 5 |
| **Unit test coverage** | 0% | >80% | >90% | pytest --cov |
| **Performance overhead** | N/A | <5% | <10% | Event rate comparison |

### Qualitative Metrics

**After Phase 4**:
- [ ] **Consistency**: MBES, MRCO, tmo-preproc use same patterns
- [ ] **Maintainability**: New detector type takes <1 day to add
- [ ] **Error messages**: Clear failures (not cryptic None errors)
- [ ] **Performance visibility**: Bottlenecks identified via logging
- [ ] **Documentation**: Scientists can modify configs without asking experts

**After Phase 5**:
- [ ] **Code reuse**: Processing logic shared across detectors
- [ ] **Configuration-driven**: Change processing without code changes
- [ ] **Lineage tracking**: Every data product has provenance
- [ ] **Feature discovery**: Can find and reuse features across runs
- [ ] **Testing**: Each stage tested independently
- [ ] **Reproducibility**: Can reproduce results from metadata alone

---

## Timeline & Resource Estimate

| Phase | Duration | Effort (person-days) | Dependencies |
|-------|----------|---------------------|--------------|
| **Phase 1**: Shared library | 3-4 days | 3-4 | None |
| **Phase 2**: MBES migration | 2-3 days | 2-3 | Phase 1 complete |
| **Phase 3**: MRCO modernization | 5-7 days | 5-7 | Phase 2 complete |
| **Phase 4**: tmo-preproc modernization | 4-5 days | 4-5 | Phase 2 complete (parallel with Phase 3) |
| **Phase 5.1**: Pipeline infrastructure | 5 days | 5 | Phase 3 & 4 complete, decisions made |
| **Phase 5.2**: Real-time pipelines | 5 days | 5 | Phase 5.1 complete |
| **Phase 5.3**: Preprocessing pipelines | 3 days | 3 | Phase 5.2 complete |
| **Phase 5.4**: Feature store | 2 days | 2 | Phase 5.3 complete |
| **Total** | **29-36 days** | **29-36** | ~6-8 weeks |

**Parallelization Opportunities**:
- Phase 3 and Phase 4 can overlap (different codebases)
- Reduces timeline to ~24-29 days (~5-6 weeks)

**Recommendation**:
- **Phases 1-4**: Execute now (straightforward, immediate value)
- **Phase 5**: Schedule after architectural decisions made and validated use cases for lineage/feature store

---

## Conclusion

This migration plan provides a pragmatic, incremental approach:

1. **Phases 1-4** (5-6 weeks): Migrate to proven MBES architecture
   - **Low risk**: Well-understood patterns
   - **High value**: Immediate code reduction, consistency
   - **Deliverable**: All codebases modernized with shared infrastructure

2. **Phase 5** (2-3 weeks): Refactor to pipeline architecture
   - **Medium risk**: New patterns, architectural decisions needed
   - **High long-term value**: Code reuse, lineage, feature store
   - **Deliverable**: Production-ready pipeline infrastructure

**Next Steps**:
1. Review and approve Phases 1-4 plan
2. Begin Phase 1: shared infrastructure extraction
3. Schedule Phase 5 design discussions after Phase 4 completion
4. Make architectural decisions for pipeline implementation

---

**Document Version**: 1.0
**Last Updated**: 2025-10-29
**Status**: Ready for Review

