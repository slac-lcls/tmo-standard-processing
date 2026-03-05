"""
AccumulatorManager - Centralized management of all data product accumulators

This module encapsulates the lifecycle of data accumulators:
1. Creation based on detector capabilities
2. Per-event accumulation
3. Callback data preparation (spectra + correlations)
4. Clearing after callback

Reduces online_analysis.py complexity and makes correlations declarative.
"""

import numpy as np
from .performance_monitor import EfficientEventAccumulator
from .analysis_helpers import BinHelpers, ConfigHelpers


class AccumulatorManager:
    """Manages all data product accumulators including correlations"""

    def __init__(self, detector_manager, config):
        """
        Initialize accumulators for all available data products.

        Args:
            detector_manager: AdaptiveDetectorManager with discovered detectors
            config: Configuration module (config_analysis)
        """
        self.detector_manager = detector_manager
        self.config = config
        self.adaptive_config = detector_manager.get_adaptive_config()
        self.detector_types = detector_manager.detector_types

        # Storage for different accumulator types
        self.basic_accumulators = {}  # Simple 1D accumulators
        self.channel_accumulators = {}  # Per-channel accumulators (HSD)
        self.duck_goose_accumulators = {}  # Duck/goose event classification

        # Initialize based on available detectors
        self._initialize_basic_accumulators()
        self._initialize_channel_accumulators()
        self._initialize_duck_goose_accumulators()

    def _initialize_basic_accumulators(self):
        """Create accumulators for scalar (single-value) data products only.

        This includes energy monitors (GMD, XGMD), ATM parameters, and metadata.
        Multi-channel detectors (HSD, ITOF) are handled separately in _initialize_channel_accumulators.
        """
        # Only create accumulators for scalar data products
        # Multi-channel data (HSD, ITOF) goes through channel accumulators instead
        for data_product in self.adaptive_config['data_products']:
            # Skip HSD and ITOF products - they're all per-channel
            # Check prefixes (hsd_, var_hsd_, itof_) or specific product names
            if (data_product.startswith(('hsd_', 'var_hsd_', 'itof_')) or
                data_product in ('hits_per_shot', 'hsd_times', 'hsd_heights')):
                continue

            edges = ConfigHelpers.get_edges_config(self.config, data_product)
            if edges is not None:
                bins = BinHelpers.create_bins(edges)
                self.basic_accumulators[f'{data_product}_data'] = EfficientEventAccumulator(bins)

        # Add scan value accumulator if scan is running
        if hasattr(self.config, 'processing') and self.config.processing.scan_run:
            if hasattr(self.config, 'scan_bins'):
                scan_edges = self.config.scan_bins[:-1]  # Convert bins to edges
                self.basic_accumulators['scan_val_data'] = EfficientEventAccumulator(scan_edges)

    def _initialize_channel_accumulators(self):
        """Create per-channel accumulators for HSD data"""
        if 'hsd' not in self.detector_types:
            return

        hsd_channels = self.adaptive_config.get('hsd_channels', [])

        # HSD data types that need per-channel accumulators
        hsd_data_types = ['hits_per_shot', 'hsd_fex_max', 'var_hsd_hf_heights']

        for data_type in hsd_data_types:
            edges = ConfigHelpers.get_edges_config(self.config, data_type)
            if edges is not None:
                bins = BinHelpers.create_bins(edges)
                self.channel_accumulators[f'{data_type}_data'] = {
                    chan: EfficientEventAccumulator(bins)
                    for chan in hsd_channels
                }

        # Generic HSD ToF accumulators (if enabled)
        # Only create if enable_tof_spectra flag is set in config
        if 'hsd' in self.detector_types:
            enable_tof = getattr(self.config.hsd, 'enable_tof_spectra', False) if hasattr(self.config, 'hsd') else False

            if enable_tof and hasattr(self.config, 'hsd') and hasattr(self.config.hsd, 'etof_edges'):
                tof_roi = self.config.hsd.etof_edges  # [start, stop, step]
                tof_bins = BinHelpers.create_bins(tof_roi)

                # Create per-channel ToF accumulators (convert hit times to ToF spectra)
                self.channel_accumulators['mrco_tof_data'] = {
                    chan: EfficientEventAccumulator(tof_bins)
                    for chan in hsd_channels
                }

                print(f"✅ Generic HSD ToF accumulators initialized for {len(hsd_channels)} channels (bins: {len(tof_bins)})")

    def _initialize_duck_goose_accumulators(self):
        """Create duck/goose accumulators ONLY for available detectors (fully adaptive)"""
        # Check if event classification is configured
        if not (hasattr(self.config, 'event_classification') and
                getattr(self.config.event_classification, 'duck_sequence', None) and
                getattr(self.config.event_classification, 'goose_sequence', None)):
            return

        # Initialize with event counter (always available)
        self.duck_goose_accumulators = {
            'evt_num': {'duck': 0, 'goose': 0, 'none': 0}
        }

        created_accumulators = ['evt_num']

        # Create XGMD accumulator ONLY if XGMD is available
        if 'xgmd' in self.detector_types:
            self.duck_goose_accumulators['xgmd'] = {'duck': 0, 'goose': 0, 'none': 0}
            created_accumulators.append('xgmd')

        # Create GMD accumulator ONLY if GMD is available
        if 'gmd' in self.detector_types:
            self.duck_goose_accumulators['gmd'] = {'duck': 0, 'goose': 0, 'none': 0}
            created_accumulators.append('gmd')

        # Create ATM SNR accumulator ONLY if ATM is available
        if 'atm' in self.detector_types:
            atm_snr_edges = ConfigHelpers.get_nested_attr(self.config, 'atm.snr_edges')
            if atm_snr_edges is not None:
                bins = BinHelpers.create_bins(atm_snr_edges)
                self.duck_goose_accumulators['atm_esnr'] = {
                    'duck': EfficientEventAccumulator(bins),
                    'goose': EfficientEventAccumulator(bins),
                    'none': EfficientEventAccumulator(bins)
                }
                created_accumulators.append('atm_esnr')

        # Create HSD ToF accumulators ONLY if HSD is available
        if 'hsd' in self.detector_types:
            etof_edges = ConfigHelpers.get_nested_attr(self.config, 'hsd.etof_edges')
            if etof_edges is not None:
                hsd_channels = self.adaptive_config.get('hsd_channels', [])
                bins = BinHelpers.create_bins(etof_edges)
                self.duck_goose_accumulators['etof'] = {}
                for evt_type in ['duck', 'goose', 'none']:
                    self.duck_goose_accumulators['etof'][evt_type] = {
                        chan: EfficientEventAccumulator(bins)
                        for chan in hsd_channels
                    }
                created_accumulators.append(f'etof({len(hsd_channels)} channels)')

        print(f"✅ Duck/goose accumulators initialized for: {', '.join(created_accumulators)}")

    def _validate_value_in_range(self, value, accum_key, bins, data_source=""):
        """
        Validate that a value falls within accumulator bin range.
        Only warns for MASSIVE mismatches (>10x out of range) or unit issues.

        Intentional filtering (e.g., rank=0, low SNR) won't trigger warnings.

        Args:
            value: Value to validate
            accum_key: Name of accumulator for debugging
            bins: Bin edges for the accumulator
            data_source: Optional string describing where data came from

        Returns:
            bool: True if valid, False if out of range
        """
        if bins is None or len(bins) < 2:
            return True  # Can't validate without bin edges

        bin_min, bin_max = bins[0], bins[-1]

        # Check if bins are essentially empty/uninitialized (both 0)
        # Do this BEFORE any range checks to avoid false warnings
        if bin_min == 0 and bin_max == 0:
            # This detector doesn't have bins configured - silently skip
            return False

        bin_range = bin_max - bin_min

        if value < bin_min or value > bin_max:
            # Calculate how far out of range
            if value < bin_min:
                distance = bin_min - value
            else:
                distance = value - bin_max

            # Only warn if MASSIVELY out of range (>10x bin range) or obvious unit issues
            is_massive_mismatch = distance > (10 * bin_range)
            is_unit_issue = (value > 1000 * bin_max) or (value > 1e10)  # Likely samples vs seconds or NaN

            if is_massive_mismatch or is_unit_issue:
                source_str = f" from {data_source}" if data_source else ""
                print(f"⚠️  WARNING: {accum_key} value {value:.3e}{source_str} MASSIVELY out of range [{bin_min:.3f}, {bin_max:.3f}] - will not be accumulated!")

                # Provide specific hints for common issues
                if is_unit_issue and 'tof' in accum_key.lower():
                    print(f"   💡 UNIT ISSUE: Check if values are in SAMPLES vs SECONDS (bin range suggests seconds)")
                elif is_unit_issue:
                    print(f"   💡 Possible NaN or uninitialized value detected")
                return False

            # Small mismatch - silently drop (intentional filtering)
            return False

        return True

    def accumulate(self, processed_data):
        """
        Accumulate all available data products from processed event.

        This replaces ~45 lines of repetitive accumulation code in online_analysis.py.

        Args:
            processed_data: Dict of processed detector values from event_processor
        """
        # Accumulate basic data products
        for data_product in self.adaptive_config['data_products']:
            if data_product in processed_data:
                accumulator_key = f'{data_product}_data'
                if accumulator_key in self.basic_accumulators:
                    value = processed_data[data_product]
                    accum = self.basic_accumulators[accumulator_key]

                    # Validate value is in range (prevents silent failures)
                    if self._validate_value_in_range(value, data_product, accum.bins, "event processor"):
                        accum.accumulate_value(value)
                    else:
                        # Track out-of-range for diagnostics (but don't spam - already warned in _validate)
                        if not hasattr(self, '_oor_warnings'):
                            self._oor_warnings = {}
                        if data_product not in self._oor_warnings:
                            self._oor_warnings[data_product] = 0
                        self._oor_warnings[data_product] += 1

        # Accumulate scan value
        if 'scan_val' in processed_data and 'scan_val_data' in self.basic_accumulators:
            self.basic_accumulators['scan_val_data'].accumulate_value(processed_data['scan_val'])

        # Accumulate HSD channel data
        self._accumulate_hsd_data(processed_data)

        # Accumulate duck/goose classified data
        self._accumulate_duck_goose_data(processed_data)

    def _accumulate_hsd_data(self, processed_data):
        """Accumulate HSD per-channel data"""
        if 'hsd' not in self.detector_types or 'var_hsd_hf_times' not in processed_data:
            return

        # Hits per shot
        for chan, times in processed_data['var_hsd_hf_times'].items():
            if 'hits_per_shot_data' in self.channel_accumulators:
                if chan in self.channel_accumulators['hits_per_shot_data']:
                    self.channel_accumulators['hits_per_shot_data'][chan].accumulate_value(len(times))

        # HSD FEX max
        if 'hsd_fex_max' in processed_data:
            for chan, val in processed_data['hsd_fex_max'].items():
                if 'hsd_fex_max_data' in self.channel_accumulators:
                    if chan in self.channel_accumulators['hsd_fex_max_data']:
                        self.channel_accumulators['hsd_fex_max_data'][chan].accumulate_value(val)

        # HSD heights (multiple values per event)
        if 'var_hsd_hf_heights' in processed_data:
            for chan, heights in processed_data['var_hsd_hf_heights'].items():
                if 'var_hsd_hf_heights_data' in self.channel_accumulators:
                    if chan in self.channel_accumulators['var_hsd_hf_heights_data']:
                        for height in heights:
                            self.channel_accumulators['var_hsd_hf_heights_data'][chan].accumulate_value(height)

        # Generic ToF accumulation (if enabled): Accumulate ToF spectra from hit times
        # This bins the hit times into ToF histograms for each channel
        if 'mrco_tof_data' in self.channel_accumulators:
            # Get HSD bin size from config (physical constant in microseconds)
            HSD_BIN = getattr(self.config.physical, 'hsd_bin_size', 1.6826923076923078e-04)

            for chan, times in processed_data['var_hsd_hf_times'].items():
                if chan in self.channel_accumulators['mrco_tof_data']:
                    accum = self.channel_accumulators['mrco_tof_data'][chan]

                    # Accumulate each hit time into the ToF spectrum with validation
                    for time_val in times:
                        time_in_microseconds = time_val * HSD_BIN  # samples → microseconds
                        if self._validate_value_in_range(time_in_microseconds, f'mrco_tof[ch{chan}]', accum.bins, "HSD hit time"):
                            accum.accumulate_value(time_in_microseconds)
                        else:
                            # Track out-of-range ToF values for diagnostics
                            if not hasattr(self, '_oor_tof_count'):
                                self._oor_tof_count = {}
                            if chan not in self._oor_tof_count:
                                self._oor_tof_count[chan] = 0
                            self._oor_tof_count[chan] += 1

    def _accumulate_duck_goose_data(self, processed_data):
        """Accumulate duck/goose classified data (adaptive - only for available detectors)"""
        if not self.duck_goose_accumulators:
            return

        if 'event_type' not in processed_data:
            return

        evt_type = processed_data['event_type']

        # Always accumulate event counts
        if 'evt_num' in self.duck_goose_accumulators:
            self.duck_goose_accumulators['evt_num'][evt_type] += 1

        # Accumulate XGMD ONLY if accumulator was created (detector available)
        if 'xgmd' in self.duck_goose_accumulators and 'xgmd_energy' in processed_data:
            self.duck_goose_accumulators['xgmd'][evt_type] += processed_data['xgmd_energy']

        # Accumulate GMD ONLY if accumulator was created (detector available)
        if 'gmd' in self.duck_goose_accumulators and 'gmd_energy' in processed_data:
            self.duck_goose_accumulators['gmd'][evt_type] += processed_data['gmd_energy']

        # Accumulate ATM SNR ONLY if accumulator was created (detector available)
        if 'atm_esnr' in self.duck_goose_accumulators and 'atm_esnr' in processed_data:
            value = processed_data['atm_esnr']
            accum = self.duck_goose_accumulators['atm_esnr'][evt_type]
            if self._validate_value_in_range(value, f'atm_esnr[{evt_type}]', accum.bins, "ATM processor"):
                accum.accumulate_value(value)

        # Accumulate ToF data (convert HSD sample numbers to microseconds)
        if 'var_hsd_hf_times' in processed_data and 'etof' in self.duck_goose_accumulators:
            # Get HSD bin size from config (physical constant in microseconds)
            HSD_BIN = getattr(self.config.physical, 'hsd_bin_size', 1.6826923076923078e-04)

            for chan, times in processed_data['var_hsd_hf_times'].items():
                if chan in self.duck_goose_accumulators['etof'].get(evt_type, {}):
                    accum = self.duck_goose_accumulators['etof'][evt_type][chan]
                    for time_val in times:
                        time_in_microseconds = time_val * HSD_BIN  # samples → microseconds
                        if self._validate_value_in_range(time_in_microseconds, f'etof[{evt_type}][ch{chan}]', accum.bins, "HSD ToF"):
                            accum.accumulate_value(time_in_microseconds)
                        else:
                            # Track out-of-range duck/goose ToF values for diagnostics
                            if not hasattr(self, '_oor_dg_tof_count'):
                                self._oor_dg_tof_count = {}
                            key = f'{evt_type}_{chan}'
                            if key not in self._oor_dg_tof_count:
                                self._oor_dg_tof_count[key] = 0
                            self._oor_dg_tof_count[key] += 1

    def prepare_callback_data(self, processed_data):
        """
        Prepare all spectra and correlations for callback.

        This replaces ~55 lines of callback preparation code in online_analysis.py.

        Args:
            processed_data: Latest processed event data (for single-shot plots)

        Returns:
            dict: Complete callback_data with all spectra and correlations
        """
        callback_data = processed_data.copy()

        # Add basic spectra
        for data_product in self.adaptive_config['data_products']:
            accumulator_key = f'{data_product}_data'
            if accumulator_key in self.basic_accumulators:
                spectrum_key = f'{data_product}_spec'
                callback_data[spectrum_key] = [self.basic_accumulators[accumulator_key].get_spectrum_for_callback()]

        # Add scan value spectrum
        if 'scan_val_data' in self.basic_accumulators:
            callback_data['scan_val_spec'] = [self.basic_accumulators['scan_val_data'].get_spectrum_for_callback()]
            if hasattr(self.config, 'scan_bins'):
                callback_data['scan_bins'] = self.config.scan_bins

        # Add HSD spectra
        self._add_hsd_spectra(callback_data, processed_data)

        # Add correlations
        self._add_correlations(callback_data)

        # Add duck/goose spectra
        self._add_duck_goose_spectra(callback_data)

        return callback_data

    def _add_hsd_spectra(self, callback_data, processed_data):
        """Add HSD channel spectra and single-shot data to callback"""
        if 'hsd' not in self.detector_types:
            return

        # Add per-channel spectra (nested dict structure)
        for data_type in ['hits_per_shot', 'hsd_fex_max', 'var_hsd_hf_heights']:
            accumulator_key = f'{data_type}_data'
            if accumulator_key in self.channel_accumulators:
                callback_data[f'{data_type}_spec'] = {
                    chan: [accum.get_spectrum_for_callback()]
                    for chan, accum in self.channel_accumulators[accumulator_key].items()
                }

        # MRCO-specific: Add ToF spectra (nested dict structure)
        if 'mrco_tof_data' in self.channel_accumulators:
            callback_data['mrco_tof_spec'] = {
                chan: [accum.get_spectrum_for_callback()]
                for chan, accum in self.channel_accumulators['mrco_tof_data'].items()
            }

        # Add single-shot waveforms for overlay plot
        # NOTE: PSANA's 'padded' attribute returns times in SECONDS, not samples
        # So we need to convert to microseconds to match our bin edges
        if 'hsd_padded' in processed_data:
            callback_data['hsd_padded'] = {}
            for chan, waveform_dict in processed_data['hsd_padded'].items():
                # PSANA times are in seconds, convert to microseconds
                callback_data['hsd_padded'][chan] = {
                    'times': waveform_dict['times'] * 1e6,  # seconds → microseconds
                    0: waveform_dict[0]
                }

        if 'var_hsd_hf_times' in processed_data and 'var_hsd_hf_heights' in processed_data:
            # Convert hit times from samples to microseconds for waveform overlay plot
            HSD_BIN = getattr(self.config.physical, 'hsd_bin_size', 1.6826923076923078e-04)
            callback_data['hsd_hf'] = {
                chan: {
                    'times': np.array(times) * HSD_BIN,  # Convert samples to microseconds
                    'heights': processed_data['var_hsd_hf_heights'].get(chan, [])
                }
                for chan, times in processed_data['var_hsd_hf_times'].items()
            }

    def _add_correlations(self, callback_data):
        """Add correlation plots (parameter X vs parameter Y)"""
        # Get correlations from config (user-configurable)
        correlations_config = getattr(self.config, 'correlations', {})

        if not correlations_config:
            return  # No correlations requested

        # Process each data product and its correlation targets
        for data_product, target_list in correlations_config.items():
            accumulator_key = f'{data_product}_data'

            # Handle basic (non-channel) correlations
            if accumulator_key in self.basic_accumulators:
                for corr_target in target_list:
                    corr_target_key = f'{corr_target}_data'
                    if corr_target_key not in self.basic_accumulators:
                        continue

                    # Create correlation: data_product binned by corr_target
                    corr_data = self.basic_accumulators[accumulator_key].bin_by_other(
                        self.basic_accumulators[corr_target_key].get_raw_data(),
                        self.basic_accumulators[corr_target_key].bins
                    )

                    # Name: "atm_eheight_xgmd_energy_corr"
                    corr_name = f'{data_product}_{corr_target}_corr'
                    callback_data[corr_name] = corr_data

            # Handle per-channel correlations (HSD)
            elif accumulator_key in self.channel_accumulators:
                for corr_target in target_list:
                    corr_target_key = f'{corr_target}_data'
                    if corr_target_key not in self.basic_accumulators:
                        continue

                    # Create per-channel correlations
                    corr_data = {
                        'bins': self.basic_accumulators[corr_target_key].bins  # Add shared bins for all channels
                    }
                    for chan, accum in self.channel_accumulators[accumulator_key].items():
                        corr_data[chan] = accum.bin_by_other(
                            self.basic_accumulators[corr_target_key].get_raw_data(),
                            self.basic_accumulators[corr_target_key].bins
                        )

                    corr_name = f'{data_product}_{corr_target}_corr'
                    callback_data[corr_name] = corr_data

    def _add_duck_goose_spectra(self, callback_data):
        """Add duck/goose classified spectra (adaptive - only for available detectors)"""
        if not self.duck_goose_accumulators:
            return

        # Always add event count summaries (always available)
        if 'evt_num' in self.duck_goose_accumulators:
            callback_data['evt_num_duck_goose'] = {
                evt_type: self.duck_goose_accumulators['evt_num'][evt_type]
                for evt_type in ['duck', 'goose']
            }

        # Add XGMD summaries ONLY if XGMD accumulator exists (detector was available)
        if 'xgmd' in self.duck_goose_accumulators:
            callback_data['xgmd_duck_goose'] = {
                evt_type: self.duck_goose_accumulators['xgmd'][evt_type]
                for evt_type in ['duck', 'goose']
            }

        # Add GMD summaries ONLY if GMD accumulator exists (detector was available)
        if 'gmd' in self.duck_goose_accumulators:
            callback_data['gmd_duck_goose'] = {
                evt_type: self.duck_goose_accumulators['gmd'][evt_type]
                for evt_type in ['duck', 'goose']
            }

        # Add ATM SNR spectra ONLY if ATM accumulator exists (detector was available)
        if 'atm_esnr' in self.duck_goose_accumulators:
            atm_snr_spec = {}
            for evt_type in ['duck', 'goose', 'none']:
                atm_snr_spec[evt_type] = self.duck_goose_accumulators['atm_esnr'][evt_type].get_spectrum_for_callback()
            callback_data['atm_esnr_duck_goose_spec'] = atm_snr_spec

        # Add ToF spectra ONLY if HSD accumulators exist (detector was available)
        if 'etof' in self.duck_goose_accumulators and self.duck_goose_accumulators['etof']:
            etof_spec = {}
            for evt_type in ['duck', 'goose', 'none']:
                if evt_type in self.duck_goose_accumulators['etof']:
                    etof_spec[evt_type] = {}
                    for chan, accum in self.duck_goose_accumulators['etof'][evt_type].items():
                        etof_spec[evt_type][chan] = accum.get_spectrum_for_callback()
            callback_data['etof_duck_goose_spec'] = etof_spec
            # Debug: print event counts
            evt_counts = self.duck_goose_accumulators['evt_num']
            print(f"🦆🪿 Duck/Goose events: duck={evt_counts['duck']}, goose={evt_counts['goose']}, none={evt_counts['none']}")

        # Print accumulation diagnostics if any values were out of range
        self._print_accumulation_diagnostics()

    def _print_accumulation_diagnostics(self):
        """Print summary of any accumulation issues detected (helps diagnose silent failures)"""
        has_issues = False

        # Check for out-of-range basic data products
        if hasattr(self, '_oor_warnings') and self._oor_warnings:
            has_issues = True
            print(f"\n⚠️  ACCUMULATION WARNINGS - Some values were out of range:")
            for product, count in self._oor_warnings.items():
                print(f"   • {product}: {count} events out of range")

        # Check for out-of-range ToF values
        if hasattr(self, '_oor_tof_count') and self._oor_tof_count:
            has_issues = True
            total_oor = sum(self._oor_tof_count.values())
            print(f"   • MRCO ToF: {total_oor} hits out of range across {len(self._oor_tof_count)} channels")

        # Check for out-of-range duck/goose ToF values
        if hasattr(self, '_oor_dg_tof_count') and self._oor_dg_tof_count:
            has_issues = True
            total_oor = sum(self._oor_dg_tof_count.values())
            print(f"   • Duck/Goose ToF: {total_oor} hits out of range")

        if has_issues:
            print(f"   💡 TIP: Check expert_config.yaml bin edges to ensure they match your data range\n")

    def clear_accumulators(self):
        """Reset all accumulators after callback (adaptive - only clears what was created)"""
        # Clear basic accumulators
        for accum in self.basic_accumulators.values():
            accum.clear_data()

        # Clear channel accumulators
        for data_type_accums in self.channel_accumulators.values():
            for chan_accum in data_type_accums.values():
                chan_accum.clear_data()

        # Clear duck/goose accumulators (only clear what was created)
        if self.duck_goose_accumulators:
            for evt_type in ['duck', 'goose', 'none']:
                # Clear event counter (always exists)
                if 'evt_num' in self.duck_goose_accumulators:
                    self.duck_goose_accumulators['evt_num'][evt_type] = 0

                # Clear XGMD only if it was created
                if 'xgmd' in self.duck_goose_accumulators:
                    self.duck_goose_accumulators['xgmd'][evt_type] = 0

                # Clear GMD only if it was created
                if 'gmd' in self.duck_goose_accumulators:
                    self.duck_goose_accumulators['gmd'][evt_type] = 0

                # Clear ATM SNR only if it was created
                if 'atm_esnr' in self.duck_goose_accumulators:
                    self.duck_goose_accumulators['atm_esnr'][evt_type].clear_data()

                # Clear ToF accumulators only if they were created
                if 'etof' in self.duck_goose_accumulators and evt_type in self.duck_goose_accumulators['etof']:
                    for chan_accum in self.duck_goose_accumulators['etof'][evt_type].values():
                        chan_accum.clear_data()
