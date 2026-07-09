import os
import sys
from collections import OrderedDict

sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
          "..")
          )

from tmo_preproc.configs.general_config import *

dets = OrderedDict({
    
    'gmd': {
        **gmd_cnfg
    },
    
    'xgmd': {
        **xgmd_cnfg
    },

    'eventcodes': {
        'evrs':[136],
        **eventcodes_cnfg
    },
     'wav8_ip1': {
         'return_waveform': True,
         'channels': [0,2],
         **wav8_ip1_cnfg
     },
    
    'atm_ip1' : {
        'tmo_dest' : [('evr',136)],
        'return_ATM_rc' : True,
        'return_all_data' : False,
        **atm_ip1_cnfg
    },
    
    'scan_var' : {**scan_cnfg}
        

        })



ds_args = {'max_events':100}

PS_SRV_NODES = 3
PS_EB_NODES = 3

