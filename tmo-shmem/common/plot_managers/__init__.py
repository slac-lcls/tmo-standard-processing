"""
Plot Managers for TMO Real-Time Analysis

Provides detector-specific plot management for psmon visualization.

Usage:
    from common.plot_managers import (
        ATMPlotManager, HSDPlotManager, FZPPlotManager,
        BasicPlotManager, MRCOAngularPlotManager
    )
"""

from .base import PlotManager
from .atm import ATMPlotManager
from .hsd import HSDPlotManager
from .fzp import FZPPlotManager
from .basic import BasicPlotManager
from .mrco_angular import MRCOAngularPlotManager

__all__ = [
    'PlotManager',
    'ATMPlotManager',
    'HSDPlotManager',
    'FZPPlotManager',
    'BasicPlotManager',
    'MRCOAngularPlotManager'
]
