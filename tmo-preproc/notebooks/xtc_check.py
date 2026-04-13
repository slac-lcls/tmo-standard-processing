import psana as ps
import matplotlib.pyplot as plt 
import numpy as np
import sys
from collections import deque

ds = ps.DataSource(exp='tmo101333524', run=[420])#,live=True,dir=f"/sdf/data/lcls/drpsrcf/ffb/tmo/tmo101333524/xtc")
myrun = next(ds.runs())
for keys,values in myrun.detinfo.items():
    print(keys)
    print(f'\t {values}')
