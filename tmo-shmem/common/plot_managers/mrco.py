"""
MRCO Plot Manager

Handles plotting for 16-channel multi-port MRCO detector (angle-resolved photoelectron spectroscopy)
"""

import numpy as np
from psmon.plots import Image, MultiPlot, XYPlot
from psmon import publish
from .base import PlotManager


class MRCOPlotManager(PlotManager):
    """
    Manages plots for 16-port MRCO detector

    The MRCO detector has 16 ports arranged at 22.5° intervals around a circle,
    providing angle-resolved photoelectron spectroscopy.

    Plots:
    - Multi-panel time-of-flight (16 subplots in 4x4 grid)
    - Hit rate per port
    - Integrated spectrum (sum of all ports)
    - Angular distribution
    """

    def __init__(self, config, size):
        super().__init__('mrco', config, size)
        self.num_ports = len(config.hsd.channels) if hasattr(config, 'hsd') else 16
        self.channels = config.hsd.channels if hasattr(config, 'hsd') else list(range(16))
        self.angles = [ch for ch in self.channels]  # Angles in degrees
        self.create_plots()

    def create_plots(self):
        """Create MRCO-specific plots"""

        # Multi-panel TOF (4x4 grid for 16 channels)
        self.plots['mrco_tof_multi'] = MultiPlot(
            self.num_ports,
            title='MRCO 16-Port Time-of-Flight',
            ncols=4
        )

        # Hit rate per port
        self.plots['mrco_hit_rate'] = XYPlot(
            0, 'MRCO Hit Rate',
            self.angles,
            np.zeros(self.num_ports),
            xlabel='Port Angle (degrees)',
            ylabel='Hits/Shot'
        )

        # Integrated spectrum (sum of all ports)
        roi = self.config.hsd.etof_edges if hasattr(self.config, 'hsd') else [0, 59400, 10]
        bins = np.arange(roi[0], roi[1], roi[2])
        self.plots['mrco_integrated'] = XYPlot(
            0, 'MRCO Integrated ToF',
            bins[:-1],
            np.zeros(len(bins) - 1),
            xlabel='Time (samples)',
            ylabel='Counts (all ports)'
        )

        # Angular distribution (integrated over TOF)
        self.plots['mrco_angular'] = XYPlot(
            0, 'MRCO Angular Distribution',
            self.angles,
            np.zeros(self.num_ports),
            xlabel='Port Angle (degrees)',
            ylabel='Total Counts',
            formats='o-'
        )

    def update_plots(self, data, timestamp, total_events):
        """Update MRCO plots with accumulated data (nested dict structure)"""

        # Extract event number from data
        nevt = data.get('nevt', 0)

        # Update multi-panel TOF (nested dict: mrco_tof_spec[channel])
        if 'mrco_tof_spec' in data:
            self.plots['mrco_tof_multi'].clear()

            # Get ToF bins from config
            roi = self.config.hsd.etof_edges if hasattr(self.config, 'hsd') else [0, 59400, 10]
            tof_bins = np.arange(roi[0], roi[1], roi[2])

            for i, channel in enumerate(self.channels):
                if channel in data['mrco_tof_spec']:
                    spectrum_data = data['mrco_tof_spec'][channel]
                    spectrum = spectrum_data[0] if isinstance(spectrum_data, (list, tuple)) else spectrum_data

                    # Create XYPlot for this channel
                    channel_plot = XYPlot(
                        total_events,
                        f'Port {i} ({self.angles[i]}°)',
                        tof_bins[:-1],  # Bin centers
                        spectrum,
                        xlabel='Time (samples)',
                        ylabel='Counts'
                    )
                    self.plots['mrco_tof_multi'].add(channel_plot)

        # Update hit rate (from hits_per_shot_spec nested dict)
        if 'hits_per_shot_spec' in data:
            hit_rates = []
            for channel in self.channels:
                if channel in data['hits_per_shot_spec']:
                    # Get total hits from spectrum (sum of all bins)
                    spectrum_data = data['hits_per_shot_spec'][channel]
                    spectrum = spectrum_data[0] if isinstance(spectrum_data, (list, tuple)) else spectrum_data
                    # Calculate average hits per shot
                    hit_rates.append(np.mean(spectrum) if len(spectrum) > 0 else 0)
                else:
                    hit_rates.append(0)

            if any(h > 0 for h in hit_rates):
                self.plots['mrco_hit_rate'].set(self.angles, hit_rates)

        # Update integrated spectrum (sum over all ports)
        if 'mrco_tof_spec' in data:
            integrated = None
            for channel in self.channels:
                if channel in data['mrco_tof_spec']:
                    spectrum_data = data['mrco_tof_spec'][channel]
                    spectrum = spectrum_data[0] if isinstance(spectrum_data, (list, tuple)) else spectrum_data

                    if integrated is None:
                        integrated = np.array(spectrum)
                    else:
                        integrated += np.array(spectrum)

            if integrated is not None:
                roi = self.config.hsd.etof_edges if hasattr(self.config, 'hsd') else [0, 59400, 10]
                tof_bins = np.arange(roi[0], roi[1], roi[2])
                self.plots['mrco_integrated'].set(tof_bins[:-1], integrated)

        # Update angular distribution (total counts per port)
        if 'mrco_tof_spec' in data:
            angular_dist = []
            for channel in self.channels:
                if channel in data['mrco_tof_spec']:
                    spectrum_data = data['mrco_tof_spec'][channel]
                    spectrum = spectrum_data[0] if isinstance(spectrum_data, (list, tuple)) else spectrum_data
                    angular_dist.append(np.sum(spectrum))
                else:
                    angular_dist.append(0)

            if any(c > 0 for c in angular_dist):
                self.plots['mrco_angular'].set(self.angles, angular_dist)

        # Publish all plots
        self.publish_plots()


