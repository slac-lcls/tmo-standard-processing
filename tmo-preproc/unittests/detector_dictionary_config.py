import sys
import os
import importlib
import numpy as np
from collections import OrderedDict




sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
        "..")
)

sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
        "../..")
)
from configs.config_utils import gen_cnfg_name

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

if gen_cnfg.endstation == "dream":
    ip = "ip2"
else:
    ip = "ip1"

det_method_map = {
        "hsd_padded": {
            "name": (gen_cnfg.endstation + "_hsd", "raw", "padded"),
            "preal": hsd_preal_dict,
        },
        "evr" : {
            "name": ("timing", "raw", "eventcodes"),
            "preal": [-1] * 288,
        },
        "xgmd_energy": {
            "name":  ("xgmd", "raw", gmd_readout),
            "preal": -1,
        },
        "xgmd_e1" : {
            "name": ("xgmd", "raw", "RMS_E1"),
            "preal": -1,
        },
        "xgmd_e2" : {
            "name": ("xgmd", "raw", "RMS_E2"),
            "preal": -1,
        },
        "gmd_energy" : {
            "name": ("gmd", "raw", gmd_readout),
            "preal": -1,
        },
        "gmd_e" : {
            "name": ("gmd", "raw", "RMS_E1"),
            "preal": -1,
        },
        "dest": 
            {"name": ("timing", "raw", "destination") , "break": True, "preal": -1},
        "imtt": {
            "name": (atm_piranha_name, "raw", "raw"),
            "preal": np.zeros((2048)),
        },
        "fzp" : {
            "name": (fzp_name, "raw", "raw"),
            "preal": np.zeros((2048)),
        },
        "wav8": {
            "name": (f"laser_wav8_{ip}", "raw", "raw_all"),
            "preal": wav8_preal_dict,
        }
    }


# detector_selection = [('fzp',True),('gmd_energy',True),('xgmd_energy',True)]

detector_selection = ['fzp','gmd_energy','xgmd_energy']

det_rollcall = {}

for det_ in detector_selection:

    if type(det_) is tuple:

        det_key = det_[0]
        break_q = det_[1]

    else:

        det_key = det_
        break_q = True

    det_rollcall[det_key] = det_method_map[det_key]

    det_rollcall[det_key].update({'break' : break_q, 'name' : det_key})


for det_method,method_configs in det_rollcall.items():
    
    print(det_method)
    
    for key,val in method_configs.items():

        print(f"\t {key} : {val}")