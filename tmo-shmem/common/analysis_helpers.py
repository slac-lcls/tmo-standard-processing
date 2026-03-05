"""
Analysis Helper Functions

Reusable utility functions for TMO MBES analysis.
Consolidates common patterns used across multiple modules.
"""

import numpy as np


class BinHelpers:
    """Helper functions for histogram binning operations"""

    @staticmethod
    def create_bins(edges_config):
        """
        Create bin array from edge configuration.

        Args:
            edges_config: List/tuple of [start, stop, step] or array-like

        Returns:
            np.ndarray: Bin edges

        Examples:
            >>> BinHelpers.create_bins([0, 10, 1])
            array([0, 1, 2, 3, 4, 5, 6, 7, 8, 9])
            >>> BinHelpers.create_bins(np.array([0, 1, 2]))
            array([0, 1, 2])
        """
        if isinstance(edges_config, (list, tuple)) and len(edges_config) == 3:
            return np.arange(*edges_config)
        return np.asarray(edges_config)

    @staticmethod
    def bin_centers(edges):
        """
        Calculate bin centers from bin edges.

        Args:
            edges: Array of bin edges

        Returns:
            np.ndarray: Bin centers (midpoints)

        Examples:
            >>> BinHelpers.bin_centers([0, 1, 2, 3])
            array([0.5, 1.5, 2.5])
        """
        return 0.5 * (edges[:-1] + edges[1:])

    @staticmethod
    def check_overflow_underflow(value, edges):
        """
        Check if value is within bin range.

        Args:
            value: Data value to check
            edges: Bin edges array

        Returns:
            tuple: (in_range, overflow, underflow) boolean flags
        """
        if value < edges[0]:
            return False, False, True
        elif value > edges[-1]:
            return False, True, False
        else:
            return True, False, False


class DataValidation:
    """Helper functions for data validation"""

    @staticmethod
    def is_valid(value):
        """
        Check if value is valid (not None and not NaN).

        Args:
            value: Value to check

        Returns:
            bool: True if valid
        """
        if value is None:
            return False
        if isinstance(value, (int, float)):
            return np.isfinite(value)
        if isinstance(value, np.ndarray):
            return value is not None and value.size > 0
        return True

    @staticmethod
    def filter_valid(data_dict, required_keys):
        """
        Check if all required keys exist and have valid values in dictionary.

        Args:
            data_dict: Dictionary to check
            required_keys: List of required keys

        Returns:
            bool: True if all required keys present with valid values
        """
        return all(
            key in data_dict and DataValidation.is_valid(data_dict[key])
            for key in required_keys
        )


class EventCodeHelpers:
    """Helper functions for event code processing"""

    @staticmethod
    def check_sequence(data, sequence):
        """
        Check if data matches an event code sequence.

        Args:
            data: Event data dictionary
            sequence: List of (field, value) tuples defining the event sequence

        Returns:
            bool: True if all conditions in sequence are met

        Examples:
            >>> data = {'evr': [280, 282], 'dest': 4}
            >>> seq = [('evr', 280), ('evr', 282), ('dest', 4)]
            >>> EventCodeHelpers.check_sequence(data, seq)
            True
        """
        # Check if all required fields are present
        required_fields = set(codes[0] for codes in sequence)
        if not all(field in data for field in required_fields):
            return False

        # Check if all conditions match
        return all(
            data[codes[0]][codes[1]] if codes[0] == "evr" else data[codes[0]] == codes[1]
            for codes in sequence
        )

    @staticmethod
    def classify_event_type(data, type_sequences):
        """
        Classify event into one of multiple types based on event code sequences.

        Args:
            data: Event data dictionary
            type_sequences: Dict mapping type names to sequences
                           e.g., {'duck': [...], 'goose': [...]}

        Returns:
            str: Event type name or 'none' if no match

        Examples:
            >>> data = {'evr': [280, 282], 'dest': 4}
            >>> sequences = {
            ...     'duck': [('evr', 280), ('dest', 4)],
            ...     'goose': [('evr', 281), ('dest', 4)]
            ... }
            >>> EventCodeHelpers.classify_event_type(data, sequences)
            'duck'
        """
        for event_type, sequence in type_sequences.items():
            if EventCodeHelpers.check_sequence(data, sequence):
                return event_type
        return 'none'