class MRCOCorrelationPlotManager(PlotManager):
    """
    Manages correlation plots for MRCO

    Plots:
    - GMD vs XGMD
    - Hits vs GMD
    - Hits vs XGMD
    """

    def __init__(self, config, size):
        super().__init__('mrco_corr', config, size)
        self.create_plots()

    def create_plots(self):
        """Create correlation plots"""

        # GMD vs XGMD
        self.plots['gmd_xgmd'] = Image(
            0, 'GMD vs XGMD',
            np.zeros((10, 10))
        )

        # Hits vs GMD
        self.plots['hits_vs_gmd'] = Image(
            0, 'Hits per Shot vs GMD',
            np.zeros((20, 10))
        )

        # Hits vs XGMD
        self.plots['hits_vs_xgmd'] = Image(
            0, 'Hits per Shot vs XGMD',
            np.zeros((20, 10))
        )

    def update_plots(self, data, timestamp, total_events):
        """Update correlation plots (matching MBES signature)"""

        # Extract event number from data
        nevt = data.get('nevt', 0)

        # GMD vs XGMD correlation
        if 'gmd_xgmd_corr' in data:
            self.plots['gmd_xgmd'].set(data['gmd_xgmd_corr'])

        # Hits vs GMD
        if 'hits_gmd_corr' in data:
            self.plots['hits_vs_gmd'].set(data['hits_gmd_corr'])

        # Hits vs XGMD
        if 'hits_xgmd_corr' in data:
            self.plots['hits_vs_xgmd'].set(data['hits_xgmd_corr'])

        self.publish_plots()


