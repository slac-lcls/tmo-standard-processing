"""
Common Event Processors

Shared processor classes for ATM, HSD, and FZP detectors that can be
reused across experiments (MBES, MRCO, etc.).

Also includes AdaptiveEventProcessor which orchestrates all processors.
"""

import numpy as np
from scipy.ndimage.filters import gaussian_filter
from .analysis_helpers import EventCodeHelpers


class ATMProcessor:
    """Processes Angular Time Multiplexing (ATM) detector data.

    Analyzes ATM image data ('imtt') to extract spectroscopic features including edge position,
    edge height, signal-to-noise ratio (SNR), and radial contrast. Maintains an adaptive
    background model that updates on background shots (X-rays off or specific event codes).
    Applies Gaussian filtering to the contrast signal and automatically identifies regions
    of interest (ROI) based on background statistics.
    """

    def __init__(self, atm_analyzer):
        self.atm_analyzer = atm_analyzer

    def process(self, raw_data, processed_data):
        """Process ATM data if available"""
        if 'imtt' not in raw_data:
            return {}

        # Determine if x-rays are on (if dest info available)
        xrays_on_q = processed_data.get('dest', 0) == 4  # TMO destination

        # Convert to float for analysis
        imtt_data = raw_data['imtt'].astype(float)

        # Analyze ATM data
        if self.atm_analyzer.bg is None:
            epos, eheight, esnr, r_contra = -1, -1, -1, -1 * np.ones_like(imtt_data)
        else:
            epos, eheight, esnr, r_contra = self.atm_analyzer.analyze(imtt_data)

        # Check if this is a background shot and update background model
        is_bg = self.atm_analyzer.is_background(xrays_on_q, raw_data.get('evr', []), im=imtt_data)

        if is_bg and np.sum(imtt_data) > 0:
            # Initialize or update background
            if self.atm_analyzer.bg is None:
                print("ATM background initialized")
            self.atm_analyzer.update_background(imtt_data)

            # Update ROI if background collection rate warrants it
            if (1 / (self.atm_analyzer.bg_count + 1) < self.atm_analyzer.roll_rate):
                self.atm_analyzer.roi = self.atm_analyzer.identify_roi()

        # Apply gaussian filter to contrast
        r_contra_filt = gaussian_filter(r_contra, 3)

        return {
            'atm_epos': epos,
            'atm_eheight': eheight,
            'atm_esnr': esnr,
            'atm_r_contra': r_contra,
            'atm_r_contra_filt': r_contra_filt,
            'atm_is_bg': is_bg,
            'atm_bkg': self.atm_analyzer.bg,
            'atm_r_contra_mean': r_contra[self.atm_analyzer.roi].mean() if self.atm_analyzer.roi is not None else 0
        }


class HSDProcessor:
    """Processes High Speed Digitizer (HSD) waveform data.

    Performs hit-finding analysis on digitized waveforms from specified HSD channels to extract
    time-of-flight (ToF) information and peak heights. Processes Feature Extraction (FEX) data
    by applying baseline subtraction and scaling transformations. Returns hit times, peak heights,
    and maximum FEX values for each configured channel.

    Supports both MBES (2-4 channels, negative polarity) and MRCO (16 channels, positive polarity)
    through the flip_polarity parameter.
    """

    def __init__(self, hsd_analyzer, hsd_channels, baseline=4096.0, fex_scale=16, flip_polarity=True, verbose=True):
        """
        Initialize HSD processor

        Args:
            hsd_analyzer: HSD analyzer function for waveform hit-finding
            hsd_channels: List of HSD channel numbers to process
            baseline: Baseline value for FEX processing (default: 4096.0 for MBES, 2048.0 for MRCO)
            fex_scale: Scaling factor for FEX processing (default: 16)
            flip_polarity: If True, apply negative sign to FEX (MBES), if False don't (MRCO)
            verbose: If True, print errors for failed channels (useful for MBES with few channels)
        """
        self.hsd_analyzer = hsd_analyzer
        self.hsd_channels = hsd_channels
        self.baseline = baseline
        self.fex_scale = fex_scale
        self.flip_polarity = flip_polarity
        self.verbose = verbose

    def process(self, raw_data, processed_data):
        """Process HSD data if available"""
        hsd_results = {}

        # Find available HSD data
        hsd_data_keys = [key for key in raw_data.keys() if 'hsd' in key.lower() or 'mrco' in key.lower()]

        if not hsd_data_keys:
            return {}

        # Process available HSD channels
        hsd_hf_times = {}
        hsd_hf_heights = {}
        hsd_fex_max = {}

        for key in hsd_data_keys:
            if key in raw_data and isinstance(raw_data[key], dict):
                for channel, vals in raw_data[key].items():
                    if channel in self.hsd_channels:
                        try:
                            # Apply hit finding analysis
                            hits, params = self.hsd_analyzer(vals, return_processed_waveform=False)
                            hsd_hf_times[channel] = hits
                            hsd_hf_heights[channel] = params.get('peak_heights', [])

                            # Process FEX data and modify original structure
                            if hasattr(vals, '__len__') and len(vals) > 0 and hasattr(vals[0], '__len__'):
                                # Apply polarity based on detector type
                                if self.flip_polarity:
                                    # MBES: negative polarity
                                    raw_data[key][channel][0] = -(vals[0] - self.baseline) / self.fex_scale
                                else:
                                    # MRCO: positive polarity
                                    raw_data[key][channel][0] = (vals[0] - self.baseline) / self.fex_scale
                                hsd_fex_max[channel] = np.max(raw_data[key][channel][0])
                            else:
                                hsd_fex_max[channel] = 0

                        except Exception as e:
                            if self.verbose:
                                print(f"HSD processing failed for channel {channel}: {e}")
                            hsd_hf_times[channel] = []
                            hsd_hf_heights[channel] = []
                            hsd_fex_max[channel] = 0

        # Calculate hits per shot (number of hits found in each channel)
        hits_per_shot = {
            channel: len(times) if isinstance(times, (list, np.ndarray)) else 0
            for channel, times in hsd_hf_times.items()
        }

        # Calculate total hits across all channels (useful for MRCO with many ports)
        total_hits = sum(hits_per_shot.values())

        hsd_results.update({
            'var_hsd_hf_times': hsd_hf_times,
            'var_hsd_hf_heights': hsd_hf_heights,
            'hsd_fex_max': hsd_fex_max,
            'hits_per_shot': hits_per_shot,
            'total_hits_per_shot': total_hits
        })

        return hsd_results


