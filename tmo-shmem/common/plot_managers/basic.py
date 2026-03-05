"""
Basic Plot Manager

Handles basic detector plots including GMD, XGMD, rank distribution,
scan values, and correlations between energy monitors.
"""

import numpy as np
from psmon.plots import XYPlot
from psmon import publish
from .base import PlotManager


class BasicPlotManager(PlotManager):
    """Manages basic detector plots (GMD, XGMD, rank, etc.)"""

    def __init__(self, config, size, detector_types):
        super().__init__('basic', config, size)
        self.detector_types = detector_types
        self._create_basic_plots()

    def _create_basic_plots(self):
        """Create basic plots for available basic detectors"""
        self.spectra = {}

        # GMD spectrum (if available)
        if 'gmd' in self.detector_types:
            gmd_edges = np.arange(*getattr(self.config.energy_monitors, 'gmd_edges', [50, 350, 10]))
            gmd_bins = 0.5 * (gmd_edges[:-1] + gmd_edges[1:])
            self.spectra['gmd'] = {
                'edges': gmd_edges,
                'bins': gmd_bins,
                'spec': np.zeros_like(gmd_bins)
            }

        # XGMD spectrum (if available)
        if 'xgmd' in self.detector_types:
            xgmd_edges = np.arange(*getattr(self.config.energy_monitors, 'xgmd_edges', [10, 50, 2]))
            xgmd_bins = 0.5 * (xgmd_edges[:-1] + xgmd_edges[1:])
            self.spectra['xgmd'] = {
                'edges': xgmd_edges,
                'bins': xgmd_bins,
                'spec': np.zeros_like(xgmd_bins)
            }

        # Rank spectrum (always available)
        rank_edges = np.arange(*getattr(self.config.mpi, 'rank_edges', [0, max(self.size + 1, 10), 1]))
        rank_bins = 0.5 * (rank_edges[:-1] + rank_edges[1:])
        self.spectra['rank'] = {
            'edges': rank_edges,
            'bins': rank_bins,
            'spec': np.zeros_like(rank_bins)
        }

        # Scan value spectrum (if scan is running)
        self.scan_bins = None
        if hasattr(self.config, 'processing') and self.config.processing.scan_run:
            self.scan_bins = getattr(self.config, 'scan_bins', None)
            if self.scan_bins is not None:
                self.spectra['scan_val'] = {
                    'bins': self.scan_bins,
                    'spec': np.zeros_like(self.scan_bins)
                }

        # Initialize correlation storage
        self.correlations = {}

        print(f"✅ Created basic plotting components for: {list(self.spectra.keys())}")

    def update_plots(self, data_dict, timestamp, total_events):
        """Update basic detector plots and correlations"""
        # Map detector type to data product name (detector type != data product name)
        detector_data_map = {
            'gmd': 'gmd_energy',
            'xgmd': 'xgmd_energy',
            'rank': 'rank'
        }

        for detector, data_product in detector_data_map.items():
            if detector in self.spectra and f'{data_product}_spec' in data_dict:
                self.spectra[detector]['spec'] += data_dict[f'{data_product}_spec'][0]

                # Publish spectrum
                hist_fig = XYPlot(
                    total_events,
                    f"{detector} spectrum",
                    self.spectra[detector]['bins'],
                    self.spectra[detector]['spec'],
                    xlabel=f"{detector} value"
                )
                publish.send(f"{detector} spectrum", hist_fig)

        # Scan value spectrum
        if 'scan_val' in self.spectra and 'scan_val_spec' in data_dict:
            self.spectra['scan_val']['spec'] += data_dict['scan_val_spec'][0]

            # Publish scan spectrum
            scan_fig = XYPlot(
                total_events,
                'scan values',
                self.spectra['scan_val']['bins'],
                self.spectra['scan_val']['spec'],
                xlabel='scan motor value'
            )
            publish.send('scan values', scan_fig)

        # Correlation plots
        self._update_correlation_plots(data_dict, total_events)

    def _update_correlation_plots(self, data_dict, total_events):
        """Update correlation plots (GMD vs XGMD, etc.)"""
        # GMD vs XGMD correlation
        if 'gmd_energy_xgmd_energy_corr' in data_dict:
            corr_data = data_dict['gmd_energy_xgmd_energy_corr']

            # Initialize if first time
            if 'gmd_xgmd' not in self.correlations:
                self.correlations['gmd_xgmd'] = {
                    'sum': np.zeros_like(corr_data['bins']),
                    'count': np.zeros_like(corr_data['bins'])
                }

            # Accumulate
            self.correlations['gmd_xgmd']['sum'] += corr_data[0]
            self.correlations['gmd_xgmd']['count'] += corr_data[1]

            # Compute average (avoiding divide by zero)
            avg = np.divide(
                self.correlations['gmd_xgmd']['sum'],
                self.correlations['gmd_xgmd']['count'],
                out=np.zeros_like(self.correlations['gmd_xgmd']['sum']),
                where=self.correlations['gmd_xgmd']['count'] > 0
            )

            # Publish correlation plot
            corr_fig = XYPlot(
                total_events,
                "gmd xgmd corr",
                corr_data['bins'],
                avg,
                xlabel="XGMD (µJ)",
                ylabel="GMD (µJ)",
                formats="o"  # Points, not lines
            )
            publish.send("gmd_xgmd_corr", corr_fig)
