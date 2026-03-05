# Datatype Recasting
Target: tradeoff precision and efficiency

For the need of downstream spooktroscopy, the total outputs are fixed to be double-precision. I considered the following options in controlling the dtype precision in the [ReadIn->Buffer->LocalSum->Reduce->AddIn] workflow
0. Read-in spectra as float64 and then keep it double all the time. No recasting
1. Recast the float32 buffer into float64 right before LocalSum
2. Recast the float32 local_sum into float64 right before Reduce
3. Recast the float32 latest_sum into float64 right before adding into the total
4. Keep it all the way float32


## Benchmark results

Validation case A.size=(102,), B.size=(204,) Nshot=200 distributed on 4 cores

Test case A.size=(1024,), B.size=(2048,), namesOI=['A', 'AtA', 'B', 'AtB'], chunk_size=20, Nshot=1000 distributed on 4 cores

|  Option  |  Rel.err  |  Time/shot on each node (msec)  |
| ---- | ---- | ---- |
| 0 | <1e-9 | 7.3738 +/- 0.5277 |
| 1 | 3.6e-8 | 7.0735 +/- 0.2921 |
| 2 | 8.6e-8 | 7.7075 +/- 0.0804 |
| 3 | 9.4e-8 | 4.4764 +/- 0.1809 |
| 4 | 1.05e-7 | 1.9056 +/- 0.0632 |
These numbers are tested on psanaq. Later on I find on psanagpuq average time is about 50% shorter.

Option2 is totally worthless compare to Option0. Option1 is also not valuable compared to Option0, because it's only 5% faster. Option3 is not valuable compared to Option4, because it's >2x slower but only 5% more precise.

Therefore my strategy is to by default keep float64 (Option0) all the time, only when specifying in config, one can use Option4

## Scan chunk_size with float64

chunk_size=5

Test case A.size=(1024,), B.size=(2048,), namesOI=['A', 'AtA', 'B', 'AtB']
Nshot=1000 distributed on 4 cores
Elapsed Time (sec): 3.1395 +/- 0.0186
Avg Time/shot on each node (msec): 12.5579 +/- 0.0742

chunk_size=20

Test case A.size=(1024,), B.size=(2048,), namesOI=['A', 'AtA', 'B', 'AtB']
Nshot=1000 distributed on 4 cores
Elapsed Time (sec): 0.9012 +/- 0.0134
Avg Time/shot on each node (msec): 3.6049 +/- 0.0537

chunk_size=50

Test case A.size=(1024,), B.size=(2048,), namesOI=['A', 'AtA', 'B', 'AtB']
Nshot=1000 distributed on 4 cores
Elapsed Time (sec): 0.4289 +/- 0.0084
Avg Time/shot on each node (msec): 1.7154 +/- 0.0336

## Communication overhead

scale up to 16-core and benchmark 

Test case A.size=(1024,), B.size=(2048,), namesOI=['A', 'AtA', 'B', 'AtB']
Nshot=4000 distributed on 16 cores
Elapsed Time (sec): 0.6870 +/- 0.1670
Avg Time/shot on each node (msec): 2.7481 +/- 0.6678
