"""
ATM (Arrival Time Monitor) Plot Manager

Handles ATM-specific plots including edge detection spectra,
stripcharts, and correlations with energy monitors.
"""

import numpy as np
from psmon.plots import XYPlot
from psmon import publish
from collections import deque
from .base import PlotManager
from ..analysis_helpers import BinHelpers, ConfigHelpers


class func_plot:
    """
    Plotter for a function of n_var variables over a moving window.
    Default values set to calculate the covariance of two parameters.
    """

    def __init__(
        self,
        name,
        n_shots,
        n_var=2,
        maxlen=1000,
        xlabel="",
        ylabel="",
        formats=".",
        func=lambda t1, t2: np.cov(t1, t2)[0, 1] / np.mean(t1),
    ):
        """
        nshots is the number of shots in the moving window
        func is a function of two arrays of variables (to calculate from) which returns a single number (to plot)
        """
        self.name = name
        self.xlabel = xlabel
        self.ylabel = ylabel
        self.formats = formats

        self.x = deque(maxlen=maxlen)
        self.n_var = n_var
        self.ys = [deque(maxlen=n_shots) for dummy in range(n_var)]
        self.f_ys = deque(maxlen=maxlen)
        self.func = func

    def append(self, x, y_nvar):
        if x is None or y_nvar is None:
            return

        if len(y_nvar) != self.n_var:
            print("Length of data inconsistent with function setup")
            return

        self.x.append(x)
        [self.ys[idx].append(y_nvar[idx]) for idx in range(self.n_var)]

        f_ys = self.func(*self.ys)
        if f_ys is not None:
            self.f_ys.append(f_ys)

    def update_plot(self, nevt, send=True):
        good_mask = np.isfinite(np.array(self.f_ys).flatten())
        plot = XYPlot(
            nevt,
            self.name,
            np.array(self.x).flatten()[good_mask],
            np.array(self.f_ys).flatten()[good_mask],
            formats=self.formats,
            xlabel=self.xlabel,
            ylabel=self.ylabel,
        )
        if send:
            publish.send(self.name, plot)
        else:
            return plot