class FZPProcessor:
    """Processes Fresnel Zone Plate (FZP) detector data.

    Removes periodic readout patterns from FZP detector images to improve data quality.
    Uses the FZPAnalyzer from tmo_utils to identify and subtract systematic noise patterns
    with a configurable period (default 8 pixels). Pattern removal is performed in-place
    for memory efficiency.
    """

    def __init__(self):
        # Import here to avoid circular dependency
        import sys
        from pathlib import Path

        # Try to import FZPAnalyzer (may not be available in all environments)
        try:
            # Assuming tmo_utils is in path (added via repo-relative sys.path in experiment code)
            from tmo_utils.tmo_analyzers import FZPAnalyzer

            # Initialize FZP analyzer for pattern removal
            self.fzp_ana = FZPAnalyzer(
                margin=200,
                pattern_period=8,
                midpoint=1024,
                roi=(0, 2043),
                hwhm=0
            )
        except ImportError:
            print("Warning: FZPAnalyzer not available, FZP processing disabled")
            self.fzp_ana = None

    def process(self, raw_data, processed_data):
        """Process FZP data if available"""
        if 'fzp' not in raw_data or self.fzp_ana is None:
            return {}

        # Apply pattern removal
        fzp_data = self.fzp_ana.rm_pattern(
            raw_data['fzp'].astype(np.float32),
            inplace=True
        )

        return {
            'fzp': fzp_data
        }


class AdaptiveEventProcessor:
    """Main event processor that dynamically coordinates processing across multiple detector systems.

    Manages data processing for ATM, HSD, and FZP detectors by delegating to specialized
    processors based on detector availability. Performs basic energy conversions (GMD/XGMD),
    dispatches detector-specific processing, and classifies events as 'duck' or 'goose' based
    on configured event code sequences.
    """

    def __init__(self, available_detectors, adaptive_config, atm_analyzer=None, hsd_analyzer=None,
                 hsd_channels=None, hsd_baseline=4096.0, hsd_fex_scale=16, flip_polarity=True,
                 duck_seq=None, goose_seq=None):
        """
        Initialize adaptive event processor

        Args:
            available_detectors: Dict of available detectors from detector_manager
            adaptive_config: Configuration dict from detector_manager
            atm_analyzer: ATMAnalyzer instance for ATM processing
            hsd_analyzer: HSD analyzer function for waveform hit-finding
            hsd_channels: List of HSD channel numbers (if None, uses adaptive_config)
            hsd_baseline: Baseline value for HSD FEX processing
            hsd_fex_scale: Scaling factor for HSD FEX processing
            flip_polarity: If True, flip HSD polarity (MBES), if False don't (MRCO)
            duck_seq: Sequence of event codes defining 'duck' events
            goose_seq: Sequence of event codes defining 'goose' events
        """
        self.available_detectors = available_detectors
        self.adaptive_config = adaptive_config
        self.detector_types = adaptive_config['available_detector_types']

        # Get HSD channels from config if not provided
        if hsd_channels is None:
            hsd_channels = adaptive_config.get('hsd_channels', [])

        # Only initialize processors for available detector types
        self.processors = {}

        if 'atm' in self.detector_types and atm_analyzer is not None:
            self.processors['atm'] = ATMProcessor(atm_analyzer)

        if 'hsd' in self.detector_types and hsd_analyzer is not None:
            # Determine verbosity based on number of channels (verbose for few channels)
            verbose = len(hsd_channels) <= 4
            self.processors['hsd'] = HSDProcessor(
                hsd_analyzer,
                hsd_channels,
                hsd_baseline,
                hsd_fex_scale,
                flip_polarity=flip_polarity,
                verbose=verbose
            )

        if 'fzp' in self.detector_types:
            self.processors['fzp'] = FZPProcessor()

        # Duck/goose event classification sequences
        self.duck_seq = duck_seq
        self.goose_seq = goose_seq

    def process_event_data(self, data):
        """Process event data using only available detectors"""
        processed_data = data.copy()

        # Process each available detector type
        for detector_type, processor in self.processors.items():
            try:
                processor_result = processor.process(data, processed_data)
                processed_data.update(processor_result)
            except Exception as e:
                print(f"Warning: {detector_type} processing failed: {e}")

        # Add duck/goose event classification (if configured)
        if self.duck_seq and self.goose_seq:
            processed_data.update(self._classify_duck_goose_events(processed_data))

        return processed_data

    def _classify_duck_goose_events(self, data):
        """Classify events as duck/goose/none based on event codes"""
        duck_q = EventCodeHelpers.check_sequence(data, self.duck_seq)
        goose_q = EventCodeHelpers.check_sequence(data, self.goose_seq)
        event_type = 'duck' if duck_q else 'goose' if goose_q else 'none'

        return {
            'duck_q': duck_q,
            'goose_q': goose_q,
            'event_type': event_type
        }
