#!/usr/bin/env python3
"""
Adaptive MRCO online analysis - mirrors MBES architecture
Only processes and plots what's actually available in the DAQ
"""

import os
import sys
import time
import numpy as np
import psana as ps
from pathlib import Path
from socket import gethostname
from functools import partial

# MPI setup
from mpi4py import MPI
comm = MPI.COMM_WORLD
rank = comm.Get_rank()
size = comm.Get_size()

# Add parent directory to path for common imports
SCRIPT_DIR = Path(__file__).parent.absolute()
REPO_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(REPO_ROOT))

# Configuration and utilities
from common.config_loader import ConfigLoader
from mrco.locate_path import locate_import_path

# Load configuration from YAML files
cnfg = ConfigLoader.from_yaml_dir(SCRIPT_DIR / 'config')

# Adaptive architecture from common library
from common.detector_manager import AdaptiveDetectorManager
from common.performance_monitor import PerformanceLogger
from common.accumulator_manager import AccumulatorManager

# External dependencies
utils_path = locate_import_path()
sys.path.append(utils_path)
from tmo_utils.tmo_analyzers import ATMAnalyzer
from tmo_utils.tmo_ana_tools import FEXpad_peaks2hits
from common.analysis_helpers import ScanHelpers

# Import local event handler and processor
from event_handler import EventHandler
from event_processor import create_adaptive_processor

# Simplified detector specification - what we want and what's critical
# Format: (detector_name, data_format, attribute, critical, friendly_name)
DETECTOR_SPECS = [
    ("mrco_hsd", "raw", "padded", True, "hsd"),  # Use 'hsd' as friendly name (same as MBES)
    ("timing", "raw", "eventcodes", True, "evr"),
    ("xgmd", "raw", "milliJoulesPerPulse", True, "xgmd_energy"),
    ("gmd", "raw", "milliJoulesPerPulse", True, "gmd_energy"),
    ("timing", "raw", "destination", True, "dest"),
    ("tmo_atmpiranha", "raw", "raw", False, "imtt"),
    ("tmo_fzppiranha", "raw", "raw", False, "fzp"),
]

def callback_wrapper(data_dict):
    """Adaptive callback wrapper - only called if handler exists"""
    try:
        adaptive_event_handler.callback_smd(data_dict)
    except NameError:
        print(f"ℹ️ Rank {rank}: Handler doesn't exist on this rank - this is normal for non-callback ranks")
        pass