class ConfigHelpers:
    """Helper functions for configuration access"""

    @staticmethod
    def get_nested_attr(config, attr_path, default=None):
        """
        Safely get nested attribute from config object.

        Args:
            config: Config object
            attr_path: Dot-separated path (e.g., 'atm.edge_position_edges')
            default: Default value if attribute not found

        Returns:
            Attribute value or default

        Examples:
            >>> class Config: pass
            >>> cnfg = Config()
            >>> cnfg.atm = Config()
            >>> cnfg.atm.edges = [0, 10, 1]
            >>> ConfigHelpers.get_nested_attr(cnfg, 'atm.edges')
            [0, 10, 1]
            >>> ConfigHelpers.get_nested_attr(cnfg, 'missing.attr', default=42)
            42
        """
        parts = attr_path.split('.')
        obj = config

        for part in parts:
            if not hasattr(obj, part):
                return default
            obj = getattr(obj, part)

        return obj

    @staticmethod
    def get_edges_config(config, data_product):
        """
        Get histogram edges for a data product from config.

        Maps data product names to their config locations, handling naming
        mismatches between data products and config structure.

        Args:
            config: Configuration object
            data_product: Name of data product (e.g., 'gmd_energy', 'atm_epos')

        Returns:
            List/array of edges or None if not found

        Examples:
            >>> class Config: pass
            >>> cnfg = Config()
            >>> cnfg.energy_monitors = Config()
            >>> cnfg.energy_monitors.gmd_edges = [50, 350, 10]
            >>> ConfigHelpers.get_edges_config(cnfg, 'gmd_energy')
            [50, 350, 10]
        """
        # Map data product names to their config paths
        # This handles the mismatch between data product names (e.g., 'gmd_energy')
        # and config structure (e.g., 'energy_monitors.gmd_edges')
        config_path_map = {
            'gmd_energy': 'energy_monitors.gmd_edges',
            'xgmd_energy': 'energy_monitors.xgmd_edges',
            'atm_epos': 'atm.edge_position_edges',
            'atm_eheight': 'atm.edge_height_edges',
            'atm_esnr': 'atm.snr_edges',
            'hits_per_shot': 'hsd.hits_per_shot_edges',
            'hsd_fex_max': 'hsd.fex_max_edges',
            'var_hsd_hf_heights': 'hsd.hf_heights_edges',
            'rank': 'mpi.rank_edges'
        }

        # Try mapped path first
        if data_product in config_path_map:
            mapped_value = ConfigHelpers.get_nested_attr(config, config_path_map[data_product])
            if mapped_value is not None:
                return mapped_value

        # Fall back to direct attribute lookup for unmapped products
        edges_attr = f'{data_product}_edges'
        return getattr(config, edges_attr, None)


class ScanHelpers:
    """Helper functions for scan motor handling"""

    @staticmethod
    def normalize_scan_value(scan_detector_func):
        """
        Wrap a scan detector function to always return a scalar value.

        Different EPICS motor detectors return different types:
        - Some return numpy arrays: [value]
        - Some return scalars: value

        This wrapper normalizes both to return a scalar float that can be
        safely accessed without subscripting.

        Args:
            scan_detector_func: PSANA detector function (from exp_run.Detector(motor_name))

        Returns:
            Callable that takes an event and returns a scalar float

        Examples:
            >>> # Array-returning detector (e.g., lxt_ttc in MBES)
            >>> scan_det = run.Detector('lxt_ttc')
            >>> normalized = ScanHelpers.normalize_scan_value(scan_det)
            >>> normalized(evt)  # Returns: 2e-12 (scalar)

            >>> # Scalar-returning detector (e.g., tmo_laser_lens_z in MRCO)
            >>> scan_det = run.Detector('tmo_laser_lens_z')
            >>> normalized = ScanHelpers.normalize_scan_value(scan_det)
            >>> normalized(evt)  # Returns: 12.999079 (scalar)
        """
        def wrapper(evt):
            value = scan_detector_func(evt)
            # Handle array-like returns
            if isinstance(value, (list, np.ndarray)):
                return float(value[0]) if len(value) > 0 else 0.0
            # Handle scalar returns
            return float(value) if value is not None else 0.0
        return wrapper


class PlotHelpers:
    """Helper functions for plot formatting"""

    @staticmethod
    def format_title_with_stats(base_title, min_val, max_val, underflow, overflow, counts):
        """
        Create plot title with statistics.

        Args:
            base_title: Base plot name
            min_val: Minimum observed value
            max_val: Maximum observed value
            underflow: Number of underflow events
            overflow: Number of overflow events
            counts: Number of in-range events

        Returns:
            str: Formatted title string
        """
        return f"{base_title} min:{min_val:.2E}, max:{max_val:.2E}, uflow:{underflow}, oflow:{overflow}, n:{counts}"