class MRCOScanPlotManager(PlotManager):
    """
    Manages scan-dependent plots for MRCO

    When running scans (e.g., delay scans), creates 2D images showing:
    - TOF spectrum vs scan parameter for each port
    - Integrated TOF vs scan parameter
    - Total yield vs scan parameter
    """

    def __init__(self, config, size, num_ports, scan_bins):
        super().__init__('mrco_scan', config, size)
        self.num_ports = num_ports
        self.scan_bins = scan_bins
        self.num_scan_points = len(scan_bins)

        # TOF bins
        roi = config.hsd.etof_edges if hasattr(config, 'hsd') else [0, 59400, 10]
        self.tof_bins = np.arange(roi[0], roi[1], roi[2])
        self.num_tof_bins = len(self.tof_bins) - 1

        # Initialize accumulators
        self.scan_counts = np.zeros(self.num_scan_points)
        self.scan_spectra = np.zeros((self.num_scan_points, self.num_tof_bins, num_ports))

        self.create_plots()

    def create_plots(self):
        """Create scan-dependent plots"""

        # Scan counts per scan point
        self.plots['scan_counts'] = XYPlot(
            0, 'Scan Counts',
            self.scan_bins,
            np.zeros_like(self.scan_bins),
            xlabel='Scan Parameter',
            ylabel='Events'
        )

        # Multi-panel 2D scan spectra (one for each port)
        self.plots['scan_spectra_multi'] = MultiPlot(
            0, 'Scan Spectra (all ports)', ncols=4
        )

        # Integrated scan spectrum (all ports summed)
        dummy_2d = np.zeros((self.num_tof_bins, self.num_scan_points))
        self.plots['scan_spectra_int'] = Image(
            0, 'Scan Spectrum (integrated)',
            dummy_2d,
            aspect_ratio=self.num_scan_points / self.num_tof_bins
        )

        # Total yield vs scan parameter
        self.plots['scan_yield'] = XYPlot(
            0, 'Scan Yield',
            self.scan_bins,
            np.zeros_like(self.scan_bins),
            xlabel='Scan Parameter',
            ylabel='Total Counts'
        )

    def update_plots(self, data, timestamp, total_events):
        """Update scan plots"""

        # Accumulate scan data
        if 'scan_spectra' in data:
            self.scan_spectra += data['scan_spectra']

        if 'scan_counts' in data:
            self.scan_counts += data['scan_counts']

        # Update scan counts plot
        self.plots['scan_counts'].set(self.scan_bins, self.scan_counts)

        # Update multi-panel scan spectra (per port, 2D images)
        self.plots['scan_spectra_multi'].clear()
        for i in range(self.num_ports):
            # Normalize by counts at each scan point
            spec_2d = self.scan_spectra[:, :, i].T / (self.scan_counts + 1e-10)

            port_img = Image(
                total_events,
                f'Port {i}',
                spec_2d,
                aspect_ratio=self.num_scan_points / self.num_tof_bins
            )
            self.plots['scan_spectra_multi'].add(port_img)

        # Update integrated scan spectrum (all ports summed)
        spec_int_2d = self.scan_spectra.sum(axis=2).T / (self.scan_counts + 1e-10)
        self.plots['scan_spectra_int'].set(spec_int_2d)

        # Update scan yield (total counts vs scan parameter)
        scan_yield = self.scan_spectra.sum(axis=(1, 2))
        self.plots['scan_yield'].set(self.scan_bins, scan_yield)

        self.publish_plots()


