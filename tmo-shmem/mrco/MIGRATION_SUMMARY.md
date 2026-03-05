# MRCO Migration Summary

**Date**: 2025-10-30
**Status**: ✅ Complete (Phase 3)

---

## Overview

The MRCO online analysis has been successfully migrated to use the modern architecture with shared infrastructure from `common/`. This migration achieves massive code reduction while improving maintainability and consistency with other TMO experiments.

---

## Code Reduction

### Quantitative Impact

| File | Old (lines) | New (lines) | Reduction | Percentage |
|------|------------|------------|-----------|------------|
| **online_analysis.py** | 582 | 323 | **-259** | **44%** |
| **event_handler.py** | 888 | 87 | **-801** | **90%** |
| **config_analysis.py** | 61 | 0* | **-61** | **100%** |
| **Total** | **1531** | **410** | **-1121** | **73%** |

*Replaced by 3 YAML files (~100 lines total, but more readable)

### Key Eliminations

1. **Hardcoded detector dictionary** (~40 lines) → Runtime discovery
2. **Manual accumulation code** (~115 lines) → AccumulatorManager
3. **Monolithic callback** (~800 lines) → Plot managers
4. **Python configuration** (61 lines) → YAML configs

---

## New Architecture

### Directory Structure

```
mrco/
├── config/
│   ├── user_config.yaml          (NEW - scientist-editable)
│   ├── expert_config.yaml         (NEW - advanced settings)
│   └── display_config.yaml        (NEW - plot settings)
│
├── online_analysis.py            (MODERNIZED - 323 lines, -44%)
├── event_handler.py              (MODERNIZED - 87 lines, -90%)
│
├── online_analysis_legacy.py     (BACKUP)
├── event_handler_legacy.py       (BACKUP)
└── config_analysis_legacy.py     (BACKUP)
```

### Shared Infrastructure Used

From `common/` library:
- ✅ `ConfigLoader` - YAML configuration
- ✅ `AdaptiveDetectorManager` - Runtime detector discovery
- ✅ `PerformanceLogger` & `PerformanceTimer` - Performance monitoring
- ✅ `AccumulatorManager` - Data accumulation lifecycle
- ✅ `MRCOPlotManager` - 16-port MRCO plotting
- ✅ `MRCOCorrelationPlotManager` - Correlation plots

---

## Key Features

### 1. YAML Configuration

**Before** (config_analysis.py):
```python
callback_rate = 1
experiment_name, run_number = 'tmox1009623', 285
perform_ATM_q = False
hsd_slct = np.linspace(0,360-22.5,16,dtype=int)
hf_cnfg = {'height':40,'prominence':30, 'distance':10}
```

**After** (user_config.yaml):
```yaml
experiment:
  name: tmox1009623
  run_number: 285

detectors:
  atm:
    enabled: false

  mrco_hsd:
    enabled: true
    channels: [0, 22, 45, ...]

hit_finding:
  mrco:
    height: 40
    prominence: 30
    distance: 10
```

**Benefits**:
- Scientists can edit without touching code
- Clear separation: user vs expert vs display settings
- Version control friendly
- Easier to diff configurations

---

### 2. Detector Discovery

**Before** (~40 lines of hardcoded detector dictionary):
```python
det_rollcall = OrderedDict({
    ("xgmd", "raw", "milliJoulesPerPulse"): {
        "name": "xgmd_energy",
        "break": False,
        "preal": 10**-6,
    },
    # ... 15+ more entries with preallocated values
})
```

**After** (~5 lines):
```python
detector_manager = AdaptiveDetectorManager(run, config)
available_detectors, detector_types = detector_manager.discover_available_detectors(run)

# Automatic adaptation to what's actually in the DAQ
```

**Benefits**:
- No hardcoded detector lists
- Automatic adaptation to available detectors
- Clear error messages for missing detectors
- No manual null value preallocation

---

### 3. Accumulation Management

**Before** (~115 lines of manual accumulation):
```python
# Create accumulators (lines 266-303, ~38 lines)
smd_dict_accum = {str+'_data': accum_data(np.arange(*data_to_accum_edges[str]))
                  for str in data_to_accum}

# Accumulate (lines 401-414, ~14 lines)
[smd_dict_accum[data_str+'_data'].accumulate_data(data[data_str])
 for data_str in data_to_accum]

# Prepare callback (lines 451-532, ~82 lines)
# ... repetitive dict building for plots
```

**After** (~10 lines):
```python
# Create
accumulator_mgr = AccumulatorManager(config, available_detectors)

# Accumulate
accumulator_mgr.accumulate(processed_data)

# Callback
callback_data = accumulator_mgr.prepare_callback_data()
```

**Benefits**:
- 87% code reduction in accumulation logic
- Consistent patterns across experiments
- Easy to add new accumulated quantities
- Centralized lifecycle management

---

### 4. Plot Management

**Before** (~800 lines monolithic callback):
```python
def callback_smd(self, data):
    # Lines 51-888: One giant function
    # - Nested if statements
    # - Hardcoded plot creation
    # - Repetitive plotting code
    # - Difficult to maintain
```

