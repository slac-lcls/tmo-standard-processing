import numpy as np
from collections import defaultdict

class DetectorCapability:
    """Defines what a detector type can provide"""

    @staticmethod
    def get_detector_capabilities():
        return {
            'atm': {
                'provides': ['atm_analysis', 'edge_detection', 'timing_info'],
                'data_products': ['atm_epos', 'atm_eheight', 'atm_esnr', 'atm_r_contra'],
                'correlations': ['xgmd_energy'],  # Correlate ATM params with XGMD
                'plot_types': ['spectra', 'stripcharts', 'correlation_plots'],
                'analysis_flags': ['perform_ATM_q']
            },
            'gmd': {
                'provides': ['energy_measurement', 'pulse_energy'],
                'data_products': ['gmd_energy'],
                'correlations': ['xgmd_energy'],  # GMD vs XGMD correlation
                'plot_types': ['spectra', 'correlation_plots'],
                'analysis_flags': []
            },
            'xgmd': {
                'provides': ['energy_measurement', 'upstream_energy'],
                'data_products': ['xgmd_energy'],
                'correlations': [],  # XGMD is typically the target for correlations
                'plot_types': ['spectra', 'correlation_plots'],
                'analysis_flags': []
            },
            'hsd': {
                'provides': ['time_resolved_data', 'hit_finding', 'waveforms'],
                'data_products': ['hsd_times', 'hsd_heights', 'hits_per_shot'],
                'correlations': ['xgmd_energy'],  # HSD hits per shot vs XGMD
                'plot_types': ['spectra', 'multi_channel', 'duck_goose'],
                'analysis_flags': ['perform_hf_q']
            },
            'itof': {
                'provides': ['ion_tof_data', 'mass_spectra', 'ion_detection'],
                'data_products': ['itof_times', 'itof_peaks', 'itof_spectrum'],
                'correlations': [],
                'plot_types': ['spectra', 'time_series'],
                'analysis_flags': ['perform_itof_q']
            },
            'fzp': {
                'provides': ['x_ray_spectrum', 'piranha_data'],
                'data_products': ['fzp_spectrum'],
                'correlations': [],
                'plot_types': ['single_shot', 'averaged'],
                'analysis_flags': ['perform_fzp_cc_q']
            }
        }

class AdaptiveDetectorManager:
    """Discovers available detectors and creates adaptive configuration"""

    def __init__(self, detector_specs, config, rank=0):
        self.detector_specs = detector_specs
        self.config = config
        self.rank = rank
        self.available_detectors = {}
        self.detector_types = {}
        self.capabilities = DetectorCapability.get_detector_capabilities()

    def discover_available_detectors(self, exp_run):
        """Discover which detectors are actually available in this run"""
        from .performance_monitor import SafeDetector

        available = {}
        detector_types = {}

        for detector_name, data_format, attribute, critical, friendly_name in self.detector_specs:
            safe_detector = SafeDetector(exp_run, detector_name, data_format, attribute)

            if safe_detector is not None:
                # Determine detector type from name
                detector_type = self._identify_detector_type(detector_name)

                available[friendly_name] = {
                    'detector': safe_detector,
                    'type': detector_type,
                    'critical': critical,
                    'spec': (detector_name, data_format, attribute)
                }

                if detector_type not in detector_types:
                    detector_types[detector_type] = []
                detector_types[detector_type].append(friendly_name)

            elif critical:
                # Critical detector missing - warn but continue (MPI ranks may differ)
                print(f"⚠️ Rank {self.rank}: Critical detector {detector_name} not available in DAQ")
            else:
                # Non-critical detector missing - this is normal
                pass

        self.available_detectors = available
        self.detector_types = detector_types
        return available, detector_types

    def _identify_detector_type(self, detector_name):
        """Map detector names to types"""
        name_lower = detector_name.lower()
        if 'atm' in name_lower or 'piranha' in name_lower and 'atm' in name_lower:
            return 'atm'
        elif 'itof' in name_lower:
            return 'itof'
        elif 'hsd' in name_lower:
            return 'hsd'
        elif 'xgmd' in name_lower:
            return 'xgmd'
        elif 'gmd' in name_lower:
            return 'gmd'
        elif 'fzp' in name_lower or 'piranha' in name_lower:
            return 'fzp'
        else:
            return 'unknown'

    def get_adaptive_config(self):
        """Create configuration based only on available detectors"""
        adaptive_config = {
            'available_detector_types': list(self.detector_types.keys()),
            'analysis_flags': {},
            'data_products': [],
            'plot_requirements': {}
        }

        # Set analysis flags based on available detector types
        for detector_type, capability in self.capabilities.items():
            if detector_type in self.detector_types:
                for flag in capability['analysis_flags']:
                    # Only enable if both detector is available AND config allows it
                    original_flag_value = getattr(self.config, flag, False)
                    adaptive_config['analysis_flags'][flag] = original_flag_value

                # Add data products this detector can provide
                adaptive_config['data_products'].extend(capability['data_products'])

                # Add plot requirements
                adaptive_config['plot_requirements'][detector_type] = capability['plot_types']

        # Add metadata data products (not from detectors, but always available)
        adaptive_config['data_products'].append('rank')

        # Special handling for HSD channels
        if 'hsd' in self.detector_types:
            hsd_channels = []
            for det_name in self.detector_types['hsd']:
                # Extract channel info if available
                if hasattr(self.config, 'hsd') and hasattr(self.config.hsd, 'channels'):
                    hsd_channels.extend(self.config.hsd.channels)
            adaptive_config['hsd_channels'] = list(set(hsd_channels))

        return adaptive_config

    def convert_units(self, data):
        """Apply unit conversions to raw detector data based on configuration.

        Args:
            data: Dictionary of detector data

        Returns:
            Dictionary with unit conversions applied in-place
        """
        if not hasattr(self.config, 'unit_conversions'):
            return data

        for detector_name, scale_factor in self.config.unit_conversions.items():
            if detector_name in data:
                data[detector_name] = data[detector_name] * scale_factor

        return data

    def get_data_reader(self):
        """Return a function that reads only available detector data"""
        def read_available_data(evt):
            data = {}
            failed_detectors = []

            for det_name, det_info in self.available_detectors.items():
                value = det_info['detector'](evt)

                if value is None:
                    if det_info['critical']:
                        return None  # Skip shot for critical detector failure
                    else:
                        failed_detectors.append(det_name)
                else:
                    data[det_name] = value

            return data

        return read_available_data

    def print_discovery_summary(self, rank=0):
        """Print summary of discovered detectors"""
        if rank == 0:
            print(f"\n{'='*60}")
            print(f"🔍 DETECTOR DISCOVERY SUMMARY")
            print(f"{'='*60}")

            for detector_type, detectors in self.detector_types.items():
                capability = self.capabilities.get(detector_type, {})
                provides = capability.get('provides', ['unknown'])
                print(f"✅ {detector_type.upper()}: {detectors}")
                print(f"   Capabilities: {', '.join(provides)}")

            missing_types = set(self.capabilities.keys()) - set(self.detector_types.keys())
            if missing_types:
                print(f"\n❌ UNAVAILABLE DETECTOR TYPES:")
                for missing_type in missing_types:
                    print(f"   {missing_type.upper()}")

            print(f"{'='*60}\n")
