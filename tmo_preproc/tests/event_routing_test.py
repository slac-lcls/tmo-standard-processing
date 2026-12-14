from psana import DataSource
import numpy as np
import os
from mpi4py import MPI

comm = MPI.COMM_WORLD
size = comm.Get_size()
rank = comm.Get_rank()


os.environ['PS_SRV_NODES'] = '1'

# Runs on the EB core. Decide which events to keep and which BD rank gets each one.
def smd_callback(run):

    
    gmd_quantile = np.array([
        0.0009765625,
        0.2265625,
        0.24169921875,
        0.25390625,
        0.263916015625,
        0.273681640625,
        0.28369140625,
        0.29443359375,
        0.307861328125,
        0.3251953125,
        0.4326171875   ])
    
    gmd_bins = [item for sublist in 
        [[-np.inf],0.5*(gmd_quantile[:-1]+gmd_quantile[1:]),[np.inf]] 
        for item in sublist] 


    gmd_det = run.Detector('gmd')


    for i_evt, evt in enumerate(run.events()):

        gmd_val =gmd_det.raw.energy(evt)


        if gmd_val is not None:

            dest = np.digitize(
                gmd_val,
                gmd_bins
                )-1-int(os.environ['PS_SRV_NODES'])

        #     print(f'rank {rank} on smd_callback : evt = {i_evt}')

        #     # ROUTE: BD ranks are numbered 1..n_bd_nodes
        # dest = np.random.randint((size-1)-int(os.environ['PS_SRV_NODES']))
            evt.set_destination(dest)
            yield evt


# Runs on the SRV core with the gathered smalldata (keeps the SRV rank in use).
def my_smalldata(data_dict):
    print(f'[SRV rank {rank}] batch: {data_dict}')


EXPERIMENT='tmo101907427'
RUN_NUM = 436
OUT_DIR    = f'/sdf/data/lcls/ds/tmo/{EXPERIMENT}/hdf5/smalldata'
outH5Fname = f'{OUT_DIR}/event_routing_test_{RUN_NUM}.h5'
ds = DataSource(exp=EXPERIMENT, run=RUN_NUM,
                max_events=5_000,
                 small_xtc   = ['gmd'],
                smd_callback=smd_callback)

smd = ds.smalldata(
    filename=outH5Fname,
    batch_size=1_000,
)

for run in ds.runs():

    gmd_det = run.Detector('gmd')

    # Runs on BD ranks. Only events that passed the filter arrive here.
    for i_evt,evt in enumerate(run.events()):
        smd.event(evt, rank=rank, 
                  ts=evt.timestamp,
                  gmd=gmd_det.raw.energy(evt)
                  )

smd.done()