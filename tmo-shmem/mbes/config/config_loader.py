"""
Ultra-simple YAML config loader - nested attribute access

Usage:
    from config.config_loader import load_config
    cnfg = load_config()

    # Access nested attributes:
    cnfg.experiment.name
    cnfg.hsd.channels
    cnfg.atm.edge_position_edges
"""

import yaml
from pathlib import Path


class Config:
    """Nested config with dot notation"""
    def __init__(self, data):
        for key, value in data.items():
            # Keep certain dicts as plain dicts (for unpacking with ** or used by external libs)
            if key in ['ds_kwarts', 'ATMcnfg', 'correlations', 'hit_finding', 'plot_formats', 'axis_labels', 'event_labels']:
                setattr(self, key, value)
            else:
                setattr(self, key, Config(value) if isinstance(value, dict) else value)


def load_config(config_dir=None):
    """Load and merge all YAML configs"""
    if config_dir is None:
        config_dir = Path(__file__).parent

    merged = {}
    for filename in ['user_config.yaml', 'expert_config.yaml', 'display_config.yaml']:
        filepath = Path(config_dir) / filename
        if filepath.exists():
            with open(filepath) as f:
                data = yaml.safe_load(f)
                if data:
                    _merge(merged, data)

    # Build ATMcnfg dict (external library expects this format)
    if 'atm' in merged:
        atm = merged['atm']
        merged['ATMcnfg'] = {
            'gauss_sgm': atm.get('gauss_sigma', 25),
            'dark_baseline': atm.get('dark_baseline', 10),
            'roll_rate': atm.get('roll_rate', 0.1),
            'min_xgmd': merged.get('thresholds', {}).get('atm_min_xgmd', 0.0),
            'evt_mistime': atm.get('evt_mistime', 281),
            'evt_IRon': atm.get('evt_ir_on', 282),
            'ROI_IRcutoff': atm.get('roi_ir_cutoff', 0.05)
        }

    # ds_kwarts for psana
    if 'experiment' in merged:
        merged['ds_kwarts'] = {'max_events': merged['experiment'].get('max_events', 500000)}

    return Config(merged)


def _merge(base, update):
    """Recursively merge dicts"""
    for key, value in update.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _merge(base[key], value)
        else:
            base[key] = value


if __name__ == '__main__':
    config = load_config()
    print(f"Experiment: {config.experiment.name}, Run: {config.experiment.run_number}")
    print(f"HSD channels: {config.hsd.channels}")
