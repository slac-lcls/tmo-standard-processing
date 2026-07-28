# develop a keymap : give a list of hsd channels, what you want the op of, return the keymap dictionary in the way we're used to ...

import sys
import os

sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
        "..")
)

from configs.config_utils import prepare_op_config


detector_selection = ['fzp','wav8_2','gmd','xgmd']
hsd_slct = [0,22,45,67,90,112,135,157,180,202,225,247,270,292,315,337]

reg_selection = ['XtY_all_HSD','all_detectors']
op_config_ = prepare_op_config(detector_selection,hsd_slct,reg_selection)



print(op_config_['regnames'])