# TMO Shared Infrastructure Library

Reusable components for TMO (Time-resolved Molecular Orbital) real-time analysis and preprocessing at SLAC National Accelerator Laboratory.

## Overview

This library provides:
- **Configuration Management**: YAML-based configuration with nested attribute access
- **Detector Discovery**: Runtime detector discovery and capability-based adaptation
- **Performance Monitoring**: Structured logging and timing for bottleneck identification
- **Analysis Utilities**: Reusable helper functions (binning, event codes, config access)
- **Accumulator Management**: Lifecycle management for data accumulation
- **Plot Managers**: Base classes for detector-specific plotting (psmon)

## Installation

No installation required - import directly from the `common/` directory:

```python
from common.config_loader import ConfigLoader
from common.detector_manager import AdaptiveDetectorManager
# ...
```

## Components

### 1. Configuration Loading (`config_loader.py`)

YAML-based configuration with nested attribute access.

**Features**:
- Load single YAML file or merge multiple files
- Dot notation access to nested values
- Backwards compatible with mbes code

**Example**:

```python
from common.config_loader import ConfigLoader

# Load from directory (merges user_config.yaml, expert_config.yaml, display_config.yaml)
config = ConfigLoader.from_yaml_dir('mbes/config')

# Access nested values with dot notation
roi = config.detectors.atm.roi  # [500, 1500]
channels = config.detectors.hsd.channels  # [0, 1]

# Or load single file
config = ConfigLoader.from_yaml('configs/general_config.yaml')
```

**YAML Structure**:

```yaml
# user_config.yaml
detectors:
  atm:
    enabled: true
    roi: [500, 1500]

  hsd:
    enabled: true
    channels: [0, 1]

correlations:
  atm_eheight:
    - xgmd_energy
    - gmd_energy
```

---

### 2. Detector Management (`detector_manager.py`)

Runtime detector discovery with graceful degradation.

**Features**:
- Discovers available detectors from psana run
- Capability-based processor creation
- SafeDetector wrappers with failure tracking
- Clear error messages for missing required detectors

**Example**:

```python
from common.detector_manager import AdaptiveDetectorManager

# Inside run loop
detector_manager = AdaptiveDetectorManager(run, config)
available_detectors = detector_manager.discover_available_detectors()

# Check what's available
if 'atm' in available_detectors:
    print(f"ATM detector found: {available_detectors['atm'].capability}")
else:
    print("ATM detector not available in this run")

# Get detector types for processor creation
detector_types = detector_manager.get_detector_types()
# Returns: ['atm', 'hsd', 'gmd', 'xgmd']
```

**Benefits**:
- Fail-fast with clear messages
- No hardcoded detector dictionaries
- Automatic adaptation to detector availability

---

### 3. Performance Monitoring (`performance_monitor.py`)

Structured logging and timing for performance analysis.

**Features**:
- Context manager for operation timing
- Automatic rate calculation
- Per-rank logging
- Summary statistics

**Example**:

```python
from common.performance_monitor import PerformanceLogger, PerformanceTimer

logger = PerformanceLogger(rank)

# Time specific operations
with PerformanceTimer(logger, "detector_reading"):
    data = detector.read(evt)

with PerformanceTimer(logger, "event_processing"):
    processed = processor.process(data)

with PerformanceTimer(logger, "accumulation"):
    accumulator.accumulate(processed)

# Log event rate periodically
if nevt % 500 == 0:
    logger.log_event_rate()

# Print summary at end
logger.print_summary()
# Output:
# === Performance Summary (Rank 0) ===
# detector_reading: 12.3 ms avg (10234 calls)
# event_processing: 5.7 ms avg (10234 calls)
# accumulation: 0.8 ms avg (10234 calls)
# Total event rate: 850 Hz
```

---

### 4. Analysis Helpers (`analysis_helpers.py`)

Reusable utility functions for common analysis tasks.

**Classes**:
- `BinHelpers`: Binning operations (create bins, find indices)
- `ConfigHelpers`: Nested config access, validation
- `EventCodeHelpers`: Duck/goose event code logic
- `EfficientEventAccumulator`: Pre-allocated array accumulation

