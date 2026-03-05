"""
HSD (High-Speed Digitizer) Plot Manager

Handles multi-channel HSD plots including histograms, waveforms,
correlations, and optional ToF spectra or duck/goose event classification.
"""

import numpy as np
from psmon.plots import MultiPlot, XYPlot
from psmon import publish
from .base import PlotManager


class HSDPlotManager(PlotManager):
    """
    Manages HSD-specific plots for multi-channel digitizers

    Supports:
    - Per-channel histograms (hits/shot, FEX max, peak heights)
    - Single-shot waveform overlays
    - Correlation plots (hits vs XGMD)
    - Optional: Duck/goose event-classified ToF spectra
    - Optional: Generic ToF spectra (for MRCO)
    """

    def __init__(self, config, size, hsd_channels,
                 enable_duck_goose=False,
                 enable_tof_spectra=False):
        super().__init__('hsd', config, size)
        self.hsd_channels = hsd_channels
        self.enable_duck_goose = enable_duck_goose
        self.enable_tof_spectra = enable_tof_spectra
        self._create_hsd_plots()

    def _create_hsd_plots(self):
        """Create HSD-specific plots for available channels only"""
        # HSD spectra per channel
        self.spectra = {
            'hits_per_shot': {},
            'hsd_fex_max': {},
            'var_hsd_hf_heights': {}
        }

        # Create spectra only for available channels
        for channel in self.hsd_channels:
            # Hits per shot
            hits_edges = np.arange(*getattr(self.config.hsd, 'hits_per_shot_edges', [0, 20, 1]))
            hits_bins = 0.5 * (hits_edges[:-1] + hits_edges[1:])
            self.spectra['hits_per_shot'][channel] = {
                'edges': hits_edges,
                'bins': hits_bins,
                'spec': np.zeros_like(hits_bins)
            }

            # FEX max
            fex_edges = np.arange(*getattr(self.config.hsd, 'fex_max_edges', [0, 500, 1]))
            fex_bins = 0.5 * (fex_edges[:-1] + fex_edges[1:])
            self.spectra['hsd_fex_max'][channel] = {
                'edges': fex_edges,
                'bins': fex_bins,
                'spec': np.zeros_like(fex_bins)
            }

            # HF heights
            heights_edges = np.arange(*getattr(self.config.hsd, 'hf_heights_edges', [-10, 500, 1]))
            heights_bins = 0.5 * (heights_edges[:-1] + heights_edges[1:])
            self.spectra['var_hsd_hf_heights'][channel] = {
                'edges': heights_edges,
                'bins': heights_bins,
                'spec': np.zeros_like(heights_bins)
            }

        # Duck/Goose ToF spectra (only if enabled - this is event classification!)
        if self.enable_duck_goose:
            self.etof_spectra = {}
            if hasattr(self.config, 'hsd') and hasattr(self.config.hsd, 'etof_edges'):
                etof_edges = np.arange(*self.config.hsd.etof_edges)
                etof_bins = 0.5 * (etof_edges[:-1] + etof_edges[1:])

                for channel in self.hsd_channels:
                    self.etof_spectra[channel] = {
                        'bins': etof_bins,
                        'duck': np.zeros_like(etof_bins),
                        'goose': np.zeros_like(etof_bins),
                        'diff': np.zeros_like(etof_bins)
                    }
            print(f"✅ Created HSD plotting components (with duck/goose event classification) for channels: {self.hsd_channels}")

        # Generic ToF spectra (for MRCO - all events, not classified)
        elif self.enable_tof_spectra:
            self.tof_spectra = {}
            # For MRCO, get ToF edges from hsd config
            if hasattr(self.config, 'hsd') and hasattr(self.config.hsd, 'etof_edges'):
                tof_roi = self.config.hsd.etof_edges  # [start, stop, step]
                tof_edges = np.arange(*tof_roi)
                tof_bins = 0.5 * (tof_edges[:-1] + tof_edges[1:])

                for channel in self.hsd_channels:
                    self.tof_spectra[channel] = {
                        'bins': tof_bins,
                        'spec': np.zeros_like(tof_bins)
                    }
                print(f"✅ Created HSD plotting components (with ToF spectra) for channels: {self.hsd_channels}")
        else:
            print(f"✅ Created HSD plotting components for channels: {self.hsd_channels}")

        # Initialize correlation storage (per-channel)
        self.correlations = {}

    def update_plots(self, data_dict, timestamp, total_events):
        """Update HSD plots with new data"""
        # Friendly names for HSD data types
        hsd_display_names = {
            'hits_per_shot': 'hits per shot',
            'hsd_fex_max': 'FEX maximum',
            'var_hsd_hf_heights': 'hf heights'
        }

        # Update per-channel spectra
        for data_type in ['hits_per_shot', 'hsd_fex_max', 'var_hsd_hf_heights']:
            if f'{data_type}_spec' in data_dict:
                for channel, spectrum_data in data_dict[f'{data_type}_spec'].items():
                    if channel in self.spectra[data_type]:
                        self.spectra[data_type][channel]['spec'] += spectrum_data[0]

        # Publish multi-channel plots with friendly names
        for data_type in self.spectra.keys():
            # Check if THIS specific data type has data in callback
            if f'{data_type}_spec' in data_dict:
                display_name = hsd_display_names.get(data_type, data_type)
                fig = MultiPlot(total_events, display_name, ncols=len(self.hsd_channels))
                for channel in self.hsd_channels:
                    if channel in self.spectra[data_type]:
                        channel_plot = XYPlot(
                            total_events,
                            f"Channel {channel}",
                            self.spectra[data_type][channel]['bins'],
                            self.spectra[data_type][channel]['spec'],
                            xlabel=display_name
                        )
                        fig.add(channel_plot)
                publish.send(display_name, fig)

        # Generic ToF spectra (for MRCO)
        if self.enable_tof_spectra and 'mrco_tof_spec' in data_dict:
            for channel, spectrum_data in data_dict['mrco_tof_spec'].items():
                if channel in self.tof_spectra:
                    spectrum = spectrum_data[0] if isinstance(spectrum_data, (list, tuple)) else spectrum_data
                    self.tof_spectra[channel]['spec'] += spectrum

            # Publish multi-channel ToF plot
            fig = MultiPlot(total_events, "HSD ToF Spectra", ncols=4)
            for channel in self.hsd_channels:
                if channel in self.tof_spectra:
                    channel_plot = XYPlot(
                        total_events,
                        f"Channel {channel}",
                        self.tof_spectra[channel]['bins'],
                        self.tof_spectra[channel]['spec'],
                        xlabel="Time of Flight (µs)"
                    )
                    fig.add(channel_plot)
            publish.send("HSD ToF Spectra", fig)

        # Single-shot waveform overlay (publish every callback)
        self.update_single_shot_plots(data_dict, total_events)

        # Correlation plots
        self._update_correlation_plots(data_dict, total_events)

    def _update_correlation_plots(self, data_dict, total_events):
        """Update HSD correlation plots (hits_per_shot vs XGMD, per channel)"""
        if 'hits_per_shot_xgmd_energy_corr' in data_dict:
            corr_data_all_channels = data_dict['hits_per_shot_xgmd_energy_corr']

            # Extract shared bins (all channels use same XGMD bins)
            shared_bins = corr_data_all_channels.get('bins', None)
            if shared_bins is None:
                return  # No bins available, skip correlation plots

            # Process each channel (skip 'bins' metadata key)
            for channel, corr_data in corr_data_all_channels.items():
                # Skip 'bins' - it's metadata, not channel data
                if channel == 'bins':
                    continue

                corr_key = f'hits_per_shot_xgmd_ch{channel}'

                if corr_key not in self.correlations:
                    self.correlations[corr_key] = {
                        'sum': np.zeros_like(shared_bins),
                        'count': np.zeros_like(shared_bins)
                    }

                self.correlations[corr_key]['sum'] += corr_data[0]
                self.correlations[corr_key]['count'] += corr_data[1]

            # Create multi-panel plot for all channels
            fig = MultiPlot(total_events, "hits per shot vs xgmd", ncols=len(self.hsd_channels))

            for channel in self.hsd_channels:
                corr_key = f'hits_per_shot_xgmd_ch{channel}'
                if corr_key in self.correlations and channel in corr_data_all_channels:
                    avg = np.divide(
                        self.correlations[corr_key]['sum'],
                        self.correlations[corr_key]['count'],
                        out=np.zeros_like(self.correlations[corr_key]['sum']),
                        where=self.correlations[corr_key]['count'] > 0
                    )

                    # Use shared bins for x-axis
                    bins = shared_bins

                    channel_plot = XYPlot(
                        total_events,
                        f"Channel {channel}",
                        bins,
                        avg,
                        xlabel="XGMD (µJ)",
                        ylabel="Hits/Shot",
                        formats="o"
                    )
                    fig.add(channel_plot)

            publish.send("hits per shot vs xgmd", fig)

        # Update duck/goose event-classified ToF plots (only if enabled)
        if self.enable_duck_goose and 'etof_duck_goose_spec' in data_dict:
            etof_data = data_dict['etof_duck_goose_spec']

            # Update spectra for each channel
            for channel in self.hsd_channels:
                if channel not in self.etof_spectra:
                    continue

                # Accumulate duck and goose spectra
                if 'duck' in etof_data and channel in etof_data['duck']:
                    self.etof_spectra[channel]['duck'] += etof_data['duck'][channel]

                if 'goose' in etof_data and channel in etof_data['goose']:
                    self.etof_spectra[channel]['goose'] += etof_data['goose'][channel]

                # Calculate difference
                self.etof_spectra[channel]['diff'] = (
                    self.etof_spectra[channel]['duck'] - self.etof_spectra[channel]['goose']
                )

            # Create and publish overlay plot with all three spectra
            fig = MultiPlot(total_events, "Duck/Goose HSD ToF", ncols=len(self.hsd_channels))

            for channel in self.hsd_channels:
                if channel not in self.etof_spectra:
                    continue

                # Create overlay plot with duck, goose, and difference as a list
                channel_plot = XYPlot(
                    total_events,
                    f"Channel {channel}",
                    self.etof_spectra[channel]['bins'],
                    [
                        self.etof_spectra[channel]['duck'],
                        self.etof_spectra[channel]['goose'],
                        self.etof_spectra[channel]['diff']
                    ],
                    xlabel="Time of Flight (µs)",
                    ylabel="Counts"
                )
                fig.add(channel_plot)

            publish.send("Duck/Goose HSD ToF", fig)

    def update_single_shot_plots(self, data_dict, total_events):
        """Publish single-shot HSD waveform overlaid with hit-finding results"""
        if 'hsd_padded' in data_dict and 'hsd_hf' in data_dict:
            # Create multi-panel plot for all channels
            fig = MultiPlot(total_events, "waveform hit-found superpose", ncols=len(self.hsd_channels))

            for channel in self.hsd_channels:
                if channel in data_dict['hsd_padded'] and channel in data_dict['hsd_hf']:
                    times = data_dict['hsd_padded'][channel]['times']
                    waveform = data_dict['hsd_padded'][channel][0]

                    # Extract hit times and heights from dict structure
                    hit_dict = data_dict['hsd_hf'][channel]
                    hit_times = hit_dict['times']
                    hit_heights = hit_dict['heights']

                    # Create overlay plot: waveform (line) + hits (points)
                    # Use separate x/y arrays for waveform and hits
                    channel_plot = XYPlot(
                        total_events,
                        f"Channel {channel}",
                        [times, hit_times],  # X arrays: full waveform times, sparse hit times
                        [waveform, hit_heights],  # Y arrays: waveform values, hit heights
                        xlabel='Time (µs)',
                        ylabel='signal',
                        formats=["-", "o"]  # Line for waveform, circles for hits
                    )
                    fig.add(channel_plot)

            publish.send("waveform hit-found superpose", fig)