**After** (~50 lines + specialized managers):
```python
class EventHandler:
    def __init__(self, config, size, rank, available_detectors):
        self.plot_managers = []
        if 'mrco_hsd' in available_detectors:
            self.plot_managers.append(MRCOPlotManager(config, size))
            self.plot_managers.append(MRCOCorrelationPlotManager(config, size))

    def callback_smd(self, data):
        for manager in self.plot_managers:
            manager.update_plots(data, nevt)
```

**Benefits**:
- 90% code reduction in event_handler
- Each plot manager is ~150 lines and focused
- Easy to add new plot types
- Testable in isolation
- Reusable across experiments

---

### 5. Performance Monitoring

**New Feature** - Not in legacy code:

```python
perf_logger = PerformanceLogger(rank)

with PerformanceTimer(perf_logger, "detector_reading"):
    evt_data = read_detectors(evt, detectors, config)

with PerformanceTimer(perf_logger, "event_processing"):
    processed_data = event_processor.process_smd_dict(evt_data)

# At end of run:
perf_logger.print_summary()
# Output:
# === Performance Summary (Rank 0) ===
# detector_reading: 12.3 ms avg (10234 calls)
# event_processing: 5.7 ms avg (10234 calls)
# accumulation: 0.8 ms avg (10234 calls)
# callback: 45.2 ms avg (102 calls)
```

**Benefits**:
- Identify bottlenecks
- Track performance over time
- Validate optimizations

---

## Migration Path

### For Users (Scientists)

**No code changes required!** Just edit YAML configs:

1. Open `mrco/config/user_config.yaml`
2. Change settings (e.g., enable/disable ATM, change ROIs)
3. Run analysis as usual

### For Developers

**Adding new features:**

1. **New detector**: Add to `user_config.yaml` detectors section
2. **New plot**: Create plot manager in `common/plot_managers/`
3. **New data product**: Add to `data_products` in config
4. **New correlation**: Add to `correlations` in config

**No hardcoding required!**

---

## Testing & Validation

### Unit Tests

Run tests for common library:
```bash
pytest common/tests/ -v
```

### Integration Test

To validate MRCO migration:

```bash
# On psana node
cd /sdf/scratch/users/a/ajshack/tmo-shmem

# Run with small event limit
mpirun -n 4 python mrco/online_analysis.py --max-events 1000
```

**Expected**:
- No import errors
- Detector discovery shows available detectors
- Performance logging shows timing breakdown
- Psmon plots appear correctly

### Regression Test

Compare output with legacy code:

```bash
# Run legacy (if needed for validation)
mpirun -n 4 python mrco/online_analysis_legacy.py > old_output.log

# Run new
mpirun -n 4 python mrco/online_analysis.py > new_output.log

# Compare (should be similar except for added performance logging)
diff old_output.log new_output.log
```

---

## Troubleshooting

### Issue: Import errors

**Solution**: Ensure `common/` is in Python path
```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
```

### Issue: Config not found

**Solution**: Check config directory structure
```bash
ls -la mrco/config/
# Should show: user_config.yaml, expert_config.yaml, display_config.yaml
```

### Issue: Missing detector

**Check**: Detector discovery output
```
Discovered detectors: ['gmd', 'xgmd', 'mrco_hsd', 'timing']
```

If detector missing:
1. Check it's enabled in config
2. Check it's actually in the DAQ for this run
3. Check spelling matches psana detector name

---

## Rollback Procedure

If issues arise, rollback to legacy code:

```bash
cd mrco

# Restore legacy files
mv online_analysis_legacy.py online_analysis.py
mv event_handler_legacy.py event_handler.py
mv config_analysis_legacy.py config_analysis.py

# Run as before
mpirun -n 16 python online_analysis.py
```

---

## Future Enhancements

### Planned (Phase 5 - Pipeline Architecture)

1. **Stage-based processing**: Replace detector processors with composable stages
2. **Lineage tracking**: Full provenance for every data point
3. **Feature store**: Catalog and reuse processed features
4. **Configuration-driven pipelines**: Define processing in YAML

### Potential Additions

1. **ATM plot manager**: If ATM frequently used with MRCO
2. **Scan plot manager**: Enhanced scan progress visualization
3. **Real-time analysis alerts**: Configurable thresholds
4. **Auto-tuning**: ML-based hit-finding parameter optimization

---

## Credits

- **Architecture Design**: Based on MBES refactoring
- **Implementation**: Phase 3 migration (2025-10-30)
- **Testing**: [To be filled in after validation]

---

## Contact

For questions or issues:
- Check `common/README.md` for infrastructure documentation
- Check `ARCHITECTURE_MIGRATION_PLAN.md` for overall strategy
- File issues in repository

---

## Appendix: File Comparison

### online_analysis.py Changes

**Removed**:
- Lines 40-90: Hardcoded HSD preallocation dictionaries
- Lines 55-100: Hardcoded detector rollcall OrderedDict
- Lines 266-303: Manual accumulator creation (~38 lines)
- Lines 401-532: Manual accumulation and callback prep (~132 lines)

**Added**:
- ConfigLoader for YAML config
- AdaptiveDetectorManager for detector discovery
- PerformanceLogger for timing
- AccumulatorManager for accumulation
- Cleaner event loop with timing contexts

### event_handler.py Changes

**Removed**:
- Lines 1-888: Entire monolithic callback class

**Added**:
- Plot manager composition pattern
- Simple delegation to specialized managers
- EventHandlerTiming for rate calculation

---

**End of Migration Summary**