**Example**:

```python
from common.analysis_helpers import BinHelpers, ConfigHelpers, EventCodeHelpers

# Binning
edges = BinHelpers.create_bins([0, 1, 2, 3, 4])
idx = BinHelpers.find_bin_index(1.5, edges)  # Returns 1

# Config access
value = ConfigHelpers.get_nested(config, 'detectors.atm.roi', default=[0, 2048])

# Event codes
is_duck = EventCodeHelpers.check_duck_goose(evt_codes, duck_seq, goose_seq)
```

---

### 5. Accumulator Management (`accumulator_manager.py`)

Lifecycle management for data accumulation in real-time analysis.

**Features**:
- Creates accumulators for configured data products
- Handles accumulation across events
- Prepares data for plotting callbacks
- Manages clearing/reset

**Example**:

```python
from common.accumulator_manager import AccumulatorManager

# Create manager with config and available detectors
accumulator_mgr = AccumulatorManager(config, available_detectors)

# In event loop
processed_data = processor.process_event(evt)
accumulator_mgr.accumulate(processed_data)

# Callback
if nevt % config.accumulation.callback_interval == 0:
    callback_data = accumulator_mgr.prepare_callback_data()
    smd.event(callback_data)

    if config.accumulation.clear_interval:
        accumulator_mgr.clear_accumulators()
```

**Benefits**:
- Reduces ~115 lines of manual accumulation code to ~15 lines
- Consistent accumulation patterns
- Easy to add new accumulated quantities

---

### 6. Plot Managers (`plot_managers/`)

Base classes for detector-specific plotting.

**Status**: Base class implemented. Detector-specific managers (ATM, HSD, FZP, Basic) still in mbes/event_handler.py.

**Example** (future):

```python
from common.plot_managers import PlotManager
from common.plot_managers.atm import ATMPlotManager  # When extracted

# Create plot managers based on available detectors
plot_managers = []
if 'atm' in available_detectors:
    plot_managers.append(ATMPlotManager(config, size))

# Update plots in callback
for manager in plot_managers:
    manager.update_plots(callback_data, nevt)
```

---

## Migration from MBES

If you have existing MBES code, here's how to migrate:

### Before (MBES local imports):

```python
from detector_manager import AdaptiveDetectorManager
from accumulator_manager import AccumulatorManager
from performance_monitor import PerformanceLogger
from analysis_helpers import BinHelpers
from config.config_loader import load_config
```

### After (common imports):

```python
from common.detector_manager import AdaptiveDetectorManager
from common.accumulator_manager import AccumulatorManager
from common.performance_monitor import PerformanceLogger
from common.analysis_helpers import BinHelpers
from common.config_loader import load_config
```

**Steps**:
1. Update imports to `common.*`
2. Remove duplicate files from mbes/ (now in common/)
3. Validate with test run

---

## Testing

Unit tests are located in `common/tests/`:

```bash
# Run all tests
pytest common/tests/ -v

# Run with coverage
pytest common/tests/ --cov=common --cov-report=html

# Run specific test file
pytest common/tests/test_config_loader.py -v
```

---

## Development

### Adding New Components

1. Create module in `common/` directory
2. Add exports to `common/__init__.py`
3. Write unit tests in `common/tests/test_<module>.py`
4. Update this README with usage examples

### Code Style

- Follow PEP 8
- Add comprehensive docstrings
- Type hints for public APIs
- Keep modules focused and single-purpose

---

## Dependencies

- `numpy`: Array operations
- `yaml` (PyYAML): Configuration loading
- `psana`: LCLS data access (real-time analysis)
- `psmon`: Real-time monitoring (real-time analysis)
- `mpi4py`: MPI parallel processing

---

## Version History

### v0.1.0 (2025-10-30)
- Initial extraction from MBES
- Configuration loader
- Detector manager
- Performance monitor
- Analysis helpers
- Accumulator manager
- Plot manager base classes

---

## License

See top-level LICENSE file in tmo-shmem repository.

---

## Contact

For questions or issues, contact the TMO analysis team or file an issue in the repository.
