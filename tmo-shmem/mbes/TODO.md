# MBES Module Refactoring TODO

Based on the comprehensive code review, this document outlines the prioritized action items for improving the MBES module architecture, performance, and maintainability.

## Critical Priority Items (Immediate Impact)

### **1. Performance Infrastructure Fixes**

#### **Rate Tracking Timer Reset Bug - CRITICAL**
- **File**: `event_handler.py:258`
- **Issue**: Commented out timer reset causes rate calculation drift over time
- **Action**: Uncomment `self.t0 = time()` or implement proper rolling rate calculation
- **Impact**: Fixes rate measurements becoming less accurate over time

#### **Replace AccumulateData with EfficientEventAccumulator - CRITICAL**
- **Files**: `online_analysis.py:294`, `event_processor.py:150-199`
- **Issue**: `np.append()` creates new arrays every shot across all MPI ranks
- **Impact**: 20 ranks × 120Hz = 2400 array copies/sec → 0 array copies/sec
- **Memory**: 60-80% reduction in accumulation memory footprint
- **Action**: Implement pre-allocated accumulation arrays for event loop ranks

#### **Cache np.sum(self.nevt_accum) Calculation**
- **File**: `event_handler.py:254-258`
- **Issue**: Calculated 40+ times per callback unnecessarily
- **Action**: Calculate once per callback and cache result
- **Impact**: Reduces computational overhead in critical real-time processing loop

### **2. MPI Helper Rank Detection**
- **Files**: `online_analysis.py` (script level)
- **Issue**: Current code doesn't handle psana2 MPI helper ranks properly
- **Action**: Add `ds.is_srv()` check to skip detector initialization on helper ranks
- **Impact**: Prevents initialization errors on helper ranks

## High Priority Items

### **3. Timing Infrastructure Overhaul**

#### **Implement Centralized PerformanceLogger Class**
- **Files**: `online_analysis.py:260-266`, `event_handler.py:145-260`
- **Issue**: 6+ separate timing systems with manual management across 15+ locations
- **Action**: Replace scattered timing with comprehensive monitoring class using context managers
- **Benefits**: Error-proof timing, automatic validation, centralized reporting

#### **Add Timing Validation with Bounds Checking**
- **Issue**: No validation that timing measurements are physically reasonable
- **Action**: Implement bounds checking to catch obvious timing errors
- **Example**: Flag measurements < 0 or > 60 seconds as suspicious

#### **Replace Timing Print Statements with Proper Logging**
- **Issue**: Print-based reporting instead of proper logging infrastructure
- **Action**: Implement structured logging with configurable levels
- **Benefits**: Better debugging, configurable verbosity, log file management

### **4. Detector Management System Modernization**

#### **Replace Preallocation System with Modern psana Patterns**
- **Files**: `online_analysis.py:347-376`
- **Issue**: Creates dummy functions with fake data instead of leveraging modern psana patterns
- **Action**: Use psana's NaN/-99999 sentinel values instead of preallocation
- **Benefits**: Cleaner code, better error detection, easier debugging

#### **Add RuntimeError for Missing Critical Detectors**
- **Issue**: Missing critical detectors should stop analysis immediately
- **Action**: Implement fail-fast error handling when critical detectors unavailable
- **Benefits**: Clear error reporting, prevents silent failures

### **5. Adaptive Event Handler Architecture**

#### **Implement EventHandlerTiming Class**
- **File**: `event_handler.py:145-260`
- **Issue**: Multiple timer systems (`tstart`, `t0`) with complex initialization
- **Action**: Single timing manager with proper rate windowing
- **Benefits**: Fixes timer reset bug, eliminates initialization complexity

#### **Move psmon Initialization to Constructor with Error Handling**
- **File**: `event_handler.py:246-249`
- **Issue**: psmon initialization mixed with callback logic, silent failures possible
- **Action**: Initialize psmon in constructor with proper exception handling
- **Benefits**: Cleaner separation, explicit error handling

#### **Break Callback into Detector-Specific Methods**
- **File**: `event_handler.py:243-511`
- **Issue**: 500+ line callback method with mixed concerns
- **Action**: Delegate to detector-specific plot managers
- **Benefits**: ~100 line callback vs current 500+, better maintainability

#### **Move Event Handler Creation to Run Loop**
- **Files**: `online_analysis.py:195-199`
- **Issue**: Event handler created before knowing detector availability
- **Action**: Create adaptive event handler after detector initialization
- **Benefits**: Only creates plots for available detectors

