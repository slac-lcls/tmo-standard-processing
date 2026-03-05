"""
Unit tests for config_loader module
"""

import pytest
import tempfile
import yaml
from pathlib import Path
import sys

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from common.config_loader import Config, ConfigLoader


def test_config_nested_access():
    """Test nested attribute access"""
    data = {
        'experiment': {
            'name': 'tmolw6523',
            'run_number': 123
        },
        'detectors': {
            'atm': {
                'roi': [500, 1500]
            }
        }
    }

    config = Config(data)

    assert config.experiment.name == 'tmolw6523'
    assert config.experiment.run_number == 123
    assert config.detectors.atm.roi == [500, 1500]


def test_config_dict_keys_preserved():
    """Test that certain keys remain as plain dicts"""
    data = {
        'correlations': {
            'atm_eheight': ['xgmd_energy', 'gmd_energy']
        },
        'regular_nested': {
            'value': 42
        }
    }

    config = Config(data)

    # correlations should be plain dict
    assert isinstance(config.correlations, dict)
    assert config.correlations['atm_eheight'] == ['xgmd_energy', 'gmd_energy']

    # regular_nested should be Config object
    assert isinstance(config.regular_nested, Config)
    assert config.regular_nested.value == 42


def test_config_to_dict():
    """Test conversion back to dict"""
    data = {
        'experiment': {
            'name': 'test'
        },
        'value': 42
    }

    config = Config(data)
    result = config.to_dict()

    assert result == data


def test_config_loader_from_yaml(tmp_path):
    """Test loading single YAML file"""
    # Create temporary YAML file
    config_file = tmp_path / "test_config.yaml"
    data = {
        'experiment': {
            'name': 'test_exp',
            'run_number': 456
        }
    }

    with open(config_file, 'w') as f:
        yaml.dump(data, f)

    # Load config
    config = ConfigLoader.from_yaml(str(config_file))

    assert config.experiment.name == 'test_exp'
    assert config.experiment.run_number == 456


def test_config_loader_from_yaml_dir_merging(tmp_path):
    """Test loading and merging multiple YAML files"""
    # Create user_config.yaml
    user_config = tmp_path / "user_config.yaml"
    with open(user_config, 'w') as f:
        yaml.dump({
            'experiment': {'name': 'test'},
            'detectors': {'atm': {'enabled': True}}
        }, f)

    # Create expert_config.yaml
    expert_config = tmp_path / "expert_config.yaml"
    with open(expert_config, 'w') as f:
        yaml.dump({
            'detectors': {'atm': {'roi': [500, 1500]}},
            'advanced': {'setting': 42}
        }, f)

    # Load merged config
    config = ConfigLoader.from_yaml_dir(str(tmp_path))

    # Check merging worked
    assert config.experiment.name == 'test'
    assert config.detectors.atm.enabled == True
    assert config.detectors.atm.roi == [500, 1500]
    assert config.advanced.setting == 42


def test_config_loader_atm_config_generation(tmp_path):
    """Test ATMcnfg dictionary generation for tmo_utils compatibility"""
    # Create config with atm section
    config_file = tmp_path / "user_config.yaml"
    with open(config_file, 'w') as f:
        yaml.dump({
            'atm': {
                'gauss_sigma': 30,
                'dark_baseline': 15,
                'roll_rate': 0.2
            },
            'thresholds': {
                'atm_min_xgmd': 0.5
            }
        }, f)

    config = ConfigLoader.from_yaml_dir(str(tmp_path))

    # Check ATMcnfg was generated
    assert hasattr(config, 'ATMcnfg')
    assert isinstance(config.ATMcnfg, dict)
    assert config.ATMcnfg['gauss_sgm'] == 30
    assert config.ATMcnfg['dark_baseline'] == 15
    assert config.ATMcnfg['roll_rate'] == 0.2
    assert config.ATMcnfg['min_xgmd'] == 0.5


def test_config_loader_missing_file():
    """Test handling of missing config file"""
    with pytest.raises(FileNotFoundError):
        ConfigLoader.from_yaml('/nonexistent/path/config.yaml')


def test_config_loader_empty_yaml(tmp_path):
    """Test handling of empty YAML file"""
    config_file = tmp_path / "empty.yaml"
    config_file.write_text("")

    with pytest.raises(ValueError, match="Empty or invalid YAML"):
        ConfigLoader.from_yaml(str(config_file))


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