def main():
    """Main adaptive analysis - discovers detectors first, then adapts everything else"""

    # Initialize performance monitoring
    perf_logger = PerformanceLogger(
        rank=rank,
        size=size,
        experiment_name=getattr(cnfg.experiment, 'name', 'tmo'),
        run_number=getattr(cnfg.experiment, 'run_number', 0)
    )

    if rank == 0:
        print(f"🚀 Starting ADAPTIVE MRCO Analysis")
        print(f"   Host: {gethostname()}")
        print(f"   Rank: {rank}/{size}")
        print(f"   Mode: Detector-discovery first, then adaptive configuration\n")

    # Setup data source
    callback_rank = size - 1 if gethostname()[:3] == "sdf" else 0
    os.environ["PS_SRV_NODES"] = "1"

    ds = ps.DataSource(
        exp=cnfg.experiment.name,
        run=[cnfg.experiment.run_number],
        **cnfg.ds_kwarts
    )

    # Initialize ATM analyzer (lightweight, no detector dependency)
    atm_analyzer = None
    if hasattr(cnfg, 'analysis_flags') and getattr(cnfg.analysis_flags, 'perform_atm', False):
        atm_analyzer = ATMAnalyzer(**cnfg.ATMcnfg)

    # MAIN ADAPTIVE LOOP - DISCOVERY FIRST!
    for exp_run in ds.runs():

        print(f"\n🔍 DISCOVERY PHASE - Rank {rank}")

        with perf_logger.time_context("detector_discovery"):
            # Step 1: Discover what detectors are actually available
            detector_manager = AdaptiveDetectorManager(DETECTOR_SPECS, cnfg, rank)
            if not detector_manager:
                print("break in the detector discovery")
                break

            # This does the discovery and fails fast if critical detectors missing
            available_detectors, detector_types = detector_manager.discover_available_detectors(exp_run)

            # Print summary of what was found
            detector_manager.print_discovery_summary(rank)

            # MPI coordination: gather only serializable detector info from all ranks
            # Extract just the detector names and types (no detector objects)
            serializable_detectors = {name: {'type': info['type'], 'critical': info['critical']}
                                    for name, info in available_detectors.items()}

            all_serializable_detectors = comm.allgather(serializable_detectors)
            all_detector_types = comm.allgather(detector_types)

            # Merge results from all ranks to get the union of available detectors
            merged_detector_info = {}
            merged_types = {}
            for rank_detectors, rank_types in zip(all_serializable_detectors, all_detector_types):
                if rank_detectors:  # Skip empty results from NullRun ranks
                    merged_detector_info.update(rank_detectors)
                    for det_type, det_list in rank_types.items():
                        if det_type not in merged_types:
                            merged_types[det_type] = []
                        merged_types[det_type].extend(det_list)

            # Remove duplicates and update detector manager with merged results
            for det_type in merged_types:
                merged_types[det_type] = list(set(merged_types[det_type]))

            # Update detector_types with merged results
            detector_types = merged_types
            detector_manager.detector_types = merged_types

            # For callback rank that may have NullRun, populate available_detectors with merged info
            if not available_detectors and merged_detector_info:
                # Create minimal detector entries for callback rank
                available_detectors = {name: {'type': info['type'], 'critical': info['critical'], 'detector': None}
                                     for name, info in merged_detector_info.items()}
                detector_manager.available_detectors = available_detectors

            if rank == 0:
                print(f"🔄 MPI coordination complete - merged detectors across {size} ranks:")
                for det_type, det_list in merged_types.items():
                    print(f"   {det_type.upper()}: {det_list}")

        # Step 2: Create adaptive processors based on discoveries
        with perf_logger.time_context("adaptive_setup"):

            # Setup motor scan detector if available
            try:
                motor = list(exp_run.scaninfo.items())[2][0][0]
                scan_det = exp_run.Detector(motor)
                # Normalize to always return scalar (handles both array and scalar returns)
                scan_val = ScanHelpers.normalize_scan_value(scan_det)
                if rank == 0:
                    print(f"🔬 Motor scan detected: {motor}")
            except Exception as e:
                # No scan motor - create simple function that returns constant value
                scan_val = lambda evt: 0.0
                if rank == 0:
                    print("ℹ️ No scan motor detected")

            # Setup HSD analyzer if HSD available (MRCO specific)
            hsd_analyzer = None
            hsd_baseline = 2048.0
            hsd_fex_scale = 16
            if 'hsd' in detector_types:
                # Configure HSD analyzer for MRCO (psana detector name is still 'mrco_hsd')
                try:
                    hsd_detector = exp_run.Detector('mrco_hsd')  # PSANA name
                    hsd_baseline = float(hsd_detector.raw._seg_configs()[0].config.user.fex.corr.baseline)
                    hsd_fex_scale = 16
                    hsd_analyzer = partial(
                        FEXpad_peaks2hits,
                        find_peaks_kwargs=cnfg.hsd.hit_finding if hasattr(cnfg, 'hsd') else {},
                        baseline=hsd_baseline,
                        flip_polarity=False,  # MRCO polarity (different from MBES)
                        fex_scale=hsd_fex_scale,
                        return_ToF=False
                    )
                    print(f"✅ HSD analyzer configured for MRCO (baseline={hsd_baseline}, fex_scale={hsd_fex_scale})")
                except Exception as e:
                    print(f"⚠️ HSD analyzer setup failed: {e}")

            # Create adaptive event processor - ONLY processes available detectors
            adaptive_processor = create_adaptive_processor(
                detector_manager=detector_manager,
                atm_analyzer=atm_analyzer,
                hsd_analyzer=hsd_analyzer,
                hsd_channels=cnfg.hsd.channels if hasattr(cnfg, 'hsd') else list(range(16)),
                hsd_baseline=hsd_baseline,
                hsd_fex_scale=hsd_fex_scale,
                duck_seq=getattr(cnfg.event_classification, 'duck_sequence', None) if hasattr(cnfg, 'event_classification') else None,
                goose_seq=getattr(cnfg.event_classification, 'goose_sequence', None) if hasattr(cnfg, 'event_classification') else None
            )

            # Create adaptive event handler - ONLY creates plots for available detectors
            if rank == callback_rank:
                print(f"🎨 Creating adaptive plots on callback rank {callback_rank}")
                global adaptive_event_handler
                adaptive_event_handler = EventHandler(
                    detector_manager=detector_manager,
                    config=cnfg,
                    size=size
                )

        # Setup smalldata - ALL RANKS must participate in this MPI collective operation
        smd = ds.smalldata(batch_size=1, callbacks=[callback_wrapper])

        # Check if this is a helper rank AFTER smalldata creation to avoid MPI hang
        if (hasattr(ds, 'is_srv') and ds.is_srv()) or (hasattr(exp_run, '__class__') and 'NullRun' in str(exp_run.__class__)):
            print(f"ℹ️ Rank {rank}: Helper rank - skipping analysis after smalldata setup")
            break

        # Get data reader that only reads available detectors
        read_available_data = detector_manager.get_data_reader()

        print(f"🏃 EVENT PROCESSING PHASE - Rank {rank}")

        # Step 3: Process events adaptively
        nevt_accum = 0

        # Create accumulator manager - handles all accumulator lifecycle
        accumulator_manager = AccumulatorManager(detector_manager, cnfg)

        for nevt, evt in enumerate(exp_run.events()):

            with perf_logger.time_context("adaptive_event_processing"):

                # Read only available detector data (no dummy data!)
                raw_data = read_available_data(evt)
                if raw_data is None:  # Critical detector failed
                    continue

                # Convert units (e.g., mJ to µJ for energy monitors)
                raw_data = detector_manager.convert_units(raw_data)

                # Process only available data
                processed_data = adaptive_processor.process_event_data(raw_data)

                # Add metadata
                processed_data.update({
                    'nevt': nevt,
                    'nevt_accum': nevt_accum,
                    'timestamp': evt.timestamp,
                    'rank': rank,
                    'scan_val': scan_val(evt)  # Now returns scalar directly
                })

                # Accumulate all data products
                accumulator_manager.accumulate(processed_data)

                nevt_accum += 1

            # Send to callback periodically
            if nevt % cnfg.processing.callback_rate == 0:
                with perf_logger.time_context("callback_data_prep"):
                    # Prepare all spectra and correlations
                    callback_data = accumulator_manager.prepare_callback_data(processed_data)

                    # Send to smalldata - ALL RANKS must participate in this MPI collective operation
                    smd.event(evt, **callback_data)

                    # Clear all accumulators for next accumulation period
                    accumulator_manager.clear_accumulators()

            # Performance logging
            if nevt % 1000 == 0:
                perf_logger.log_performance_summary(nevt)

        print(f"✅ Completed processing {nevt_accum} events on rank {rank}")

    print(f"🎯 Adaptive MRCO analysis completed successfully!")


if __name__ == '__main__':
    main()
