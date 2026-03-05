import argparse
import os
import importlib
import time

import psana as ps
import numpy as np

import matplotlib.pyplot as plt

from mpi4py import MPI

comm = MPI.COMM_WORLD
rank = comm.Get_rank()
size = comm.Get_size()

os.environ['PS_SRV_NODES']='1'


#####
gen_cnfg = importlib.import_module('configs.general_config')

parser = argparse.ArgumentParser(description='Preprocessing Tabulation Application')
parser.add_argument('-r', '--run', type=int, required=True, help='Run number')
parser.add_argument('-e', '--experiment', type=str, help=f'Experiment for local variables (usually with the ARP, will bypass any experiment name in the config files = {gen_cnfg.EXPNAME}', default='')
ARGS = parser.parse_args()


if len(ARGS.experiment)>0:
    EXPERIMENT = ARGS.experiment
    print(f'Getting {EXPERIMENT} from the command line argument, bypassing the config file')
else:
    EXPERIMENT = gen_cnfg.EXPNAME
    print(f'Getting {EXPERIMENT} from the command line argument, bypassing the config file')


RUN_NUM = ARGS.run

out_folder = f'/sdf/data/lcls/ds/tmo/{EXPERIMENT}/scratch/sp1k4_images/'
if os.path.isdir(out_folder):
    if rank==0:
        print('preprocessed_folder exists: ', out_folder)

else:
    if rank==0:
        print('preprocessed_folder does not exist, creating: ', out_folder)

    os.makedirs(out_folder)
filename = out_folder+f'run{RUN_NUM}.h5'

print(RUN_NUM)
ds = ps.DataSource(exp=EXPERIMENT,run=RUN_NUM)
smd = ds.smalldata(filename=filename, batch_size=1000)

for run in ds.runs():
    
    for det_name,det_methods in run.detinfo.items():
        print(det_name)
        print('\t',det_methods)
    
    sp1k4 = run.Detector('sp1k4')
    
    sp1k4_data = np.zeros((2048,2048))
    sp1k4_norm = 0
    for nevt,evt in enumerate(run.events()):
        sp1k4_image = sp1k4.raw.value(evt)
        if sp1k4_image is not None:
            print(f'rank {rank} got an image, on shot {nevt}')
    
            sp1k4_data+=sp1k4_image
            sp1k4_norm+=1
    
        else:
            continue
    
    
    if smd.summary:
        print('Creating Summary')
        summary_info = {}
        summary_info['sp1k4_data'] = smd.sum(sp1k4_data)
        summary_info['sp1k4_norm'] = smd.sum(sp1k4_norm)
        smd.save_summary(summary_info)
    
    smd.done()
    
    
    #####