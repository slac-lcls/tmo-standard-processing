from itertools import combinations_with_replacement
import importlib
import importlib.util
import os
import numpy as np

def gen_cnfg_name(processing_method,endstation,configuration_name):
    "need to have this function to handle the '_' when using non-default op-configuration file."

    out = f'tmo_preproc.configs.{processing_method}_{endstation}_config'
    if len(configuration_name) > 0:
        out = out + f'_{configuration_name}'
    return out

def prepare_op_config(detector_slct, hsd_slct, reg_selection, chunk_size=100):
    """
    Prepare operation configuration with keymap and register names.
    
    Args:
        detector_slct: List of detector names
        hsd_slct: List of HSD indices
        reg_selection: List of register specification
        chunk_size: Chunk size for processing
    
    Returns:
        Dict with keymap, regnames (unique), and chunk_size for accumulator
    """
    hsd_keymap = {
        0:'K', 22:'L', 45:'M', 67:'N', 90:'O', 112:'P', 135:'Q', 157:'R',
        180:'S', 202:'T', 225:'U', 247:'V', 270:'W', 292:'X', 315:'Y', 337:'Z'
    }
    
    detector_keymap = {'fzp':'A', 'wav8_2':'H', 'gmd':'I', 'xgmd':'J'}
    
    keymap = {val: key for key, val in detector_keymap.items() if key in detector_slct}
    keymap.update({val: f'hsd_{key}' for key, val in hsd_keymap.items() if key in hsd_slct})
    
    hsd_keymap_flat = [val for key, val in hsd_keymap.items() if key in hsd_slct]
    
    regnames = []
    
    if 'all_detectors' in reg_selection:
        regnames.extend(val for key, val in detector_keymap.items() if key in detector_slct)
        regnames.extend(hsd_keymap_flat)
    
    if 'AtX_all_HSD' in reg_selection:
        for key, val in hsd_keymap.items():
            if key in hsd_slct:
                regnames.append(f'At{val}')
    
    if 'XtY_all_HSD' in reg_selection:
        for combo in combinations_with_replacement(hsd_keymap_flat, 2):
            regnames.append(f'{combo[0]}t{combo[1]}')
    
    # Add tuple items from reg_selection
    for reg in reg_selection:
        if isinstance(reg, tuple):
            regnames.append(f'{reg[0]}t{reg[1]}')
    
    # Remove duplicates while preserving order
    regnames_unique = list(dict.fromkeys(regnames))
    
    return {"keymap": keymap, "regnames": regnames_unique, "chunk_size": chunk_size}

def common_config_arguments(parser):
    """Add common arguments to an ArgumentParser instance."""
    parser.add_argument(
        "-r",
        "--RUN_NUM",
        nargs='+',
        action='extend',
        type=int,
        required=False,
        help="Run number (automatic with the ARP)"
    )
    
    parser.add_argument(
        "-c",
        "--config",
        type=str,
        help="Suffix for the config file to be read e.g., preproc_tab_config_suffix.py",
        default="",
    )

    parser.add_argument(
        "-e",
        "--EXPERIMENT",
        type=str,
        help="Experiment for local variables (automatic with the ARP)",
        default="",
    )

    # Truthy spellings must stay in sync with the LIVE_MODE normalization in
    # launchers/submit.sh.
    # type=bool would be a trap here: argparse calls the converter on the raw
    # string and bool("False") is True (non-empty string). The lambda parses
    # the text, so -l True / -l False / -l "" / bare -l all mean what they say.
    parser.add_argument(
        "-l",
        "--live_mode",
        type=lambda s: s.strip().lower() in ("true", "1", "yes"),
        nargs="?",
        const=True,
        default=False,
        help="Run in live mode reading from the ffb servers",
    )

    return parser

def find_job_config_location(job_type,job_config_name):
    job_config_location = "tmo_preproc.configs."

    if job_config_name:
        if job_config_name[:3] == 'arp':
            job_config_location += "arp_configs." + job_type + '_' + job_config_name[4:]
        else:
            job_config_location += job_type + '_' +job_config_name
    else:
        job_config_location += job_type + "_general"

    return job_config_location

