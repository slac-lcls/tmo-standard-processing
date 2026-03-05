"""
MRCO Event Handler

Extends common.event_handler.AdaptiveEventHandler with MRCO-specific
angular analysis plots.
"""

import sys
from pathlib import Path

# Add tmo-shmem to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from common.event_handler import AdaptiveEventHandler
from common.plot_managers.mrco_angular import MRCOAngularPlotManager


class EventHandler(AdaptiveEventHandler):
    """
    MRCO event handler - extends standard adaptive handler with angular analysis

    MRCO has 16 HSD channels arranged in a circle for angle-resolved
    photoelectron spectroscopy. This handler adds angular analysis plots
    (integrated ToF, angular distribution, hit rate vs angle) on top of
    the standard HSD plots.
    """

    def __init__(self, detector_manager, config, size):
        """
        Initialize MRCO event handler

        Args:
            detector_manager: DetectorManager instance with available detector info
            config: Configuration object
            size: MPI size
        """
        # Call parent constructor
        super().__init__(detector_manager, config, size)

    def _create_adaptive_plot_managers(self):
        """Create standard plot managers + MRCO angular analysis"""

        # Call parent to create standard plot managers (Basic, ATM, HSD, FZP)
        super()._create_adaptive_plot_managers()

        # Add MRCO-specific angular analysis
        if 'hsd' in self.detector_types:
            channels = self.config.hsd.channels if hasattr(self.config, 'hsd') else list(range(16))
            self.plot_managers['mrco_angular'] = MRCOAngularPlotManager(
                self.config, self.size, channels
            )
            print(f"✅ Added MRCO angular analysis for {len(channels)} channels")

    def callback_smd(self, data):
        """
        Callback function for smalldata (MRCO naming convention)

        Just calls parent's callback() method
        """
        self.callback(data)

    def finalize(self):
        """Clean up at end of run"""
        print("MRCO event handler finalized")
