from collections import OrderedDict
import importlib
import sys
import os

sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
          "..")
          )

gen_cnfg = importlib.import_module('configs.general_config')

batch_size = 100
write_csv = False

verbose = False

dets = OrderedDict({

    'itof_raw': {
        **gen_cnfg.itof_raw_cnfg,
        'channels': [0],
        'return_waveform': True,
        # 'roi': (0, np.inf),
        'integrate': None,
        'analyzer': 'HSD_Analyzer',
   },

})

