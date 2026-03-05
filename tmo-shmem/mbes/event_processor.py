"""
MBES Event Processor

Thin wrapper around common.event_processors.AdaptiveEventProcessor.
MBES uses flip_polarity=True for HSD processing.
"""

import sys
from pathlib import Path

# Add parent directory to path for common imports
SCRIPT_DIR = Path(__file__).parent.absolute()
REPO_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(REPO_ROOT))

from mbes.locate_path import locate_import_path
from common.event_processors import AdaptiveEventProcessor

# Add tmo_utils to path
utils_path = locate_import_path()
sys.path.append(utils_path)


def create_adaptive_processor(detector_manager, atm_analyzer=None, hsd_analyzer=None,
                              hsd_baseline=4096.0, hsd_fex_scale=16,
                              duck_seq=None, goose_seq=None):
    """Factory function to create an AdaptiveEventProcessor for MBES.

    Args:
        detector_manager: DetectorManager instance containing available detector information
        atm_analyzer: ATMAnalyzer instance for ATM processing
        hsd_analyzer: HSD analyzer function for waveform hit-finding
        hsd_baseline: Baseline value for HSD FEX processing (default: 4096.0 for MBES)
        hsd_fex_scale: Scaling factor for HSD FEX processing (default: 16)
        duck_seq: Sequence of event codes defining 'duck' events
        goose_seq: Sequence of event codes defining 'goose' events

    Returns:
        AdaptiveEventProcessor configured for MBES (flip_polarity=True)
    """
    available_detectors = detector_manager.available_detectors
    adaptive_config = detector_manager.get_adaptive_config()

    return AdaptiveEventProcessor(
        available_detectors=available_detectors,
        adaptive_config=adaptive_config,
        atm_analyzer=atm_analyzer,
        hsd_analyzer=hsd_analyzer,
        hsd_baseline=hsd_baseline,
        hsd_fex_scale=hsd_fex_scale,
        flip_polarity=True,  # MBES: negative polarity
        duck_seq=duck_seq,
        goose_seq=goose_seq
    )