#### **Move SmallData Setup to Run Loop with Adaptive Event Handler**
- **Current**: `smd = ds.smalldata(batch_size=1, callbacks=[callback_wrapper])` before detector init
- **New**: `smd = ds.smalldata(batch_size=1, callbacks=[event_handler.callback])` after detector init
- **Benefits**: Event handler adapts to actual detector availability

## Medium Priority Items

### **6. Advanced Accumulation Patterns**

#### **Pre-allocate Event Loop Accumulation Arrays for Bounded Memory Usage**
- **Files**: `online_analysis.py:294-318`
- **Action**: Replace unbounded AccumulateData growth with fixed allocation per rank
- **Benefits**: Predictable memory usage, better performance scaling

#### **Unify Multi-Channel HSD Accumulation**
- **Files**: `online_analysis.py:303-318`
- **Issue**: Nested dictionary complexity with multiple AccumulateData objects per rank
- **Action**: Structured multi-channel accumulator for event loop ranks
- **Benefits**: Reduces complexity on event loop ranks

#### **Streamline Duck/Goose Accumulation**
- **Files**: `online_analysis.py:314-317`, `event_handler.py:490-497`
- **Issue**: Most complex accumulation pattern multiplied across ranks
- **Action**: Simplified event-type accumulator
- **Benefits**: Easier to understand and maintain most complex pattern

#### **Implement Adaptive Plotting Based on Available Detectors**
- **File**: `event_handler.py:61-240`
- **Issue**: All plots created regardless of detector availability
- **Action**: Create plots only for available detectors using DetectorPlotConfig
- **Benefits**: 30-70% memory reduction, cleaner initialization

### **7. Monitoring and Logging Improvements**

#### **Add Comprehensive Detector Availability Logging**
- **Action**: Implement proper print summaries for detector initialization results
- **Benefits**: Better debugging, clear experiment setup verification

#### **Create Detector Health Monitoring Using Failure Count Tracking**
- **Action**: Track and report detector failure statistics
- **Benefits**: Identify problematic detectors, improve data quality assessment

#### **Update online_analysis.py to Use Adaptive Pattern**
- **Action**: Integrate all adaptive components into main analysis script
- **Benefits**: Coherent architecture across all components

## Implementation Timeline

### **Week 1: Critical Fixes**
1. Fix rate tracking timer reset bug (1 line change)
2. Implement basic EfficientEventAccumulator class
3. Add ds.is_srv() helper rank detection

### **Week 2-3: Timing Infrastructure**
1. Implement PerformanceLogger class
2. Replace scattered timing systems
3. Add timing validation and proper logging

### **Week 4-5: Detector Management**
1. Replace preallocation with modern psana patterns
2. Add RuntimeError for critical detector failures
3. Implement SafeDetector wrapper

### **Week 6-8: Adaptive Event Handler**
1. Implement EventHandlerTiming class
2. Move psmon initialization to constructor
3. Break callback into detector-specific methods
4. Move event handler creation to run loop

### **Week 9-12: Advanced Accumulation**
1. Complete EfficientEventAccumulator implementation
2. Unify multi-channel accumulation patterns
3. Streamline duck/goose accumulation
4. Implement adaptive plotting

## Expected Outcomes

### **Performance Improvements**
- **Memory usage reduction**: 60-80% reduction in accumulation memory footprint
- **Event processing speed**: 20-40% improvement in event loop performance
- **System scalability**: Better performance scaling with increased rank count
- **Timing accuracy**: Fixed rate calculations, no drift over time

### **Code Quality Improvements**
- **Maintainability**: Clearer separation of concerns, modular design
- **Debugging**: Structured logging, predictable memory patterns
- **Reliability**: Proper error handling, fail-fast for critical issues
- **Adaptability**: System adapts to actual detector availability

### **Architectural Benefits**
- **MPI-aware design**: Tier-appropriate optimization strategies
- **Modern psana integration**: Leverages psana2 patterns properly
- **Unified interfaces**: Consistent accumulation and timing patterns
- **Testable components**: Individual components can be unit tested

## Risk Mitigation

### **Testing Strategy**
1. **Unit tests** for new accumulation classes
2. **Integration tests** with mock detector data
3. **Performance benchmarks** to validate improvements
4. **Gradual rollout** with ability to revert to original patterns

### **Backward Compatibility**
1. **Preserve data formats** for existing analysis pipelines
2. **Maintain configuration interface** compatibility
3. **Keep original files** as backup during transition
4. **Document migration path** for users

This refactoring transforms the MBES module from a complex, inefficient system into a modern, adaptive, and performant real-time analysis framework while maintaining its sophisticated analytical capabilities.