class MRCOHistogramPlotManager(PlotManager):
    """
    Manages histogram plots for MRCO

    Per-channel histograms for:
    - Hits per shot
    - FEX max values
    - Hit-finding peak heights
    """

    def __init__(self, config, size, channels):
        super().__init__('mrco_hist', config, size)
        self.channels = channels
        self.create_plots()

    def create_plots(self):
        """Create histogram plots"""

        # GMD histogram
        self.plots['gmd_hist'] = XYPlot(
            0, 'GMD Spectrum',
            [],  # Will be set from data
            [],
            xlabel='GMD (µJ)',
            ylabel='Counts'
        )

        # XGMD histogram
        self.plots['xgmd_hist'] = XYPlot(
            0, 'XGMD Spectrum',
            [],
            [],
            xlabel='XGMD (µJ)',
            ylabel='Counts'
        )

        # Multi-panel hits per shot (one subplot per port)
        self.plots['hits_per_shot_multi'] = MultiPlot(
            0, 'Hits per Shot (all ports)', ncols=4
        )

        # Multi-panel FEX max (one subplot per port)
        self.plots['fex_max_multi'] = MultiPlot(
            0, 'FEX Max (all ports)', ncols=4
        )

        # Multi-panel peak heights (one subplot per port)
        self.plots['peak_heights_multi'] = MultiPlot(
            0, 'Peak Heights (all ports)', ncols=4
        )

    def update_plots(self, data, timestamp, total_events):
        """Update histogram plots (using nested dict structure like MBES)"""

        # GMD histogram
        if 'gmd_energy_spec' in data:
            spec_data = data['gmd_energy_spec']
            if isinstance(spec_data, (list, tuple)) and len(spec_data) >= 1:
                spectrum = spec_data[0]
                # Get bins from config if available, otherwise use indices
                if hasattr(self.config, 'energy_monitors') and hasattr(self.config.energy_monitors, 'gmd_edges'):
                    edges = self.config.energy_monitors.gmd_edges
                    bins = 0.5 * (np.arange(edges[0], edges[1], edges[2])[:-1] + np.arange(edges[0], edges[1], edges[2])[1:])
                else:
                    bins = np.arange(len(spectrum))
                self.plots['gmd_hist'].set(bins, spectrum)

        # XGMD histogram
        if 'xgmd_energy_spec' in data:
            spec_data = data['xgmd_energy_spec']
            if isinstance(spec_data, (list, tuple)) and len(spec_data) >= 1:
                spectrum = spec_data[0]
                # Get bins from config if available, otherwise use indices
                if hasattr(self.config, 'energy_monitors') and hasattr(self.config.energy_monitors, 'xgmd_edges'):
                    edges = self.config.energy_monitors.xgmd_edges
                    bins = 0.5 * (np.arange(edges[0], edges[1], edges[2])[:-1] + np.arange(edges[0], edges[1], edges[2])[1:])
                else:
                    bins = np.arange(len(spectrum))
                self.plots['xgmd_hist'].set(bins, spectrum)

        # Per-channel hits per shot (nested dict structure)
        if 'hits_per_shot_spec' in data:
            self.plots['hits_per_shot_multi'].clear()
            for chan, spectrum_data in data['hits_per_shot_spec'].items():
                if chan in self.channels:
                    spectrum = spectrum_data[0] if isinstance(spectrum_data, (list, tuple)) else spectrum_data
                    # Get bins from config
                    if hasattr(self.config, 'hsd') and hasattr(self.config.hsd, 'hits_per_shot_edges'):
                        edges = self.config.hsd.hits_per_shot_edges
                        bins = 0.5 * (np.arange(edges[0], edges[1], edges[2])[:-1] + np.arange(edges[0], edges[1], edges[2])[1:])
                    else:
                        bins = np.arange(len(spectrum))

                    plot = XYPlot(
                        total_events,
                        f'Ch {chan}',
                        bins,
                        spectrum,
                        xlabel='Hits',
                        ylabel='Counts'
                    )
                    self.plots['hits_per_shot_multi'].add(plot)

        # Per-channel FEX max (nested dict structure)
        if 'hsd_fex_max_spec' in data:
            self.plots['fex_max_multi'].clear()
            for chan, spectrum_data in data['hsd_fex_max_spec'].items():
                if chan in self.channels:
                    spectrum = spectrum_data[0] if isinstance(spectrum_data, (list, tuple)) else spectrum_data
                    # Get bins from config
                    if hasattr(self.config, 'hsd') and hasattr(self.config.hsd, 'fex_max_edges'):
                        edges = self.config.hsd.fex_max_edges
                        bins = 0.5 * (np.arange(edges[0], edges[1], edges[2])[:-1] + np.arange(edges[0], edges[1], edges[2])[1:])
                    else:
                        bins = np.arange(len(spectrum))

                    plot = XYPlot(
                        total_events,
                        f'Ch {chan}',
                        bins,
                        spectrum,
                        xlabel='FEX Max',
                        ylabel='Counts'
                    )
                    self.plots['fex_max_multi'].add(plot)

        # Per-channel peak heights (nested dict structure)
        if 'var_hsd_hf_heights_spec' in data:
            self.plots['peak_heights_multi'].clear()
            for chan, spectrum_data in data['var_hsd_hf_heights_spec'].items():
                if chan in self.channels:
                    spectrum = spectrum_data[0] if isinstance(spectrum_data, (list, tuple)) else spectrum_data
                    # Get bins from config
                    if hasattr(self.config, 'hsd') and hasattr(self.config.hsd, 'hf_heights_edges'):
                        edges = self.config.hsd.hf_heights_edges
                        bins = 0.5 * (np.arange(edges[0], edges[1], edges[2])[:-1] + np.arange(edges[0], edges[1], edges[2])[1:])
                    else:
                        bins = np.arange(len(spectrum))

                    plot = XYPlot(
                        total_events,
                        f'Ch {chan}',
                        bins,
                        spectrum,
                        xlabel='Height',
                        ylabel='Counts'
                    )
                    self.plots['peak_heights_multi'].add(plot)

        self.publish_plots()
