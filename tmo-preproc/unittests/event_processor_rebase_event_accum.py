import sys, os
import matplotlib.pyplot as plt
sys.path.insert(0, '/sdf/group/lcls/ds/ana/sw/conda2/rel/lcls2_041726/install/lib/python3.9/site-packages')
os.environ['SIT_PSDM_DATA'] = '/sdf/data/lcls/ds/'
os.environ['DIR_PSDM'] = '/sdf/group/lcls/ds/ana/'

import argparse, importlib, os, time

import psana

import numpy as np


sys.path.append('/sdf/home/k/kborne/dev/tmo-standard-processing/tmo-preproc')


from configs.config_utils import find_job_config_location


import event_processor as epd

gen_cnfg = importlib.import_module("configs.general_config")
job_config_location = find_job_config_location('preproc_tab','accum_test')
job_config = importlib.import_module(job_config_location)


ds = psana.DataSource(
    exp='tmo101628526', run=81
    )
run = next(ds.runs())

EP = epd.EventProcessor(run, job_config.dets)



evt = next(run.events())

evt_data = EP.evt_loop(evt)


evt = next(run.events())
evt_data = EP.evt_loop(evt)
print(evt_data['xgmd'])
print(evt_data['var_mrco_padded_peak_heights_0'])