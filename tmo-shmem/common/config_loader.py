"""
YAML Configuration Loader for TMO Analysis

Provides nested attribute access to YAML configuration files.

Usage:
    from common.config_loader import ConfigLoader

    # Load from directory (loads user_config.yaml, expert_config.yaml, display_config.yaml)
    config = ConfigLoader.from_yaml_dir('mbes/config')

    # Access nested attributes with dot notation:
    config.experiment.name
    config.detectors.hsd.channels
    config.atm.edge_position_edges

    # Or load single YAML file
    config = ConfigLoader.from_yaml('path/to/config.yaml')
"""

import yaml
from pathlib import Path
from typing import Dict, Any, Optional


class Config:
    """
    Nested configuration object with dot notation access

    Automatically converts nested dicts to Config objects for attribute access,
    except for certain keys that should remain as plain dicts for unpacking
    or passing to external libraries.
    """

    # Keys to keep as plain dicts (for ** unpacking or external lib compatibility)
    DICT_KEYS = {
        'ds_kwarts', 'ATMcnfg', 'correlations', 'hit_finding',
        'plot_formats', 'axis_labels', 'event_labels', 'PSDSkwargs',
        'unit_conversions'  # Fix for detector_manager.convert_units()
    }

    def __init__(self, data: Dict[str, Any]):
        for key, value in data.items():
            if key in self.DICT_KEYS:
                # Keep as plain dict
                setattr(self, key, value)
            else:
                # Convert nested dicts to Config objects
                setattr(self, key, Config(value) if isinstance(value, dict) else value)

    def __repr__(self):
        attrs = {k: v for k, v in self.__dict__.items() if not k.startswith('_')}
        return f"Config({attrs})"

    def to_dict(self) -> Dict[str, Any]:
        """Convert Config back to plain dict (recursive)"""
        result = {}
        for key, value in self.__dict__.items():
            if isinstance(value, Config):
                result[key] = value.to_dict()
            else:
                result[key] = value
        return result


class ConfigLoader:
    """Static methods for loading YAML configurations"""

    @staticmethod
    def from_yaml_dir(config_dir: str, filenames: Optional[list] = None) -> Config:
        """
        Load and merge multiple YAML config files from a directory

        Args:
            config_dir: Path to directory containing config files
            filenames: List of files to load. Defaults to:
                       ['user_config.yaml', 'expert_config.yaml', 'display_config.yaml']

        Returns:
            Config object with merged configuration

        Example:
            config = ConfigLoader.from_yaml_dir('mbes/config')
            print(config.experiment.name)
        """
        if filenames is None:
            filenames = ['user_config.yaml', 'expert_config.yaml', 'display_config.yaml']

        config_dir = Path(config_dir)
        merged = {}

        for filename in filenames:
            filepath = config_dir / filename
            if filepath.exists():
                with open(filepath) as f:
                    data = yaml.safe_load(f)
                    if data:
                        ConfigLoader._merge(merged, data)

        # Build ATMcnfg dict if atm config exists (for tmo_utils compatibility)
        if 'atm' in merged:
            merged['ATMcnfg'] = ConfigLoader._build_atm_config(merged)

        # Build ds_kwarts for psana if experiment config exists
        if 'experiment' in merged:
            merged['ds_kwarts'] = {
                'max_events': merged['experiment'].get('max_events', 500000)
            }

        return Config(merged)

    @staticmethod
    def from_yaml(filepath: str) -> Config:
        """
        Load single YAML config file

        Args:
            filepath: Path to YAML file

        Returns:
            Config object

        Example:
            config = ConfigLoader.from_yaml('configs/general_config.yaml')
        """
        with open(filepath) as f:
            data = yaml.safe_load(f)

        if not data:
            raise ValueError(f"Empty or invalid YAML file: {filepath}")

        return Config(data)

    @staticmethod
    def _merge(base: Dict, update: Dict) -> None:
        """Recursively merge update dict into base dict (in-place)"""
        for key, value in update.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                ConfigLoader._merge(base[key], value)
            else:
                base[key] = value

    @staticmethod
    def _build_atm_config(merged: Dict) -> Dict:
        """Build ATMcnfg dict for tmo_utils.ATMAnalyzer compatibility"""
        atm = merged['atm']
        return {
            'gauss_sgm': atm.get('gauss_sigma', 25),
            'dark_baseline': atm.get('dark_baseline', 10),
            'roll_rate': atm.get('roll_rate', 0.1),
            'min_xgmd': merged.get('thresholds', {}).get('atm_min_xgmd', 0.0),
            'evt_mistime': atm.get('evt_mistime', 281),
            'evt_IRon': atm.get('evt_ir_on', 282),
            'ROI_IRcutoff': atm.get('roi_ir_cutoff', 0.05)
        }


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1:
        config = ConfigLoader.from_yaml_dir(sys.argv[1])
    else:
        # Try loading mbes config as example
        config = ConfigLoader.from_yaml_dir('mbes/config')

    print(f"Experiment: {config.experiment.name}, Run: {config.experiment.run_number}")
    if hasattr(config, 'hsd'):
        print(f"HSD channels: {config.hsd.channels}")
