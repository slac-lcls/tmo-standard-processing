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

from tmo_utils.utils import get_run_detector_name_config, build_det_rollcall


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


# detector_selection = [('fzp',True),('gmd_energy',True),('xgmd_energy',True)]

detector_selection = ['fzp','gmd_energy','xgmd_energy']

det_rollcall = build_det_rollcall(detector_selection,
                                  gen_cnfg.endstation,
                                  gmd_readout,
                                  atm_piranha_name,
                                  fzp_name,
                                  cnfg.hsd_slct,
                                  cnfg.wav8_hsd_slct)

for det_method,method_configs in det_rollcall.items():
    
    print(det_method)
    
    for key,val in method_configs.items():

        print(f"\t {key} : {val}")