def load_job_config(job_type, job_config_name):
    """Resolve the -c argument to a config module.

    Two forms, decided purely by the shape of `job_config_name`:
      - path form: a filesystem path to a .py file (ends in '.py' or contains a
        path separator) is loaded from anywhere on disk via spec_from_file_location.
        This decouples config *location* from the installed code location -- run the
        shared code against a config living in scratch, a data dir, or your home.
      - name form (default / backward compatible): a bare suffix like 'mrco' or
        'arp foo' is mapped to an in-package module via find_job_config_location().

    A path-loaded config can still import the in-package helpers
    (tmo_preproc.configs.config_utils / general_config), since those resolve via
    PYTHONPATH; only the leaf config needs to live outside the package.
    """
    if job_config_name.endswith(".py") or os.sep in job_config_name:
        path = os.path.abspath(os.path.expanduser(job_config_name))
        spec = importlib.util.spec_from_file_location("tmo_preproc_runtime_config", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    return importlib.import_module(find_job_config_location(job_type, job_config_name))

def code_version():
    """Name the exact code state this job ran (tag, or tag-N-ghash, plus
    -dirty when the checkout has local edits). For provenance in logs and
    h5 attributes; returns 'unknown' outside a git checkout."""
    import subprocess
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    try:
        out = subprocess.run(
            ['git', 'describe', '--tags', '--always', '--dirty'],
            cwd=repo_root, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            universal_newlines=True, timeout=10)
        ver = out.stdout.strip()
        return ver if out.returncode == 0 and ver else 'unknown'
    except Exception:
        return 'unknown'


def gen_fname(RUN_NUM, suffix):
    file_name = f"run{RUN_NUM[0 if len(RUN_NUM) == 1 else slice(None)]}"
    if suffix.endswith(".py") or os.sep in suffix:
        # path-form -c: use the config's stem, not the path (slashes would
        # produce an unopenable h5 filename)
        suffix = os.path.splitext(os.path.basename(suffix))[0]
        suffix = '_'.join(suffix.split('_')[1:])
    if len(suffix) > 0:
        file_name += f"_{suffix}"
    return file_name

def gen_hsd_padding(channels, len):
    return {key: {0: np.ones(len)*-1, 'times': np.ones(len)*-1} for key in channels}

def check_shmem_hsd_roi(dets):
    """Refuse a shmem job whose HSD entries have no roi.

    Offline, an omitted or None roi means the full digitizer gate, which is a
    valid choice. In shmem the server rank has to accumulate and plot every
    callback at the DAQ rate, and the full gate (29,680 samples per channel on
    MRCO) cannot keep up, so a missing roi there is a config mistake rather than
    a default. Raise before any rank touches psana so the error is the first
    line of the log.
    """
    missing = [key for key, val in dets.items()
               if str(val.get('analyzer', '')).startswith('HSD') and val.get('roi') is None]
    if missing:
        raise ValueError(
            "shmem mode requires an explicit 'roi' on every HSD detector entry "
            f"(missing or None on: {', '.join(missing)}). Set 'roi': (start, stop) "
            "in HSD samples, seconds or microseconds on each of these entries."
        )

def fzp_reject_roi(roi, threshold=0.4):
    return {'key': 'fzp', 'method': 'fzp_reject_roi', 'method_args': roi, 'comp': 'fzp_reject', 'comp_to': threshold}

def scantab_path_generator(exp, run):
    '''
    Search for a scantab first in the results otherwise in the tmoopr directory

    Inputs
        exp (str): experiment number
        run (int): run number
    Returns
        str: scantab path as a string
    Raises
        FileNotFoundError : if no scantab h5 file exists in either place
    '''
    results = f'/sdf/data/lcls/ds/tmo/{exp}/results/scantab/run{run}_scantab.h5'
    tmoopr = f'/sdf/home/t/tmoopr/daq_scan_preproc/{exp}/run{run}_scantab.h5'

    if os.path.exists(results):
        return results
    elif os.path.exists(tmoopr):
        return tmoopr
    else:
        raise FileNotFoundError(f'scantab not found at {results} or {tmoopr}')