"""
Unit tests for analysis_helpers module
"""

import pytest
import numpy as np
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from common.analysis_helpers import BinHelpers, ConfigHelpers, EventCodeHelpers


class TestBinHelpers:
    """Tests for BinHelpers class"""

    def test_create_bins(self):
        """Test bin edge creation"""
        edges = np.array([0, 1, 2, 3, 4])
        result = BinHelpers.create_bins(edges)

        assert len(result) == 5
        assert result[0] == 0
        assert result[-1] == 4
        np.testing.assert_array_equal(result, edges)

    def test_find_bin_index(self):
        """Test finding bin index for values"""
        edges = np.array([0, 1, 2, 3, 4])

        # Values within bins
        assert BinHelpers.find_bin_index(0.5, edges) == 0
        assert BinHelpers.find_bin_index(1.5, edges) == 1
        assert BinHelpers.find_bin_index(2.5, edges) == 2
        assert BinHelpers.find_bin_index(3.5, edges) == 3

        # Edge cases
        assert BinHelpers.find_bin_index(0.0, edges) == 0  # Left edge
        assert BinHelpers.find_bin_index(4.0, edges) == 3  # Right edge

        # Out of range
        assert BinHelpers.find_bin_index(-1, edges) == -1
        assert BinHelpers.find_bin_index(5, edges) == -1

    def test_find_bin_index_array(self):
        """Test finding bin indices for array of values"""
        edges = np.array([0, 1, 2, 3])
        values = np.array([0.5, 1.5, 2.5, -1, 5])

        indices = [BinHelpers.find_bin_index(v, edges) for v in values]

        assert indices == [0, 1, 2, -1, -1]


class TestConfigHelpers:
    """Tests for ConfigHelpers class"""

    def test_get_nested_existing(self):
        """Test getting nested config value that exists"""
        from common.config_loader import Config

        config = Config({
            'detectors': {
                'atm': {
                    'roi': [500, 1500]
                }
            }
        })

        # Access existing nested value
        result = ConfigHelpers.get_nested(config, 'detectors.atm.roi')
        assert result == [500, 1500]

    def test_get_nested_missing_with_default(self):
        """Test getting nested config value that doesn't exist with default"""
        from common.config_loader import Config

        config = Config({
            'detectors': {
                'atm': {}
            }
        })

        # Access missing value with default
        result = ConfigHelpers.get_nested(config, 'detectors.atm.roi', default=[0, 2048])
        assert result == [0, 2048]

    def test_get_nested_missing_no_default(self):
        """Test getting nested config value that doesn't exist without default"""
        from common.config_loader import Config

        config = Config({'detectors': {}})

        # Access missing value without default returns None
        result = ConfigHelpers.get_nested(config, 'detectors.atm.roi')
        assert result is None


class TestEventCodeHelpers:
    """Tests for EventCodeHelpers class"""

    def test_check_duck_goose_duck(self):
        """Test identifying duck events"""
        evt_codes = np.array([280, 282, 4])  # Duck sequence
        duck_seq = [(280, 'evr'), (282, 'evr'), (4, 'dest')]
        goose_seq = [(281, 'evr'), (282, 'evr'), (4, 'dest')]

        # Implementation would go here - placeholder for now
        # result = EventCodeHelpers.check_duck_goose(evt_codes, duck_seq, goose_seq)
        # assert result == 'duck'

    def test_check_duck_goose_goose(self):
        """Test identifying goose events"""
        evt_codes = np.array([281, 282, 4])  # Goose sequence
        duck_seq = [(280, 'evr'), (282, 'evr'), (4, 'dest')]
        goose_seq = [(281, 'evr'), (282, 'evr'), (4, 'dest')]

        # Implementation would go here - placeholder for now
        # result = EventCodeHelpers.check_duck_goose(evt_codes, duck_seq, goose_seq)
        # assert result == 'goose'


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
