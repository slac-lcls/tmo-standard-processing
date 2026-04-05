import sys
import os
import importlib
import numpy as np
from collections import OrderedDict


from configs.config_utils import gen_cnfg_name


sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
        "../..")
)

# give a list of detectors, map to the psana detector methods and build an ordered dictionary from them... 

from tmo_utils.utils import DAQ_detector_checking, get_run_detector_name_config


cnfg_path = gen_cnfg_name("preproc_tab", "mrco", "")


gen_cnfg = importlib.import_module("configs.general_config")

cnfg = importlib.import_module(cnfg_path)


config = get_run_detector_name_config('tmo101628526')

fzp_name = config.fzp_det_name
atm_piranha_name = config.atm_piranha_name
atm_opal_name = config.atm_opal_name
gmd_readout = config.gmd_readout
tmo_dest = config.tmo_dest
tmo_dest_init_bkg = config.tmo_dest_init_bkg


HSD_BIN = 10**-6 / 59_400
hsd_preal_dict = {
    key: {"times": np.arange(0, 59_400) * HSD_BIN, 0: np.zeros(59_400)}
    for key in cnfg.hsd_slct
}

wav8_preal_dict = {key: np.arange((256)) for key in cnfg.wav8_hsd_slct}


det_rollcall = OrderedDict(
    {
        (gen_cnfg.endstation + "_hsd", "raw", "padded"): {
            "name": "hsd_padded",
            "break": True,
            "preal": hsd_preal_dict,
        },
        ("timing", "raw", "eventcodes"): {
            "name": "evr",
            "break": False,
            "preal": [1] * 288,
        },
        ("xgmd", "raw", gmd_readout): {
            "name": "xgmd_energy",
            "break": False,
            "preal": 10**-6,
        },
        ("xgmd", "raw", "RMS_E1"): {
            "name": "xgmd_e1",
            "break": False,
            "preal": 10**-6,
        },
        ("xgmd", "raw", "RMS_E2"): {
            "name": "xgmd_e2",
            "break": False,
            "preal": 10**-6,
        },
        ("gmd", "raw", gmd_readout): {
            "name": "gmd_energy",
            "break": False,
            "preal": 10**-6,
        },
        ("gmd", "raw", "RMS_E1"): {
            "name": "gmd_e",
            "break": False,
            "preal": 10**-6,
        },
        ("timing", "raw", "destination"): {"name": "dest", "break": True, "preal": -1},
        (atm_piranha_name, "raw", "raw"): {
            "name": "imtt",
            "break": False,
            "preal": np.zeros((2048)),
        },
        (fzp_name, "raw", "raw"): {
            "name": "fzp",
            "break": False,
            "preal": np.zeros((2048)),
        },
        (f"laser_wav8_{ip}", "raw", "raw_all"): {
            "name": "wav8",
            "break": False,
            "preal": wav8_preal_dict,
        },
    }
)