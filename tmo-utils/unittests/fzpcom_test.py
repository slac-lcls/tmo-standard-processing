import numpy as np
import h5py
from pathlib import Path
import pandas as pd

TABDIR = Path("/sdf/data/lcls/ds/tmo/tmol1043723/scratch/preproc/v1/")
fbaseline = h5py.File(TABDIR /"run352_v1.h5")
ftest = h5py.File(TABDIR /"run352_v1tstFZP.h5")

df_bsln = pd.DataFrame({"timestamp":fbaseline["timestamp"][...],
                        "fzp_com":fbaseline["fzp_com"][...]})

df_tst = pd.DataFrame({"timestamp":ftest["timestamp"][...],
                        "fzp_com":ftest["fzp_com"][...]})

looked_up = df_tst.merge(df_bsln, left_on='timestamp', right_on='timestamp', 
                how='left', suffixes=(None, "baseline"), copy=False)

looked_up

diff = looked_up["fzp_com"] - looked_up["fzp_combaseline"]
maxabs_diff = max(abs(diff))
if maxabs_diff > 1e-10:
    raise RuntimeError(f"INFO: FZPAnalyzer.calc_com is Bad. maxabs_diff = {maxabs_diff}")
print("INFO: FZPAnalyzer.calc_com is good")

fbaseline.close()
ftest.close()
