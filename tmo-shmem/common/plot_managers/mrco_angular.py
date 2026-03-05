"""
MRCO Angular Plot Manager

Handles MRCO-specific angular analysis plots that exploit the
geometric arrangement of 16 ports in a circle for angle-resolved
photoelectron spectroscopy.
"""

import numpy as np
from psmon.plots import XYPlot
from psmon import publish
from .base import PlotManager


class MRCOAngularPlotManager(PlotManager):
    """
    Manages MRCO angular analysis plots

    MRCO has 16 ports arranged at 22.5° intervals around a circle.
    This manager handles plots that analyze the angular distribution
    of photoelectrons.

    Plots:
    - Integrated ToF spectrum (sum of all 16 ports)
    - Angular distribution (total counts vs angle)
    - Hit rate vs angle
    """

    def __init__(self, config, size, channels):
        super().__init__('mrco_angular', config, size)
        self.channels = channels
        self.angles = channels  # For MRCO, channel numbers ARE angles in degrees
        self.num_ports = len(channels)
        self.create_plots()

    def create_plots(self):
        """Create MRCO angular analysis plots"""
        # These plots don't need initialization - created fresh each callback
        print(f"✅ Created MRCO angular plotting components for {self.num_ports} ports")

    def update_plots(self, data_dict, timestamp, total_events):
        """Update MRCO angular plots"""

        # Integrated ToF spectrum (sum across all 16 ports)
        if 'mrco_tof_spec' in data_dict:
            integrated = None
            for channel in self.channels:
                if channel in data_dict['mrco_tof_spec']:
                    spectrum_data = data_dict['mrco_tof_spec'][channel]
                    spectrum = spectrum_data[0] if isinstance(spectrum_data, (list, tuple)) else spectrum_data

                    if integrated is None:
                        integrated = np.array(spectrum)
                    else:
                        integrated += np.array(spectrum)

            if integrated is not None:
                # Get ToF bins from config
                roi = self.config.hsd.etof_edges if hasattr(self.config, 'hsd') else [0, 59400, 10]
                tof_bins = np.arange(roi[0], roi[1], roi[2])

                # Create and publish integrated ToF plot
                integrated_plot = XYPlot(
                    total_events,
                    'MRCO Integrated ToF',
                    tof_bins[:-1],
                    integrated,
                    xlabel='Time (samples)',
                    ylabel='Counts (all ports)'
                )
                publish.send('MRCO Integrated ToF', integrated_plot)

            # Angular distribution (total counts per port)
            angular_dist = []
            for channel in self.channels:
                if channel in data_dict['mrco_tof_spec']:
                    spectrum_data = data_dict['mrco_tof_spec'][channel]
                    spectrum = spectrum_data[0] if isinstance(spectrum_data, (list, tuple)) else spectrum_data
                    angular_dist.append(np.sum(spectrum))
                else:
                    angular_dist.append(0)

            if any(c > 0 for c in angular_dist):
                # Create and publish angular distribution plot
                angular_plot = XYPlot(
                    total_events,
                    'MRCO Angular Distribution',
                    self.angles,
                    angular_dist,
                    xlabel='Port Angle (degrees)',
                    ylabel='Total Counts',
                    formats='o-'
                )
                publish.send('MRCO Angular Distribution', angular_plot)

        # Hit rate per port (from hits_per_shot_spec)
        if 'hits_per_shot_spec' in data_dict:
            hit_rates = []
            for channel in self.channels:
                if channel in data_dict['hits_per_shot_spec']:
                    # Calculate average hits per shot from spectrum
                    spectrum_data = data_dict['hits_per_shot_spec'][channel]
                    spectrum = spectrum_data[0] if isinstance(spectrum_data, (list, tuple)) else spectrum_data

                    # Weight each bin by its value and normalize
                    # This gives us the average hits/shot across all events
                    total_hits = np.sum(spectrum)
                    if total_hits > 0:
                        # Calculate weighted average (bin_value * count)
                        bins = np.arange(len(spectrum))
                        weighted_sum = np.sum(bins * spectrum)
                        hit_rate = weighted_sum / total_hits
                    else:
                        hit_rate = 0
                    hit_rates.append(hit_rate)
                else:
                    hit_rates.append(0)

            if any(h > 0 for h in hit_rates):
                # Create and publish hit rate plot
                hit_rate_plot = XYPlot(
                    total_events,
                    'MRCO Hit Rate per Port',
                    self.angles,
                    hit_rates,
                    xlabel='Port Angle (degrees)',
                    ylabel='Average Hits/Shot'
                )
                publish.send('MRCO Hit Rate per Port', hit_rate_plot)
