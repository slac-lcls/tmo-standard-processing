import time
import logging
import numpy as np
from contextlib import contextmanager
from collections import defaultdict
from mpi4py import MPI

class PerformanceTimer:
    """Context manager for timing operations with automatic validation"""

    def __init__(self, operation_name, logger=None):
        self.operation_name = operation_name
        self.logger = logger
        self.start_time = None
        self.elapsed = None

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.elapsed = time.time() - self.start_time

        # Validate timing (catch obvious errors)
        if self.elapsed < 0 or self.elapsed > 60:
            warning_msg = f"Suspicious timing for '{self.operation_name}': {self.elapsed:.3f}s"
            if self.logger:
                self.logger.warning(warning_msg)
            else:
                print(f"WARNING: {warning_msg}")

class EventHandlerTiming:
    """Centralized timing for event handler operations - fixes rate calculation bugs"""

    def __init__(self):
        self.session_start = time.time()
        self.rate_window_start = time.time()
        self.last_rate_update = 0
        self._cached_session_time = 0

    def get_session_time(self):
        """Single timestamp calculation per callback to avoid multiple time() calls"""
        self._cached_session_time = time.time() - self.session_start
        return self._cached_session_time

    def update_rate_calculation(self, callback_count, total_events):
        """Proper rate calculation with window management - FIXES timer reset bug"""
        if callback_count % 2 == 0:  # Every 2 callbacks
            elapsed = time.time() - self.rate_window_start
            rate = total_events / elapsed if elapsed > 0 else 0

            # CRITICAL: Reset timer to fix rate drift bug (was commented out)
            self.rate_window_start = time.time()
            return rate, elapsed
        return None, None

class PerformanceLogger:
    """Centralized performance monitoring for TMO analysis"""

    def __init__(self, rank=0, size=1, experiment_name="tmo", run_number=0):
        self.rank = rank
        self.size = size
        self.timers = {}
        self.counters = defaultdict(int)

        # Setup structured logging
        self.logger = self._setup_logger(experiment_name, run_number)

    def _setup_logger(self, experiment_name, run_number):
        """Setup structured logging with rank-specific files"""
        logger = logging.getLogger(f"tmo_analysis_rank_{self.rank}")
        logger.setLevel(logging.INFO)

        # Avoid duplicate handlers
        if not logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter(
                f'[Rank {self.rank}] %(asctime)s - %(levelname)s - %(message)s'
            )
            handler.setFormatter(formatter)
            logger.addHandler(handler)

        return logger

    @contextmanager
    def time_context(self, name: str):
        """Context manager for timing code blocks - prevents timer errors"""
        timer = PerformanceTimer(name, self.logger)
        try:
            with timer:
                yield timer
        finally:
            self._record_timing(name, timer.elapsed)

    def _record_timing(self, name: str, elapsed: float):
        """Record timing measurement with validation"""
        if name not in self.timers:
            self.timers[name] = []
        self.timers[name].append(elapsed)
        self.counters[f"{name}_count"] += 1

    def log_performance_summary(self, nevt=0):
        """Comprehensive performance logging with proper formatting"""
        if not self.timers:
            return

        summary = [f"Performance summary after {nevt} events:"]
        for operation, times in self.timers.items():
            if times:
                avg_time = np.mean(times) * 1000  # Convert to ms
                summary.append(f"  {operation}: {avg_time:.2f}ms avg ({len(times)} calls)")

        self.logger.info(" | ".join(summary))

        # Reset timers periodically to avoid memory growth
        if nevt % 10000 == 0:
            self.timers.clear()
            self.counters.clear()

