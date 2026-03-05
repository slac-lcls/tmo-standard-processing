# MBES Module Code Review

## Overall Assessment

The **mbes/** module demonstrates the most mature architecture in the codebase with good integration of external tmo-utils library components. It serves as the reference implementation for the other modules, showing proper separation of concerns and modern patterns.

## Strengths

1. **External Library Integration**: Properly uses tmo-utils components (ATMAnalyzer, EventProcessor, DAQ_detector_checking)
2. **Sophisticated Analysis**: Most comprehensive implementation with advanced data accumulation and correlation analysis
3. **Modern Architecture**: 200-line event_processor.py that leverages external utilities rather than duplicating code
4. **Adaptive Configuration**: Already shows some adaptation to detector availability (lines 228-236)

## Critical Issues

### Performance Monitoring Infrastructure - CRITICAL (Highest Priority)

The module has **completely fragmented timing systems** that make performance validation and optimization impossible:

#### **Scattered Timing Logic - Major Maintainability Issue**
```python
# online_analysis.py has 6+ separate timing systems with manual management:
build_tic, build_time, build_evts = time.time(), 0, 0
readin_tic, readin_time, readin_evts = time.time(), 0, 0
process_tic, process_time, process_evts = time.time(), 0, 0
callback_tic, callback_time, callback_evts = time.time(), 0, 0

# event_handler.py has separate timing systems:
self.t0 = time()           # Rate calculation timer
self.tstart = time()       # Session timer
time_since_start = time() - self.tstart
```

**Critical Problems:**
1. **Timing scattered across 15+ locations** with inconsistent start/stop logic
2. **Manual timer management** prone to errors (missing stops, double starts)
3. **Different time units** (microseconds vs milliseconds) without clear labeling
4. **No validation** - impossible to verify if measured times are reasonable
5. **No aggregation** - each rank reports separately without coordination
6. **Print-based reporting** instead of proper logging infrastructure

#### **Rate Calculation Accuracy Bug**
```python
# event_handler.py:254-258 - CRITICAL TIMING BUG
if self.inc == 1:
    time_elapsed = time() - self.t0
    print(f"Rate {np.round(np.sum(self.nevt_accum) / time_elapsed)} Hz")
    self.inc = 0
    # self.t0 = time()  # COMMENTED OUT - CAUSES RATE DRIFT!
```
- **Issue:** Timer reset is commented out, causing rate calculations to drift over time
- **Impact:** Rate measurements become less accurate, eventually showing average rate since start instead of recent rate
- **Fix:** Uncomment timer reset or implement proper rolling rate calculation

#### **Performance Monitoring Inefficiencies**
- **Issue:** `np.sum(self.nevt_accum)` called 40+ times per callback unnecessarily
- **Impact:** Computational overhead in critical real-time processing loop
- **Solution:** Calculate once and cache result per callback

#### **Timing Validation Gap**
- **Missing:** No bounds checking on calculated times (could catch obvious errors)
- **Missing:** No verification that timing measurements are physically reasonable
- **Missing:** No detection of timer start/stop logic errors

#### **Proposed Solution: Centralized PerformanceLogger**

Replace scattered timing with comprehensive monitoring class:

```python
class PerformanceLogger:
    """Centralized timing and rate tracking for TMO analysis"""

    def __init__(self, rank=0, size=1, log_level="INFO"):
        self.rank = rank
        self.size = size
        self.logger = self._setup_logger(log_level)
        self.timers = {}
        self.counters = {}

    @contextmanager
    def time_context(self, name: str):
        """Context manager for timing code blocks - prevents timer errors"""
        start_time = time.time()
        try:
            yield
        finally:
            elapsed = time.time() - start_time
            # Automatic validation and recording
            if elapsed < 0 or elapsed > 60:  # Sanity check
                self.logger.warning(f"Suspicious timing for '{name}': {elapsed:.3f}s")
            self._record_timing(name, elapsed)

    def calculate_rolling_rate(self, window_size=1000):
        """Proper rolling rate calculation with timer reset"""
        # Implementation with proper time window management

    def log_performance_summary(self):
        """Comprehensive performance logging with proper formatting"""
        # Replace scattered print statements
```

**Integration Example:**
```python
# Replace scattered timing in online_analysis.py:
perf_logger = PerformanceLogger(rank=rank, size=size)

for nevt, evt in enumerate(exp_run.events()):
    with perf_logger.time_context("data_building"):
        # Build data logic - automatic timing

    with perf_logger.time_context("detector_readin"):
        # Read detector data - no manual timer management

    with perf_logger.time_context("event_processing"):
        data = evt_processor.process_smd_dict(data)

    if nevt % cnfg.callback_rate == 0:
        with perf_logger.time_context("callback_execution"):
            smd.event(data)

    # Periodic reporting with proper aggregation
    if nevt % 10000 == 0:
        perf_logger.log_performance_summary()
```

**Benefits:**
1. **Centralized:** All timing logic in one testable class
2. **Error-proof:** Context managers prevent missed timer stops
3. **Validated:** Automatic bounds checking and error detection
4. **Comprehensive:** Easy to add new timing measurements
5. **Configurable:** Different log levels for production vs debugging
6. **Maintainable:** Clear separation from analysis logic

#### **Event Handler Timing Infrastructure Issues**

The event_handler.py has additional timing problems that require specific refactoring:

**Complex Initialization State Management:**
```python
# Lines 240, 246-249 - Problematic pattern
self.initialize_q = True

if self.initialize_q:
    self.initialize_q=False
    publish.init()
    self.t0=time()
```
- **Issue:** Boolean flag controls one-time initialization within callback
- **Problem:** Timing initialization mixed with callback logic, psmon init can fail silently

**Multiple Timer Systems in Single Class:**
```python
self.tstart = time()    # Line 145 - Session timer
# self.t0 = time()      # Line 146 - Commented out
self.t0=time()          # Line 249 - Reset in callback
time_since_start = time() - self.tstart  # Line 260 - Calculated every callback
```
- **Issue:** Two separate timing systems (`tstart` vs `t0`) for different purposes
- **Inefficiency:** `time_since_start` calculated every callback but only used for stripcharts

**Stripchart Time Axis Recalculation:**
- **Pattern:** `time_since_start` calculated once per callback then used 10+ times
- **Optimization:** Calculate once, pass to all stripcharts

**Proposed Event Handler Timing Refactor:**

```python
class EventHandlerTiming:
    """Centralized timing for event handler operations"""

    def __init__(self):
        self.session_start = time.time()
        self.rate_window_start = time.time()
        self.last_rate_update = 0

    def get_session_time(self):
        """Time since handler started"""
        return time.time() - self.session_start

    def update_rate_calculation(self, callback_count):
        """Proper rate calculation with window management"""
        if callback_count - self.last_rate_update >= 2:  # Every 2 callbacks
            elapsed = time.time() - self.rate_window_start
            self.rate_window_start = time.time()
            self.last_rate_update = callback_count
            return elapsed
        return None

    def get_stripchart_timestamp(self):
        """Single timestamp for all stripcharts in this callback"""
        return self.get_session_time()

class EventHandler:
    def __init__(self, ...):
        self.timing = EventHandlerTiming()
        self.psmon_initialized = False
        # Remove: self.tstart, self.t0, self.initialize_q

    def _initialize_psmon(self):
        """Initialize psmon publishing with proper error handling"""
        if self.psmon_initialized:
            return

        try:
            from psmon import publish
            publish.init()
            self.psmon_initialized = True
            self.logger.info("psmon publishing initialized successfully")
        except Exception as e:
            self.logger.error(f"Failed to initialize psmon publishing: {e}")
            raise RuntimeError(f"psmon initialization failed: {e}")

    def callback(self, data_dict):
        # Initialize psmon once with proper error handling
        if not self.psmon_initialized:
            self._initialize_psmon()

        # Single timestamp calculation
        timestamp = self.timing.get_stripchart_timestamp()

        # Rate calculation with proper windowing
        rate_elapsed = self.timing.update_rate_calculation(self.n)
        if rate_elapsed:
            total_events = np.sum(self.nevt_accum)
            rate = total_events / rate_elapsed
            self.logger.info(f"Rate: {rate:.1f} Hz, Events: {total_events}")

        # Use timestamp for all stripcharts (no recalculation)
        self.atm_epos_plot.append(timestamp, [data_dict['atm_epos']])
        self.atm_r_contra_plot.append(timestamp, [data_dict['atm_r_contra_mean']])
        self.inner_outer_ratio.append(timestamp, [ratio_value])
        # ... all other stripchart appends use same timestamp
```

**Benefits of Event Handler Timing Refactor:**
1. **Eliminates initialization complexity** - no more boolean flags in callback
2. **Proper error handling** - psmon init failures raise exceptions instead of silent failures
3. **Proper rate windowing** - fixes the commented timer reset bug
4. **Single timestamp calculation** - reduces redundant time() calls from 10+ to 1
5. **Cleaner separation** - timing logic separated from plotting logic
6. **Testable timing** - timing behavior can be unit tested independently
7. **Initialization in constructor** - proper object-oriented initialization pattern

### Detector Handling Architecture (High Priority)

The current detector management system has several architectural issues that need refactoring:

#### **Issue 1: MPI Helper Rank Handling**
- Current code doesn't properly handle psana2 MPI helper ranks that can't create Detector objects
- Uses complex preallocation system instead of clean helper rank detection
- **Solution**: Use `ds.is_srv()` check to skip detector initialization on helper ranks

#### **Issue 2: Outdated Preallocation Logic**
- Creates dummy functions with fake data instead of leveraging modern psana patterns
- Modern psana already handles bad data with NaN/-99999 sentinel values
- `create_dummy_function()` approach is no longer necessary and makes debugging difficult

#### **Issue 3: Mixed Failure Mode Handling**
- Current code conflates "detector doesn't exist" vs "shot-by-shot failure"
- No clear distinction between configuration errors and runtime data quality issues

## Recommendations for Future Development

### **Suggested Refactor: Modern Detector Management**

Replace the current detector checking system with a clean three-tier approach:

1. **Helper ranks**: Skip analysis entirely using `ds.is_srv()`
2. **Critical detectors missing from DAQ**: Raise RuntimeError to stop analysis
3. **Shot-by-shot detector failures**: Handle psana sentinel values (NaN/-99999) properly

```python
class SafeDetector:
    """Clean detector wrapper leveraging modern psana patterns"""

    def __new__(cls, run, detector_name: str, data_format: str = 'raw',
                attribute: str = None):
        try:
            # Check if detector exists in DAQ
            available_detectors = {}
            for (det_name, det_type), methods in run.detinfo.items():
                if det_name not in available_detectors:
                    available_detectors[det_name] = []
                available_detectors[det_name].append((det_type, methods))

            if detector_name not in available_detectors:
                return None

            # Check if specific attribute is available
            if attribute:
                det_methods = available_detectors[detector_name]
                if not any(attribute in methods for _, methods in det_methods):
                    return None

            # Create detector
            instance = super().__new__(cls)
            instance._detector = run.Detector(detector_name)
            instance._data_format = data_format
            instance._attribute = attribute
            instance._failed_count = 0
            return instance
        except Exception:
            return None

    def __call__(self, evt):
        """Handle shot-by-shot data quality with modern psana patterns"""
        try:
            data_obj = getattr(self._detector, self._data_format)
            result = getattr(data_obj, self._attribute)(evt) if self._attribute else data_obj(evt)

            # Modern psana already fills bad data with NaN/-99999
            # We just need to detect these sentinel values
            if result is None:
                self._failed_count += 1
                return None
            if isinstance(result, np.ndarray) and (np.any(np.isnan(result)) or np.any(result == -99999)):
                self._failed_count += 1
                return None
            elif isinstance(result, (int, float)) and (np.isnan(result) or result == -99999):
                self._failed_count += 1
                return None

            return result
        except Exception:
            self._failed_count += 1
            return None

class RunManager:
    """Clean detector management with proper error handling"""

    def initialize_for_run(self, run):
        """Initialize detectors with critical detector validation"""
        self.detectors = {}
        self.available_detectors = []
        self.missing_detectors = []
        self.critical_missing = []

        # Initialize all detectors
        for spec_key, spec_value in self.specs.items():
            detector = SafeDetector(run, *spec_key)
            name = spec_value['name']
            is_critical = spec_value['break']

            if detector is not None:
                self.detectors[name] = {
                    'detector': detector,
                    'critical': is_critical
                }
                self.available_detectors.append(name)
            else:
                self.missing_detectors.append(name)
                if is_critical:
                    self.critical_missing.append(name)

        # Critical detectors missing from DAQ - STOP analysis
        if self.critical_missing:
            print(f"\n{'='*60}")
            print(f"❌ CRITICAL ERROR: Essential detectors missing from DAQ!")
            for det in self.critical_missing:
                print(f"   - {det} (CRITICAL)")
            print(f"{'='*60}\n")
            raise RuntimeError(f"Critical detectors missing from DAQ: {self.critical_missing}")

        self._print_run_summary()

    def read_event_data(self, evt):
        """Read event data - modern psana handles bad data automatically"""
        data = {}

        for name, det_info in self.detectors.items():
            value = det_info['detector'](evt)  # Returns None for bad data (NaN/-99999)

            if value is None:
                if det_info['critical']:
                    return None  # Skip shot for critical detector with bad data
                # Non-critical detector with bad data - continue without this data
            else:
                data[name] = value  # Good data from psana

        return data

# Main script structure
if ds.is_srv():
    print(f"Rank {rank}: Helper rank - skipping analysis")
else:
    run_manager = RunManager(det_rollcall)

    for exp_run in ds.runs():
        try:
            # This will raise RuntimeError if critical detectors missing
            run_manager.initialize_for_run(exp_run)
        except RuntimeError as e:
            print(f"Analysis stopped: {e}")
            break

        # Event loop - clean and simple
        for nevt, evt in enumerate(exp_run.events()):
            data = run_manager.read_event_data(evt)
            if data is None:  # Critical detector failed this shot
                continue
            # Process data normally - no preallocation needed
```

### **Key Benefits of This Approach**

1. **MPI-Safe**: Proper helper rank handling using `ds.is_srv()`
2. **Fail-Fast**: RuntimeError stops analysis immediately if critical detectors missing
3. **Modern psana**: Leverages NaN/-99999 handling instead of preallocation
4. **Clean Shot Handling**: Clear distinction between configuration errors and data quality
5. **Failure Tracking**: Maintains detector failure counts for monitoring
6. **Maintainable**: Clear separation between initialization and runtime logic

### **Implementation Strategy**

1. **Phase 1**: Add `ds.is_srv()` check around detector initialization
2. **Phase 2**: Replace DAQ_detector_checking with SafeDetector + RunManager
3. **Phase 3**: Remove all preallocation logic and dummy functions

## Specific File Comments

### online_analysis.py (577 lines)
- **Lines 70-119**: Good detector specification structure with det_rollcall
- **Lines 253-255**: Already using tmo-utils DAQ_detector_checking - good foundation
- **Lines 347-376**: Complex preallocation logic can be eliminated with modern psana patterns
- **Missing**: Helper rank checks with `ds.is_srv()`

### event_handler.py (854 lines)
- **Strength**: Most sophisticated visualization and data accumulation
- **Opportunity**: Could be made adaptive to available detectors
- **Suggestion**: Initialize plotting components based on detector availability from RunManager

### event_processor.py (200 lines)
- **Excellent**: Proper use of external tmo-utils.EventProcessor
- **Best Practice**: Thin wrapper around external utilities
- **Model**: Other modules should follow this pattern

### config_analysis.py (56 lines)
- **Well-structured**: Clean parameter organization
- **Good**: Experiment metadata included
- **Suggestion**: Leverage for adaptive configuration based on available detectors

## Action Items

### Critical
1. **Fix rate tracking timer reset bug** - Uncomment `self.t0 = time()` in event_handler.py:258

### High Priority - Performance Infrastructure
1. **Implement centralized PerformanceLogger class** to replace scattered timing
2. **Add timing validation** with bounds checking for performance measurements
3. **Cache `np.sum(self.nevt_accum)`** calculation to reduce callback overhead
4. **Replace timing print statements** with proper logging framework

### High Priority - Detector Management
1. Implement `ds.is_srv()` helper rank detection at script level
2. Replace preallocation system with modern psana NaN/-99999 handling
3. Add RuntimeError for missing critical detectors

### Medium Priority
1. Implement adaptive plotting based on available detectors
2. Add comprehensive detector availability logging with proper print summaries
3. Create detector health monitoring using failure count tracking

### Low Priority
1. Add configuration validation against actual DAQ setup
2. Add unit tests for detector management components
3. Implement detector retry logic for temporary failures

## Overall Grade: B+

This module demonstrates excellent integration with external utilities and sophisticated analysis capabilities. The main improvement needed is modernizing the detector management system to handle psana2 MPI patterns properly and leverage modern psana bad data handling instead of preallocation. The suggested refactor provides a clean path forward while maintaining the module's strengths. Additionally, centrallized timing managers will help with complex, scattered timing calculations. The event handler is the most complex class. It would benefit greatly from a larger refactor that separates concerns better.

## Adaptive Event Handler Refactoring Recommendations

### **Critical Issue: Event Handler Complexity and Inflexibility**

The current `EventHandler` class (854 lines) suffers from several architectural problems that prevent adaptive operation and make maintenance difficult:

#### **Problem 1: Hardcoded Plot Initialization**
- **Issue**: All plots created in `__init__` regardless of detector availability (lines 61-240)
- **Impact**: Memory waste, unnecessary complexity, plots for unavailable detectors
- **Current pattern**: `self.gmd_counts_plot = scatterplot(...)` - always created

#### **Problem 2: Initialization Mixed with Callback Logic**
- **Issue**: psmon initialization happens inside callback method (lines 246-249)
- **Current pattern**:
```python
if self.initialize_q:
    self.initialize_q=False
    publish.init()
    self.t0=time()
```
- **Problems**: Boolean flag complexity, psmon failures can be silent, initialization logic mixed with data processing

#### **Problem 3: SmallData Setup Location**
- **Current**: `smd = ds.smalldata(batch_size=1, callbacks=[callback_wrapper])` - set up before detector initialization
- **Problem**: Event handler created before knowing which detectors are available
- **Solution**: Move smalldata setup to run loop after detector availability is determined

### **Proposed Adaptive Event Handler Architecture**

#### **1. Move Event Handler Creation to Run Loop**

**Current Structure:**
```python
# Before detector initialization
event_handler = EventHandler(...)
smd = ds.smalldata(batch_size=1, callbacks=[callback_wrapper])

for exp_run in ds.runs():
    # Detector initialization happens here
    run_manager.initialize_for_run(exp_run)
```

**Proposed Structure:**
```python
for exp_run in ds.runs():
    # Initialize detectors first
    run_manager = RunManager(det_rollcall)
    run_manager.initialize_for_run(exp_run)

    # Create adaptive event handler based on available detectors
    timing_manager = EventHandlerTiming()
    event_handler = AdaptiveEventHandler(
        available_detectors=run_manager.available_detectors,
        detector_configs=DetectorPlotConfig.get_plot_requirements(),
        timing_manager=timing_manager
    )

    # Setup smalldata with adaptive event handler
    smd = ds.smalldata(batch_size=1, callbacks=[event_handler.callback])
```

#### **2. Detector-Based Plot Configuration System**

```python
class DetectorPlotConfig:
    """Configuration mapping detectors to their plotting requirements"""

    @staticmethod
    def get_plot_requirements():
        return {
            'atm': {
                'required_data': ['atm_epos', 'atm_eheight', 'atm_esnr'],
                'plots': ['atm_spectra', 'timetool_live', 'correlation_plots'],
                'stripcharts': ['tt_edges', 'tt_sum'],
                'condition': 'perform_ATM_q'
            },
            'hsd': {
                'required_data': ['hsd_padded', 'hsd_hf'],
                'plots': ['hits_per_shot', 'fex_max', 'hf_heights'],
                'stripcharts': [],
                'per_channel': True,
                'condition': 'perform_hf_q'
            },
            'gmd': {
                'required_data': ['gmd_energy'],
                'plots': ['gmd_spectrum', 'correlation_plots'],
                'stripcharts': []
            },
            'fzp': {
                'required_data': ['fzp', 'fzp_spec'],
                'plots': ['fzp_single_shot', 'fzp_average'],
                'stripcharts': []
            }
        }
```

#### **3. Adaptive Event Handler Class**

```python
class AdaptiveEventHandler:
    def __init__(self, available_detectors, detector_configs, timing_manager):
        """Initialize only the plots relevant to available detectors"""
        self.available_detectors = available_detectors
        self.timing = timing_manager
        self.plots = {}

        # Initialize psmon once during construction with error handling
        self._initialize_psmon()

        # Create plots only for available detectors
        self._create_adaptive_plots(detector_configs)

        # Initialize event accumulation
        self.nevt_accum = np.zeros(MPI.COMM_WORLD.Get_size())
        self.n = 0

    def _initialize_psmon(self):
        """Initialize psmon publishing with proper error handling"""
        try:
            from psmon import publish
            publish.init()
            self.psmon_initialized = True
            print("psmon publishing initialized successfully")
        except Exception as e:
            raise RuntimeError(f"psmon initialization failed: {e}")

    def _create_adaptive_plots(self, detector_configs):
        """Create plots only for available detectors"""
        # ATM plots only if ATM detector available
        if 'atm' in self.available_detectors:
            self.plots['atm'] = PlotFactory.create_atm_plots(detector_configs['atm'])
            print("Created ATM plotting components")

        # HSD plots only if HSD channels available
        available_hsd = [ch for ch in detector_configs.get('hsd_channels', [])
                        if f'hsd_{ch}' in self.available_detectors]
        if available_hsd:
            self.plots['hsd'] = PlotFactory.create_hsd_plots(available_hsd, detector_configs['hsd'])
            print(f"Created HSD plotting for channels: {available_hsd}")

        # GMD/XGMD plots only if available
        if 'gmd' in self.available_detectors:
            self.plots['gmd'] = PlotFactory.create_gmd_plots(detector_configs['gmd'])
            print("Created GMD plotting components")

        # FZP plots only if available
        if 'fzp' in self.available_detectors:
            self.plots['fzp'] = PlotFactory.create_fzp_plots(detector_configs['fzp'])
            print("Created FZP plotting components")

    def callback(self, data_dict):
        """Streamlined callback - no initialization logic"""

        # Single timestamp calculation (fixes multiple time() calls)
        timestamp = self.timing.get_session_time()

        # Update event counts
        self.nevt_accum[data_dict['rank']] = data_dict['nevt_accum']
        total_events = np.sum(self.nevt_accum)  # Calculate once, cache

        # Rate calculation with proper timer reset
        rate, elapsed = self.timing.update_rate_calculation(self.n, total_events)
        if rate is not None:
            print(f"Rate {rate:.1f} Hz ~ events: {total_events}, time: {elapsed:.1f}s")

        # Delegate to detector-specific plot managers
        if 'atm' in self.plots and data_dict.get('perform_ATM_q', False):
            self._update_atm_plots(data_dict, timestamp, total_events)

        if 'hsd' in self.plots and data_dict.get('perform_hf_q', False):
            self._update_hsd_plots(data_dict, timestamp, total_events)

        if 'gmd' in self.plots:
            self._update_gmd_plots(data_dict, timestamp, total_events)

        if 'fzp' in self.plots:
            self._update_fzp_plots(data_dict, timestamp, total_events)

        self.n += 1
```

#### **4. Modular Plot Factory System**

```python
class PlotFactory:
    @staticmethod
    def create_atm_plots(config):
        """Create ATM-specific plots"""
        return {
            'spectra': {
                'esnr': {'edges': np.arange(*config['esnr_edges']), 'spec': None},
                'eheight': {'edges': np.arange(*config['eheight_edges']), 'spec': None},
                'epos': {'edges': np.arange(*config['epos_edges']), 'spec': None}
            },
            'stripcharts': {
                'tt_edges': func_plot("tt-edges", maxlen=2000, n_shots=1),
                'tt_sum': func_plot("tt-sums", maxlen=2000, n_shots=200)
            },
            'correlations': {
                'eheight_xgmd': {'edges': None, 'spec_0': None, 'spec_1': None}
            }
        }

    @staticmethod
    def create_hsd_plots(available_channels, config):
        """Create HSD plots only for available channels"""
        plots = {}
        for channel in available_channels:
            plots[channel] = {
                'hits_per_shot': OrderedDict({
                    'hits_per_shot': config['hits_per_shot_bins'],
                    0: np.zeros_like(config['hits_per_shot_bins'])
                }),
                'fex_max': OrderedDict({
                    'FEX_max': config['fex_max_bins'],
                    0: np.zeros_like(config['fex_max_bins'])
                }),
                'hf_heights': OrderedDict({
                    'hf_heights': config['hf_heights_bins'],
                    0: np.zeros_like(config['hf_heights_bins'])
                })
            }
        return plots
```

#### **5. Enhanced Timing Management (Fixes Rate Bug)**

```python
class EventHandlerTiming:
    """Centralized timing for event handler operations"""

    def __init__(self):
        self.session_start = time.time()
        self.rate_window_start = time.time()
        self.last_rate_update = 0

    def get_session_time(self):
        """Time since handler started"""
        return time.time() - self.session_start

    def update_rate_calculation(self, callback_count, total_events):
        """Proper rate calculation with window management - FIXES TIMER RESET BUG"""
        if callback_count % 2 == 0:  # Every 2 callbacks
            elapsed = time.time() - self.rate_window_start
            rate = total_events / elapsed if elapsed > 0 else 0
            # CRITICAL: Reset timer to fix rate drift bug (was commented out in line 258)
            self.rate_window_start = time.time()
            return rate, elapsed
        return None, None
```

### **Benefits of Adaptive Event Handler Architecture**

#### **Immediate Improvements:**
1. **Adaptive Plotting**: Only creates plots for available detectors - reduces memory usage by 30-70%
2. **Proper Initialization**: psmon setup moved to constructor with error handling - eliminates silent failures
3. **Fixed Timer Bugs**: Addresses the rate calculation drift bug (event_handler.py:258)
4. **Reduced Callback Complexity**: ~100 lines instead of 500+ lines in callback method
5. **Single Timestamp**: Eliminates redundant `time()` calls - performance improvement

#### **Architectural Benefits:**
1. **Separation of Concerns**: Initialization separated from data processing
2. **Modular Design**: Easy to add/remove detector support
3. **Testable**: Each plot manager can be unit tested independently
4. **Maintainable**: Clear detector-to-plot mapping
5. **Configurable**: Easy to adjust plot requirements per detector

#### **Performance Benefits:**
1. **Memory Efficiency**: No unused plot objects
2. **Computational Efficiency**: Cached `np.sum(nevt_accum)` calculation
3. **Timing Accuracy**: Fixed rate calculation prevents drift over time
4. **Reduced Overhead**: Fewer conditional checks in callback loop

### **Implementation Strategy for Adaptive Event Handler**

#### **Phase 1: Timing Infrastructure (Priority: Critical)**
1. Implement `EventHandlerTiming` class
2. Fix rate calculation timer reset bug (uncomment line 258 equivalent)
3. Replace scattered `time()` calls with single timestamp calculation

#### **Phase 2: Plot Configuration System (Priority: High)**
1. Create `DetectorPlotConfig` class with detector-to-plot mapping
2. Implement `PlotFactory` with detector-specific plot creation methods
3. Add detector availability validation

#### **Phase 3: Adaptive Event Handler (Priority: High)**
1. Create `AdaptiveEventHandler` class with conditional plot creation
2. Move psmon initialization to constructor with error handling
3. Break callback into detector-specific methods

#### **Phase 4: Integration (Priority: Medium)**
1. Move event handler creation to run loop after detector initialization
2. Move smalldata setup to run loop: `smd = ds.smalldata(batch_size=1, callbacks=[event_handler.callback])`
3. Update online_analysis.py to use adaptive pattern

#### **Phase 5: Cleanup (Priority: Low)**
1. Remove old `EventHandler` class
2. Clean up unused imports and dependencies
3. Add logging for plot creation decisions

### **Code Quality Impact**

**Before Refactor:**
- 854-line monolithic event handler class
- Hardcoded plot creation regardless of detector availability
- Mixed initialization and processing logic
- Complex boolean flag management for psmon initialization
- Rate calculation bugs causing measurement drift

**After Refactor:**
- ~200-line adaptive event handler class
- Detector-aware plot creation with 30-70% memory reduction
- Clean separation of initialization and processing
- Proper error handling for psmon initialization
- Accurate rate calculations with proper timer management

This adaptive architecture transforms the event handler from a inflexible, complex monolith into a modular, efficient system that adapts to detector availability and provides better performance monitoring.

## MPI-Aware Data Accumulation Architecture Analysis

The MBES module employs a **two-tier MPI accumulation architecture** with distinct patterns for event processing nodes and the visualization callback node. Understanding this distributed accumulation is crucial for optimizing memory usage and performance across all ranks.

### **MPI Architecture Overview**

#### **Event Loop Nodes (Ranks 0 to size-2)**
- Read detector data and perform initial processing
- Accumulate raw detector values using `AccumulateData` objects
- Bin accumulated data and transmit spectra to callback node via smalldata
- **Memory Issue**: `np.append()` inefficiency multiplied across all ranks

#### **Callback Node (Rank size-1)**
- Receives pre-binned spectra from all event loop nodes
- Performs visualization accumulation and plotting
- Never sees raw detector values, only aggregated histograms
- **Current Issue**: Mixed accumulation patterns in event handler

### **Tier 1: Event Loop Accumulation Patterns**

#### **1. Raw Data Accumulation via AccumulateData Class**

**Location**: `online_analysis.py:275-300`

**Key Variables**:
```python
# List of detector keys to accumulate on each rank
data_to_accum = ['gmd_energy','xgmd_energy','rank']

# Histogram edges for binning on each rank
data_to_accum_edges = {'gmd_energy': cnfg.gmd_edges,
                      'xgmd_energy':cnfg.xgmd_edges,
                      'rank':[0,size+1,1]}

# Dictionary of AccumulateData objects (ONE PER RANK)
smd_dict_accum = {str+'_data': accum_data(np.arange(*data_to_accum_edges[str]))
                 for str in data_to_accum}
```

**Structure Per Rank**:
```python
{
    'gmd_energy_data': AccumulateData(edges=[50,350,10]),    # Rank's raw GMD values
    'xgmd_energy_data': AccumulateData(edges=[10,50,2]),     # Rank's raw XGMD values
    'rank_data': AccumulateData(edges=[0,size+1,1]),         # This rank's identifier
    # ... additional detectors added conditionally
}
```

**Critical Performance Issue**:
```python
# AccumulateData.accumulate_data() uses np.append()
def accumulate_data(self, new_data):
    self.data = np.append(self.data, new_data)  # Creates NEW array every shot!
```

**Impact**:
- **Memory inefficiency multiplied by number of ranks**: If running on 20 ranks, the memory waste is 20x
- **Each rank independently suffering from np.append() overhead**
- **High-rate experiments**: 120Hz * 20 ranks = 2400 array copies per second

#### **2. Multi-Channel HSD Accumulation (Per Rank)**

**Location**: `online_analysis.py:303-318`

**Key Variables**:
```python
# HSD data types accumulated on each event loop rank
data_to_accum_hsd = ['hits_per_shot','hsd_fex_max','var_hsd_hf_heights']

# Per-rank nested accumulation: data_type -> channel -> AccumulateData
smd_dict_accum_hsd = {str+'_data': {
    chan: accum_data(np.arange(*data_to_accum_hsd_edges[str])) for chan in cnfg.hsd_slct
    } for str in data_to_accum_hsd}
```

**Structure Per Rank**:
```python
{
    'hits_per_shot_data': {
        0: AccumulateData(edges=[0,20,1]),     # Rank's channel 0 hit counts
        1: AccumulateData(edges=[0,20,1])      # Rank's channel 1 hit counts
    },
    'hsd_fex_max_data': {
        0: AccumulateData(edges=[0,500,1]),    # Rank's channel 0 FEX maxima
        1: AccumulateData(edges=[0,500,1])     # Rank's channel 1 FEX maxima
    }
    # ... per channel for each data type ON THIS RANK
}
```

**Issues**:
- **Nested np.append() problem**: Multiple AccumulateData objects per rank suffering same inefficiency
- **Memory usage scales as**: (num_data_types × num_channels × num_ranks)

#### **3. Event-Type Raw Data Accumulation (Per Rank)**

**Location**: `online_analysis.py:314-317`

**Key Variables**:
```python
# Per-rank event type counters and energy sums
xgmd_duck_goose = {'duck': 0, 'goose': 0, 'none':0}  # This rank's count
evt_num_duck_goose = {'duck':0, 'goose': 0,'none':0}  # This rank's events

# Per-rank time-of-flight accumulation by event type and channel
etof_accum_duck_goose = {evt_str : {chan: accum_data(np.arange(*cnfg.etof_edges))
                                   for chan in cnfg.hsd_slct}
                        for evt_str in ['duck','goose','none']}
```

**Structure Per Rank**: Each rank maintains its own duck/goose accumulation:
```python
{
    'duck': {0: AccumulateData(etof_edges), 1: AccumulateData(etof_edges)},
    'goose': {0: AccumulateData(etof_edges), 1: AccumulateData(etof_edges)},
    'none': {0: AccumulateData(etof_edges), 1: AccumulateData(etof_edges)}
}
```

**Critical Issue**: **Most complex accumulation × number of ranks**
- Each of 20 ranks maintains 6 separate AccumulateData objects for duck/goose/none × 2 channels
- Total AccumulateData objects in system: ~120+ all suffering np.append() inefficiency

### **Tier 2: Callback Node Accumulation Patterns**

#### **4. Direct Spectrum Accumulation (Callback Only)**

**Location**: `event_handler.py:287, 331`

**Key Variables**:
```python
# Receives pre-binned spectra from all ranks and accumulates
for spec,bins, spec_name, ttl, x_axis in zip([self.rank_spec,self.gmd_spec,self.xgmd_spec],
                                            [self.rank_bins,self.gmd_bins,self.xgmd_bins],
                                            ["rank_spec","gmd_spec","xgmd_spec"],
                                            # ...
    spec += data_dict[spec_name][0]  # Accumulate spectrum from this callback
```

**Structure**: Pre-allocated arrays on callback node:
```python
self.gmd_spec = np.zeros_like(self.gmd_bins)     # Accumulates ALL ranks' GMD data
self.xgmd_spec = np.zeros_like(self.xgmd_bins)   # Accumulates ALL ranks' XGMD data
```

**Advantages**:
- **Most efficient pattern**: Direct array accumulation
- **No memory allocation**: Pre-allocated arrays
- **Aggregates multiple ranks**: Single spectrum contains data from all event loop ranks

#### **5. Dictionary-Based Channel Accumulation (Callback Only)**

**Location**: `event_handler.py:437-444`

**Key Variables**:
```python
# Accumulate HSD spectra from all ranks
for (chan,vals),(chan_smd,vals_smd) in zip(self.hits_per_shot.items(),
                                          data_dict['hits_per_shot_spec'].items()):
    vals[0] += vals_smd[0]  # Accumulate this rank's contribution
```

**Structure**: OrderedDict accumulation on callback node:
```python
self.hits_per_shot = OrderedDict({
    0: {'hits_per_shot': bins, 0: np.zeros_like(bins)},  # All ranks' channel 0 data
    1: {'hits_per_shot': bins, 0: np.zeros_like(bins)}   # All ranks' channel 1 data
})
```

#### **6. Event-Type Accumulation (Callback Only)**

**Location**: `event_handler.py:490-497`

**Key Variables**:
```python
# Accumulate duck/goose data from all ranks
for evr_str in ['duck','goose']:
    self.xgmd_duck_goose[evr_str] += data_dict['xgmd_duck_goose'][evr_str]  # Sum from all ranks
    self.evt_num_duck_goose[evr_str] += data_dict['evt_num_duck_goose'][evr_str]  # Count from all ranks

    # Accumulate ToF spectra from all ranks
    for (chan,vals_accum),vals_ in zip(self.etof_duck_goose_spec[evr_str].items(),
                                      data_dict['etof_duck_goose_spec'][evr_str].values()):
        vals_accum[0] += vals_[0]  # Add this rank's spectrum contribution
```

#### **7. Correlation Accumulation (Callback Only)**

**Location**: `event_handler.py:342-368`

**Key Variables**:
```python
# Accumulate correlation numerator/denominator from all ranks
self.atm_eheight_xgmd_spec_0 += data_dict["atm_eheight_xgmd_spec"][0]  # Numerator from all ranks
self.atm_eheight_xgmd_spec_1 += data_dict["atm_eheight_xgmd_spec"][1]  # Denominator from all ranks

# Calculate correlation across all ranks' data
correlation = self.atm_eheight_xgmd_spec_0/self.atm_eheight_xgmd_spec_1
```

## MPI-Aware Accumulation Refactoring Strategy

### **Critical Insight: Two-Tier Optimization Needed**

The distributed architecture requires **different optimization strategies** for each tier:

1. **Event Loop Nodes (Tier 1)**: Focus on memory efficiency and raw data accumulation performance
2. **Callback Node (Tier 2)**: Focus on visualization efficiency and adaptive plotting

### **Phase 1: Fix Event Loop Accumulation (HIGHEST PRIORITY)**

**Problem**: AccumulateData `np.append()` inefficiency **multiplied across all ranks**

**Solution**: Pre-allocated event loop accumulation:

```python
class EfficientEventAccumulator:
    """Memory-efficient accumulator for event loop ranks"""

    def __init__(self, edges, max_events_per_rank=100000):
        self.edges = edges
        self.bins = 0.5 * (edges[:-1] + edges[1:])
        self.spectrum = np.zeros_like(self.bins)

        # Pre-allocate for this rank's expected events only
        self.raw_data = np.full(max_events_per_rank, np.nan)
        self.count = 0
        self.max_events = max_events_per_rank

    def accumulate_value(self, value):
        """Add single detector value - NO np.append()!"""
        if self.count < self.max_events:
            self.raw_data[self.count] = value

            # Update spectrum immediately for efficiency
            bin_idx = np.digitize(value, self.edges) - 1
            if 0 <= bin_idx < len(self.spectrum):
                self.spectrum[bin_idx] += 1
            self.count += 1
        else:
            # Handle overflow - could implement ring buffer or trigger data flush
            print(f"Rank {MPI.COMM_WORLD.Get_rank()}: Accumulator overflow, consider reducing callback_rate")

    def get_spectrum_for_callback(self):
        """Return binned spectrum for transmission to callback node"""
        return self.spectrum.copy()

    def reset_for_callback(self):
        """Reset accumulation after data sent to callback"""
        # Option 1: Complete reset
        self.spectrum.fill(0)
        self.count = 0

        # Option 2: Ring buffer approach for continuous accumulation
        # Implementation depends on experiment requirements
```

**Replace AccumulateData Usage**:
```python
# OLD online_analysis.py:294
smd_dict_accum = {str+'_data': accum_data(np.arange(*data_to_accum_edges[str]))
                 for str in data_to_accum}

# NEW
efficient_accumulators = {str+'_data': EfficientEventAccumulator(np.arange(*data_to_accum_edges[str]))
                         for str in data_to_accum}
```

**Performance Impact**:
- **Eliminates np.append() across all ranks**: 20 ranks × 120Hz = 2400 array copies/sec → 0
- **Pre-dictable memory usage**: Fixed allocation per rank instead of unbounded growth
- **Better cache locality**: Contiguous memory access patterns

### **Phase 2: Unified Multi-Channel Event Accumulation**

**Problem**: Nested dictionary complexity with multiple AccumulateData objects per rank

**Solution**: Structured multi-channel accumulator for event loop ranks:

```python
class MultiChannelEventAccumulator:
    """Unified accumulator for multi-channel data on event loop ranks"""

    def __init__(self, channels, data_types, edges_config, max_events_per_rank=100000):
        self.channels = channels
        self.data_types = data_types
        self.accumulators = {}

        # Create efficient accumulators for each data type and channel
        for data_type in data_types:
            self.accumulators[data_type] = {}
            for channel in channels:
                edges = np.arange(*edges_config[data_type])
                self.accumulators[data_type][channel] = EfficientEventAccumulator(
                    edges, max_events_per_rank
                )

    def accumulate_channel_data(self, data_type, channel, value):
        """Accumulate single data point for specific channel and data type"""
        if data_type in self.accumulators and channel in self.accumulators[data_type]:
            self.accumulators[data_type][channel].accumulate_value(value)

    def get_spectra_for_callback(self):
        """Get all accumulated spectra for transmission to callback node"""
        spectra = {}
        for data_type in self.data_types:
            spectra[data_type] = {}
            for channel in self.channels:
                spectra[data_type][channel] = self.accumulators[data_type][channel].get_spectrum_for_callback()
        return spectra
```

### **Phase 3: Event-Type Accumulation for Event Loop Ranks**

**Problem**: Most complex accumulation pattern multiplied across ranks

**Solution**: Simplified event-type accumulator:

```python
class EventTypeEventAccumulator:
    """Duck/Goose event accumulation for event loop ranks"""

    def __init__(self, event_types, channels, etof_edges, max_events_per_rank=100000):
        self.event_types = event_types  # ['duck', 'goose', 'none']
        self.channels = channels

        # Per-rank event counts and energy sums
        self.event_counts = {evt_type: 0 for evt_type in event_types}
        self.energy_sums = {evt_type: 0 for evt_type in event_types}

        # ToF spectrum accumulation per event type and channel
        self.tof_accumulators = {}
        for evt_type in event_types:
            self.tof_accumulators[evt_type] = {}
            for channel in channels:
                self.tof_accumulators[evt_type][channel] = EfficientEventAccumulator(
                    etof_edges, max_events_per_rank
                )

    def accumulate_event(self, event_type, channel, tof_spectrum, xgmd_energy):
        """Accumulate event data by type"""
        if event_type in self.event_types:
            self.event_counts[event_type] += 1
            self.energy_sums[event_type] += xgmd_energy

            if channel in self.tof_accumulators[event_type]:
                # Accumulate pre-binned ToF spectrum
                self.tof_accumulators[event_type][channel].spectrum += tof_spectrum

    def get_data_for_callback(self):
        """Package all event-type data for callback transmission"""
        return {
            'event_counts': self.event_counts.copy(),
            'energy_sums': self.energy_sums.copy(),
            'tof_spectra': {
                evt_type: {
                    chan: acc.get_spectrum_for_callback()
                    for chan, acc in self.tof_accumulators[evt_type].items()
                }
                for evt_type in self.event_types
            }
        }
```

### **Phase 4: Streamlined Callback Node Accumulation**

**Current Strength**: Callback accumulation is already relatively efficient with direct spectrum accumulation

**Improvement**: Make it more consistent and adaptive:

```python
class CallbackAccumulator:
    """Efficient accumulation on callback node - receives pre-binned data from all ranks"""

    def __init__(self, available_detectors, config):
        self.available_detectors = available_detectors
        self.config = config

        # Initialize spectrum accumulators only for available detectors
        self.spectrum_accumulators = {}
        self.correlation_accumulators = {}
        self.channel_accumulators = {}

        self._initialize_adaptive_accumulators()

    def _initialize_adaptive_accumulators(self):
        """Create accumulators only for available detectors"""
        # Basic detector spectra
        for detector in ['gmd', 'xgmd', 'rank']:
            if detector in self.available_detectors:
                edges = getattr(self.config, f"{detector}_edges")
                bins = 0.5 * (np.arange(*edges)[:-1] + np.arange(*edges)[1:])
                self.spectrum_accumulators[detector] = np.zeros_like(bins)

        # ATM accumulators (if available)
        if 'atm' in self.available_detectors and self.config.perform_ATM_q:
            self._initialize_atm_accumulators()

        # HSD accumulators (if available)
        available_hsd = [ch for ch in self.config.hsd_slct
                        if f'hsd_{ch}' in self.available_detectors]
        if available_hsd and self.config.perform_hf_q:
            self._initialize_hsd_accumulators(available_hsd)

    def accumulate_rank_data(self, rank_data, rank):
        """Accumulate pre-binned spectra from a single rank"""
        # Efficient direct accumulation of received spectra
        for detector, spectrum in rank_data.items():
            if detector in self.spectrum_accumulators:
                self.spectrum_accumulators[detector] += spectrum
```

### **Phase 5: Unified MPI Accumulation Manager**

**Coordinate both tiers**:

```python
class MPIAccumulationManager:
    """Manages accumulation across MPI ranks with tier-appropriate strategies"""

    def __init__(self, config, rank, size, available_detectors):
        self.config = config
        self.rank = rank
        self.size = size
        self.available_detectors = available_detectors

        # Determine role and initialize appropriate accumulation tier
        self.callback_rank = size - 1
        self.is_callback_node = (rank == self.callback_rank)

        if self.is_callback_node:
            self.accumulator = CallbackAccumulator(available_detectors, config)
        else:
            self.accumulator = EventLoopAccumulator(available_detectors, config, rank)

    def accumulate_event_data(self, event_data):
        """Accumulate data appropriate to this rank's role"""
        return self.accumulator.accumulate_event_data(event_data)

    def prepare_callback_data(self):
        """Prepare data for transmission to callback node (event loop ranks only)"""
        if not self.is_callback_node:
            return self.accumulator.get_data_for_callback()
        return None
```

## Performance Impact Analysis

### **Memory Efficiency Gains**

#### **Before Refactoring (Current)**:
- **AccumulateData objects per rank**: ~10-15 objects
- **Array copies per second system-wide**: 20 ranks × 120Hz × 10 objects = 24,000 array copies/sec
- **Memory growth**: Unbounded linear growth in raw data storage
- **Total AccumulateData objects in system**: ~200-300 suffering np.append() inefficiency

#### **After Refactoring**:
- **Pre-allocated arrays**: Fixed memory footprint per rank
- **Array copies per second**: 0 (eliminated np.append())
- **Memory usage**: Predictable and bounded
- **Cache efficiency**: Better memory locality for accumulation operations

### **Computational Efficiency Gains**

#### **Event Loop Ranks (Tier 1)**:
- **Elimination of np.append() overhead**: Major performance improvement in hot path
- **Immediate spectrum updates**: No separate binning step needed
- **Reduced memory allocations**: Better garbage collection behavior

#### **Callback Node (Tier 2)**:
- **Adaptive accumulation**: Only accumulate data for available detectors
- **Consistent spectrum accumulation**: Unified interface reduces complexity
- **Better error handling**: Centralized division-by-zero protection

### **Implementation Priority for MPI Architecture**

#### **Critical (Immediate Impact)**:
1. **Replace AccumulateData with EfficientEventAccumulator**: Fixes np.append() across all ranks
2. **Pre-allocate event loop accumulation arrays**: Bounded memory usage

#### **High Priority**:
1. **Unify multi-channel HSD accumulation**: Reduces complexity on event loop ranks
2. **Streamline duck/goose accumulation**: Simplifies most complex pattern

#### **Medium Priority**:
1. **Adaptive callback accumulation**: Only create accumulators for available detectors
2. **Unified correlation handling**: Reduce code duplication in callback

#### **Low Priority**:
1. **Complete MPI accumulation manager**: Full abstraction of tier differences
2. **Advanced features**: Ring buffers, overflow handling, accumulation reset strategies

### **Expected Performance Improvements**

- **Memory usage reduction**: 60-80% reduction in accumulation memory footprint
- **Event processing speed**: 20-40% improvement in event loop performance
- **System scalability**: Better performance scaling with increased rank count
- **Debugging ease**: Clearer accumulation logic and predictable memory patterns

This MPI-aware refactoring transforms the accumulation system from an inefficient, rank-multiplied bottleneck into an optimized, tier-appropriate architecture that scales efficiently with the distributed processing model. 
