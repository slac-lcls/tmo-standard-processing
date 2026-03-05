"""
TMO Shared Analysis Infrastructure

Provides reusable components for real-time analysis and preprocessing:
- Configuration loading (YAML-based)
- Detector discovery and management
- Performance monitoring
- Analysis utilities
- Accumulator management (real-time analysis)
- Plot managers (real-time analysis)

Usage Examples:

    # Configuration
    from common.config_loader import ConfigLoader
    config = ConfigLoader.from_yaml_dir('mbes/config')

    # Detector Discovery
    from common.detector_manager import AdaptiveDetectorManager
    detector_mgr = AdaptiveDetectorManager(run, config)
    available = detector_mgr.discover_available_detectors()

    # Performance Monitoring
    from common.performance_monitor import PerformanceLogger, PerformanceTimer
    logger = PerformanceLogger(rank)
    with PerformanceTimer(logger, "operation_name"):
        # ... code to time ...
        pass

    # Analysis Helpers
    from common.analysis_helpers import BinHelpers, ConfigHelpers
    bin_edges = BinHelpers.create_bins([0, 1, 2, 3])

    # Accumulator Management
    from common.accumulator_manager import AccumulatorManager
    accum_mgr = AccumulatorManager(config, available_detectors)
    accum_mgr.accumulate(processed_data)

    # Plot Managers
    from common.plot_managers import PlotManager
    # Detector-specific managers to be implemented
"""

# Configuration
from .config_loader import ConfigLoader, Config

# Detector Management
from .detector_manager import (
    AdaptiveDetectorManager,
    DetectorCapability
)
from .performance_monitor import SafeDetector

# Performance Monitoring
from .performance_monitor import (
    PerformanceLogger,
    PerformanceTimer,
    EventHandlerTiming
)

# Analysis Helpers
from .analysis_helpers import (
    BinHelpers,
    ConfigHelpers,
    EventCodeHelpers
)
from .performance_monitor import EfficientEventAccumulator

# Accumulator Management
from .accumulator_manager import AccumulatorManager

# Plot Managers
from .plot_managers import PlotManager

__version__ = '0.1.0'

__all__ = [
    # Configuration
    'ConfigLoader',
    'Config',

    # Detector Management
    'AdaptiveDetectorManager',
    'DetectorCapability',
    'SafeDetector',

    # Performance
    'PerformanceLogger',
    'PerformanceTimer',
    'EventHandlerTiming',

    # Helpers
    'BinHelpers',
    'ConfigHelpers',
    'EventCodeHelpers',
    'EfficientEventAccumulator',

    # Accumulation
    'AccumulatorManager',

    # Plotting
    'PlotManager',
]
