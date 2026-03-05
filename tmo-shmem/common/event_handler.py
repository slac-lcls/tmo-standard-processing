"""
Adaptive Event Handler

Shared event handler that creates plots only for available detectors.
Experiments can subclass and override _create_adaptive_plot_managers()
to add experiment-specific plot managers.
"""

import numpy as np
from psmon import publish
from .performance_monitor import EventHandlerTiming
from .plot_managers.basic import BasicPlotManager
from .plot_managers.atm import ATMPlotManager
from .plot_managers.hsd import HSDPlotManager
from .plot_managers.fzp import FZPPlotManager


class AdaptiveEventHandler:
    """Event handler that creates plots only for available detectors"""

    def __init__(self, detector_manager, config, size):
        self.detector_manager = detector_manager
        self.config = config
        self.size = size

        # Get available detector information
        self.available_detectors = detector_manager.available_detectors
        self.detector_types = detector_manager.detector_types
        self.adaptive_config = detector_manager.get_adaptive_config()

        # Initialize centralized timing
        self.timing = EventHandlerTiming()

        # Initialize psmon
        self._initialize_psmon()

        # Initialize event accumulation
        self.nevt_accum = np.zeros(size)
        self.n = 0

        # Create plot managers only for available detector types
        self.plot_managers = {}
        self._create_adaptive_plot_managers()

    def _initialize_psmon(self):
        """Initialize psmon publishing with proper error handling"""
        try:
            publish.init()
            print("✅ psmon publishing initialized successfully")
        except Exception as e:
            raise RuntimeError(f"psmon initialization failed: {e}")

    def _create_adaptive_plot_managers(self):
        """
        Create plot managers only for available detector types

        Override this method in experiment-specific subclasses to add
        custom plot managers (e.g., MRCO angular analysis).
        """
        print(f"\n🎯 Creating adaptive plots for available detectors:")

        # Basic detectors (always create)
        self.plot_managers['basic'] = BasicPlotManager(
            self.config, self.size, self.detector_types.keys()
        )

        # ATM plots (only if ATM available)
        if 'atm' in self.detector_types:
            self.plot_managers['atm'] = ATMPlotManager(self.config, self.size)

        # HSD plots (only if HSD available)
        if 'hsd' in self.detector_types:
            hsd_channels = self.adaptive_config.get('hsd_channels', [])

            # Check if duck/goose event classification is enabled
            # If 'enabled' flag exists, respect it; otherwise default to True if sequences exist
            enable_duck_goose = False
            if hasattr(self.config, 'event_classification'):
                has_sequences = (
                    hasattr(self.config.event_classification, 'duck_sequence') and
                    self.config.event_classification.duck_sequence and
                    hasattr(self.config.event_classification, 'goose_sequence') and
                    self.config.event_classification.goose_sequence
                )
                # Check enabled flag if it exists, otherwise default to True if sequences present
                enabled_flag = getattr(self.config.event_classification, 'enabled', has_sequences)
                enable_duck_goose = bool(enabled_flag and has_sequences)

            if enable_duck_goose:
                print(f"✅ Duck/Goose event classification ENABLED")
            else:
                print(f"ℹ️  Duck/Goose event classification disabled")

            # Check if ToF spectra are enabled (config flag)
            enable_tof_spectra = getattr(self.config.hsd, 'enable_tof_spectra', False) if hasattr(self.config, 'hsd') else False

            self.plot_managers['hsd'] = HSDPlotManager(
                self.config, self.size, hsd_channels,
                enable_duck_goose=enable_duck_goose,
                enable_tof_spectra=enable_tof_spectra
            )

        # FZP plots (only if FZP available)
        if 'fzp' in self.detector_types:
            self.plot_managers['fzp'] = FZPPlotManager(self.config, self.size)

        print(f"📊 Created {len(self.plot_managers)} plot manager(s)\n")

    def callback(self, data_dict):
        """Streamlined adaptive callback - only processes available detector data"""

        # Update event counts
        self.nevt_accum[data_dict['rank']] = data_dict['nevt_accum']
        self.n += 1

        # Single timestamp calculation
        timestamp = self.timing.get_session_time()

        # Rate calculation with proper timer reset
        total_events = np.sum(self.nevt_accum)
        rate, elapsed = self.timing.update_rate_calculation(self.n, total_events)
        if rate is not None:
            print(f"Rate {rate:.1f} Hz ~ events: {total_events}, time: {elapsed:.1f}s")

        # Update plots using adaptive plot managers
        for manager_name, plot_manager in self.plot_managers.items():
            try:
                plot_manager.update_plots(data_dict, timestamp, total_events)
            except Exception as e:
                print(f"Warning: {manager_name} plot update failed: {e}")


def create_adaptive_event_handler(detector_manager, config, size):
    """Factory function to create adaptive event handler"""
    return AdaptiveEventHandler(detector_manager, config, size)
