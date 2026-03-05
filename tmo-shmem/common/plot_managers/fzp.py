"""
FZP (Fresnel Zone Plate) Plot Manager

Handles FZP detector plots including single-shot spectra
and decay-averaged spectra.
"""

import numpy as np
from psmon.plots import XYPlot
from psmon import publish
from .base import PlotManager


class FZPPlotManager(PlotManager):
    """Manages FZP-specific plots (single-shot and decay averaged)"""

    def __init__(self, config, size):
        super().__init__('fzp', config, size)
        self.fzp_avg = getattr(config.fzp, 'fzp_avg', 0)  # Decay factor
        if self.fzp_avg > 0:
            self.gamma = 1.0 / self.fzp_avg
        else:
            self.gamma = 0
        self._create_fzp_plots()

    def _create_fzp_plots(self):
        """Create FZP-specific plots"""
        # FZP averaged spectrum with exponential decay
        self.fzp_spec = np.zeros(2048, dtype=float)
        print("✅ Created FZP plotting components")

    def update_plots(self, data_dict, timestamp, total_events):
        """Update FZP plots with new data"""
        if 'fzp' not in data_dict:
            return

        # Single-shot FZP plot
        fzp_single_shot = XYPlot(
            total_events,
            'FZP single shot',
            np.arange(2048),
            data_dict['fzp']
        )
        publish.send('FZP single shot', fzp_single_shot)

        # Update decay-averaged spectrum
        if self.fzp_avg > 0:
            self.fzp_spec = self.gamma * self.fzp_spec + data_dict['fzp']
        else:
            # No decay, just accumulate
            self.fzp_spec += data_dict['fzp']

        # Publish decay-averaged plot
        fzp_decay_plot = XYPlot(
            total_events,
            f"FZP average (decay: {self.fzp_avg})",
            np.arange(2048),
            self.fzp_spec
        )
        publish.send("FZP decay", fzp_decay_plot)