class EfficientEventAccumulator:
    """Memory-efficient accumulator for event loop ranks - replaces AccumulateData"""

    def __init__(self, edges, max_events_per_rank=100000):
        self.edges = edges
        self.bins = 0.5 * (edges[:-1] + edges[1:])
        self.spectrum = np.zeros_like(self.bins)

        # Pre-allocate for this rank's expected events only - NO np.append()!
        self.raw_data = np.full(max_events_per_rank, np.nan)
        self.count = 0
        self.max_events = max_events_per_rank

    def accumulate_value(self, value):
        """Add single detector value - eliminates np.append() inefficiency"""
        if self.count < self.max_events:
            self.raw_data[self.count] = value

            # Update spectrum immediately for efficiency
            bin_idx = np.digitize(value, self.edges) - 1
            if 0 <= bin_idx < len(self.spectrum):
                self.spectrum[bin_idx] += 1
            self.count += 1
        else:
            # Handle overflow gracefully
            print(f"Rank {MPI.COMM_WORLD.Get_rank()}: Accumulator overflow, consider reducing callback_rate")

    def get_spectrum_for_callback(self):
        """Return binned spectrum for transmission to callback node"""
        return self.spectrum.copy()

    def get_raw_data(self):
        """Return raw accumulated values for correlation binning"""
        return self.raw_data[:self.count].copy()

    def bin_by_other(self, other_raw_data, other_bins):
        """
        Bin this accumulator's data by another variable's bins (for correlation plots).

        This creates plots like "parameter A vs parameter B" by:
        1. Taking this accumulator's raw values
        2. Binning them according to another variable's bin edges
        3. Returning sum and count per bin (for averaging)

        Args:
            other_raw_data: Raw values from another accumulator (must match length)
            other_bins: Bin edges to bin by

        Returns:
            dict with keys:
                'bins': The bin centers
                0: Sum of this accumulator's values per bin
                1: Count per bin (for computing average = sum/count)

        Example:
            # ATM edge height vs XGMD energy
            atm_accum.bin_by_other(xgmd_accum.get_raw_data(), xgmd_bins)
            # Returns: {0: [sum of heights for XGMD 10-12], [sum for 12-14], ...
            #           1: [count in 10-12], [count in 12-14], ...}
        """
        # Get this accumulator's raw values
        my_data = self.get_raw_data()

        # Handle mismatched lengths (shouldn't happen in normal operation)
        min_len = min(len(my_data), len(other_raw_data))
        my_data = my_data[:min_len]
        other_data_trimmed = other_raw_data[:min_len]

        # Initialize output arrays
        data_sum = np.zeros_like(other_bins)
        data_count = np.zeros_like(other_bins)

        # Bin my_data according to other_data's values
        bin_indices = np.digitize(other_data_trimmed, other_bins) - 1

        # Accumulate sum and count per bin
        np.add.at(data_sum, bin_indices, my_data)
        np.add.at(data_count, bin_indices, 1)

        return {
            'bins': other_bins,
            0: data_sum,
            1: data_count
        }

    def clear_data(self):
        """Reset accumulator data after callback"""
        self.spectrum.fill(0)
        self.raw_data.fill(np.nan)
        self.count = 0

    def reset_for_callback(self):
        """Reset accumulation after data sent to callback"""
        self.spectrum.fill(0)
        self.count = 0

    def get_state(self):
        """Get current state for checkpointing"""
        return {
            'spectrum': self.spectrum.copy(),
            'count': self.count,
            'raw_data': self.raw_data[:self.count].copy() if self.count > 0 else np.array([])
        }

class SafeDetector:
    """Modern detector wrapper leveraging psana2 patterns"""

    def __new__(cls, run, detector_name: str, data_format: str = 'raw', attribute: str = None):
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

            # Create detector instance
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
            if result is None:
                self._failed_count += 1
                return None

            # Check for sentinel values
            if isinstance(result, np.ndarray):
                if np.any(np.isnan(result)) or np.any(result == -99999):
                    self._failed_count += 1
                    return None
            elif isinstance(result, (int, float)):
                if np.isnan(result) or result == -99999:
                    self._failed_count += 1
                    return None

            return result

        except Exception:
            self._failed_count += 1
            return None

    @property
    def failure_count(self):
        """Get detector failure count for monitoring"""
        return self._failed_count


