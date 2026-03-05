"""
Base Plot Manager for TMO Analysis

Provides base class for detector-specific plot managers.
"""

from typing import Dict, Any
from psmon import publish


class PlotManager:
    """
    Base class for all plot managers

    Each detector type can have its own PlotManager subclass that handles
    creating and updating plots specific to that detector.

    Attributes:
        detector_type: Name of detector (e.g., 'atm', 'hsd', 'fzp')
        config: Configuration object
        size: MPI size (for rank-based plots)
        plots: Dict of psmon plot objects
        stripcharts: Dict of stripchart data
        spectra: Dict of spectrum data
    """

    def __init__(self, detector_type: str, config: Any, size: int):
        self.detector_type = detector_type
        self.config = config
        self.size = size
        self.plots = {}
        self.stripcharts = {}
        self.spectra = {}

    def create_plots(self):
        """
        Create all plots for this detector type

        Override in subclasses to create detector-specific plots
        """
        raise NotImplementedError(f"{self.__class__.__name__} must implement create_plots()")

    def update_plots(self, data: Dict[str, Any], nevt: int):
        """
        Update plots with new data

        Args:
            data: Dictionary of accumulated data from accumulator
            nevt: Event number

        Override in subclasses to update detector-specific plots
        """
        raise NotImplementedError(f"{self.__class__.__name__} must implement update_plots()")

    def publish_plots(self):
        """Publish all plots to psmon"""
        for name, plot in self.plots.items():
            publish.send(name, plot)

    def publish_plot(self, name: str):
        """Publish single plot to psmon"""
        if name in self.plots:
            publish.send(name, self.plots[name])
