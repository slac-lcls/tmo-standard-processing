import sys
import time

import psana as ps
import numpy as np

import matplotlib.pyplot as plt 

from collections import deque

# ds_kwargs = {'detectors' :['mrco_hsd','xgmd','gmd','fzp_piranha','atm_piranha_ip1','timing']}
ds_kwargs = {}
run_num = 37
ds = ps.DataSource(exp='tmo101347625', run=[run_num],max_events = 10_000 ,**ds_kwargs)
myrun = next(ds.runs())

mrco_hsd = myrun.Detector('mrco_hsd').raw.padded
xgmd = myrun.Detector('xgmd').raw.milliJoulesPerPulse
gmd  = myrun.Detector('gmd').raw.milliJoulesPerPulse
fzp_piranha = myrun.Detector('fzp_piranha').raw.raw
atm_piranha_ip1 = myrun.Detector('atm_piranha_ip1').raw.raw
evrs = myrun.Detector('timing').raw.eventcodes
dest = myrun.Detector('timing').raw.destination

build_tic,build_times,build_evts = time.time(),0,0
readin_tic,readin_times,readin_evts = time.time(),0,0

for nevt,evt in enumerate(myrun.events()):
    build_times += (time.time()-build_tic)
    build_evts += 1

    readin_tic = time.time()

    mrco_hsd(evt)
    xgmd(evt)
    gmd(evt)
    fzp_piranha(evt)
    atm_piranha_ip1(evt)
    evrs(evt)
    dest(evt)

    readin_times += (time.time()-readin_tic)
    readin_evts += 1
    
    build_tic = time.time()
print('run',run_num)
print(ds_kwargs)
print('build times {0} us'.format(int(build_times/build_evts*10**6)))
print('reading times {0} us'.format(int(readin_times/readin_evts*10**6)))