class ATMPlotManager(PlotManager):
    """Manages ATM-specific plots"""

    def __init__(self, config, size):
        super().__init__('atm', config, size)
        self._create_atm_plots()

    def _create_atm_plots(self):
        """Create ATM-specific plots"""
        # ATM spectra
        self.spectra = {
            'esnr': {
                'edges': BinHelpers.create_bins(ConfigHelpers.get_nested_attr(self.config, 'atm.snr_edges', [0, 8, 0.5])),
                'spec': None
            },
            'eheight': {
                'edges': BinHelpers.create_bins(ConfigHelpers.get_nested_attr(self.config, 'atm.edge_height_edges', [0, 1, 0.05])),
                'spec': None
            },
            'epos': {
                'edges': BinHelpers.create_bins(ConfigHelpers.get_nested_attr(self.config, 'atm.edge_position_edges', [0, 2048, 10])),
                'spec': None
            }
        }

        # Initialize spectrum arrays
        for param, spec_info in self.spectra.items():
            bins = BinHelpers.bin_centers(spec_info['edges'])
            self.spectra[param]['bins'] = bins
            self.spectra[param]['spec'] = np.zeros_like(bins)

        # ATM stripcharts
        self.stripcharts = {
            'tt_edges': func_plot(
                "tt-edges",
                maxlen=2000,
                n_shots=1,
                n_var=1,
                func=lambda y: np.mean(y),
                xlabel="time since start (s)",
                ylabel="edge position (pix.)"
            ),
            'tt_sum': func_plot(
                "tt-sums",
                maxlen=2000,
                n_shots=200,
                n_var=1,
                func=lambda y: np.mean(y),
                xlabel="time since start (s)",
                ylabel="tt/tt(bg) avg 400:900"
            )
        }

        # Initialize correlation storage
        self.correlations = {}

        print("✅ Created ATM plotting components")

    def update_plots(self, data_dict, timestamp, total_events):
        """Update ATM plots with new data and correlations"""
        # Friendly names for ATM parameters
        param_display_names = {
            'esnr': 'snr',
            'eheight': 'edge height',
            'epos': 'edge position'
        }

        # Update spectra
        for param in ['atm_esnr', 'atm_eheight', 'atm_epos']:
            if f'{param}_spec' in data_dict:
                param_name = param.replace('atm_', '')
                if param_name in self.spectra:
                    self.spectra[param_name]['spec'] += data_dict[f'{param}_spec'][0]

                    # Publish spectrum with friendly name
                    display_name = param_display_names.get(param_name, param_name)
                    hist_fig = XYPlot(
                        total_events,
                        f"ATM {display_name} spectrum",
                        self.spectra[param_name]['bins'],
                        self.spectra[param_name]['spec'],
                        xlabel=f"{display_name} value"
                    )
                    publish.send(f"ATM {display_name} spectrum", hist_fig)

        # Update stripcharts (if ATM data available)
        if not data_dict.get("atm_is_bg", True) and data_dict.get("imtt", np.array([])).sum() != 0:
            if 'atm_epos' in data_dict:
                self.stripcharts['tt_edges'].append(timestamp, [data_dict['atm_epos']])
                self.stripcharts['tt_edges'].update_plot(total_events, True)

            if 'atm_r_contra_mean' in data_dict:
                self.stripcharts['tt_sum'].append(timestamp, [data_dict['atm_r_contra_mean']])
                self.stripcharts['tt_sum'].update_plot(total_events, True)

        # Update correlation plots
        self._update_correlation_plots(data_dict, total_events)

    def _update_correlation_plots(self, data_dict, total_events):
        """Update ATM correlation plots (ATM parameters vs XGMD)"""
        # ATM edge height vs XGMD
        if 'atm_eheight_xgmd_energy_corr' in data_dict:
            corr_data = data_dict['atm_eheight_xgmd_energy_corr']

            if 'eheight_xgmd' not in self.correlations:
                self.correlations['eheight_xgmd'] = {
                    'sum': np.zeros_like(corr_data['bins']),
                    'count': np.zeros_like(corr_data['bins'])
                }

            self.correlations['eheight_xgmd']['sum'] += corr_data[0]
            self.correlations['eheight_xgmd']['count'] += corr_data[1]

            avg = np.divide(
                self.correlations['eheight_xgmd']['sum'],
                self.correlations['eheight_xgmd']['count'],
                out=np.zeros_like(self.correlations['eheight_xgmd']['sum']),
                where=self.correlations['eheight_xgmd']['count'] > 0
            )

            corr_fig = XYPlot(
                total_events,
                "atm edge height vs xgmd",
                corr_data['bins'],
                avg,
                xlabel="XGMD (µJ)",
                ylabel="Edge Height (ADU)",
                formats="o"
            )
            publish.send("atm_eheight_xgmd_corr", corr_fig)

        # ATM SNR vs XGMD
        if 'atm_esnr_xgmd_energy_corr' in data_dict:
            corr_data = data_dict['atm_esnr_xgmd_energy_corr']

            if 'esnr_xgmd' not in self.correlations:
                self.correlations['esnr_xgmd'] = {
                    'sum': np.zeros_like(corr_data['bins']),
                    'count': np.zeros_like(corr_data['bins'])
                }

            self.correlations['esnr_xgmd']['sum'] += corr_data[0]
            self.correlations['esnr_xgmd']['count'] += corr_data[1]

            avg = np.divide(
                self.correlations['esnr_xgmd']['sum'],
                self.correlations['esnr_xgmd']['count'],
                out=np.zeros_like(self.correlations['esnr_xgmd']['sum']),
                where=self.correlations['esnr_xgmd']['count'] > 0
            )

            corr_fig = XYPlot(
                total_events,
                "atm snr vs xgmd",
                corr_data['bins'],
                avg,
                xlabel="XGMD (µJ)",
                ylabel="SNR",
                formats="o"
            )
            publish.send("atm_snr_xgmd_corr", corr_fig)

        # ATM SNR duck/goose comparison
        if 'atm_esnr_duck_goose_spec' in data_dict:
            duck_goose_data = data_dict['atm_esnr_duck_goose_spec']

            # Get bins from one of the spectra (they're all the same bins)
            if 'duck' in duck_goose_data and len(duck_goose_data['duck']) >= 1:
                duck_spec = duck_goose_data['duck'][0]
                goose_spec = duck_goose_data['goose'][0] if 'goose' in duck_goose_data else np.zeros_like(duck_spec)

                # Get event counts for normalization
                evt_counts = data_dict.get('evt_num_duck_goose', {'duck': 1, 'goose': 1})
                duck_count = max(evt_counts.get('duck', 1), 1)  # Avoid division by zero
                goose_count = max(evt_counts.get('goose', 1), 1)

                # Normalize by event count
                duck_norm = np.array(duck_spec) / duck_count
                goose_norm = np.array(goose_spec) / goose_count

                # Create overlay plot with duck and goose spectra
                # X-axis is single array, Y-axis is list of arrays for overlay
                snr_duck_goose_fig = XYPlot(
                    total_events,
                    "atm snr duck goose",
                    self.spectra['esnr']['bins'],  # Single x-axis bins
                    [duck_norm, goose_norm],       # List of y-arrays for overlay
                    xlabel="SNR",
                    ylabel="Counts (normalized)"
                )
                publish.send("atm snr duck goose", snr_duck_goose_fig)
