"""
MBES Event Handler

Thin wrapper around common.event_handler.AdaptiveEventHandler.
MBES uses the standard adaptive architecture with no customizations.
"""

import sys
from pathlib import Path

# Add parent directory to path for common imports
SCRIPT_DIR = Path(__file__).parent.absolute()
REPO_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(REPO_ROOT))

from common.event_handler import AdaptiveEventHandler, create_adaptive_event_handler


# MBES uses the standard adaptive event handler - no customization needed
class EventHandler(AdaptiveEventHandler):
    """MBES event handler - uses standard adaptive handler"""
    pass


# Factory function for compatibility
def create_event_handler(detector_manager, config, size):
    """Create MBES event handler"""
    return EventHandler(detector_manager, config, size)
