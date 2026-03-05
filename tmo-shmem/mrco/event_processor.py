"""
MRCO Event Processor

Thin wrapper around common.event_processors.AdaptiveEventProcessor.
MRCO uses flip_polarity=False for HSD processing (positive polarity, opposite of MBES).
"""

import sys
from pathlib import Path

# Add parent directory to path for common imports
SCRIPT_DIR = Path(__file__).parent.absolute()
REPO_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(REPO_ROOT))

from mrco.locate_path import locate_import_path
from common.event_processors import AdaptiveEventProcessor

# Add tmo_utils to path
utils_path = locate_import_path()
sys.path.append(utils_path)


def create_adaptive_processor(detector_manager, atm_analyzer=None, hsd_analyzer=None,
                              hsd_channels=None, hsd_baseline=2048.0, hsd_fex_scale=16,
                              duck_seq=None, goose_seq=None):
    """Factory function to create an AdaptiveEventProcessor for MRCO.

    Args:
        detector_manager: DetectorManager instance containing available detector information
        atm_analyzer: ATMAnalyzer instance for ATM processing
        hsd_analyzer: HSD analyzer function for waveform hit-finding
        hsd_channels: List of MRCO HSD channels to process (default: all 16)
        hsd_baseline: Baseline value for HSD FEX processing (default: 2048.0 for MRCO)
        hsd_fex_scale: Scaling factor for HSD FEX processing (default: 16)
        duck_seq: Sequence of event codes defining 'duck' events
        goose_seq: Sequence of event codes defining 'goose' events

    Returns:
        AdaptiveEventProcessor configured for MRCO (flip_polarity=False, 16 channels)
    """
    available_detectors = detector_manager.available_detectors
    adaptive_config = detector_manager.get_adaptive_config()

    return AdaptiveEventProcessor(
        available_detectors=available_detectors,
        adaptive_config=adaptive_config,
        atm_analyzer=atm_analyzer,
        hsd_analyzer=hsd_analyzer,
        hsd_channels=hsd_channels,
        hsd_baseline=hsd_baseline,
        hsd_fex_scale=hsd_fex_scale,
        flip_polarity=False,  # MRCO: positive polarity (opposite of MBES)
        duck_seq=duck_seq,
        goose_seq=goose_seq
    )
