# Scan chunk_size with float64
without intermediate output request (Lazy Reduction)

chunksize=5

(ps-4.6.1) sh-4.2$ mpirun -n 4 python unittests/test_op.py
Test case A.size=(1024,), B.size=(2048,), namesOI=['A', 'AtA', 'B', 'AtB']
Nshot=1000 distributed on 4 cores
Elapsed Time (sec): 0.5502 +/- 0.0052
Avg Time/shot on each node (msec): 2.2010 +/- 0.0209

chunksize=20

(ps-4.6.1) sh-4.2$ mpirun -n 4 python unittests/test_op.py
Test case A.size=(1024,), B.size=(2048,), namesOI=['A', 'AtA', 'B', 'AtB']
Nshot=1000 distributed on 4 cores
Elapsed Time (sec): 0.2420 +/- 0.0050
Avg Time/shot on each node (msec): 0.9679 +/- 0.0199

chunksize=50

(ps-4.6.1) sh-4.2$ mpirun -n 4 python unittests/test_op.py
Test case A.size=(1024,), B.size=(2048,), namesOI=['A', 'AtA', 'B', 'AtB']
Nshot=1000 distributed on 4 cores
Elapsed Time (sec): 0.1834 +/- 0.0044
Avg Time/shot on each node (msec): 0.7334 +/- 0.0177

## Converting to Numpy Arrays before Reducting

chunksize=5

(ps-4.6.3) sh-4.2$ mpirun -n 4 python unittests/test_op.py
Test in balenced situation
Case A.size=(1024,), B.size=(2048,), namesOI=['A', 'AtA', 'B', 'AtB']
Nshot=1000 distributed on 4 cores
Elapsed Time (sec): 0.6244 +/- 0.0034
Avg Time/shot on each node (msec): 2.4977 +/- 0.0136

chunksize=50

(ps-4.6.3) sh-4.2$ mpirun -n 4 python unittests/test_op.py
Test in balenced situation
Case A.size=(1024,), B.size=(2048,), namesOI=['A', 'AtA', 'B', 'AtB']
Nshot=1000 distributed on 4 cores
Elapsed Time (sec): 0.1974 +/- 0.0020
Avg Time/shot on each node (msec): 0.7896 +/- 0.0079

# Conduct Outer Product on GPU
chunksize=50
GPU 0: NVIDIA A100-SXM4-40GB
Test in balenced situation
Case A.size=(1024,), B.size=(2048,), namesOI=['A', 'AtA', 'B', 'AtB']

## Single CPU & Single GPU
Buffers are pinned to the GPU, outer-product conducted on GPU. 
No MPI reduction, but the final results have been pinned back to CPU

Nshot=1000 distributed on 1 cores
Elapsed Time (sec): 0.2761 +/- 0.0040
Avg Time/shot on each node (msec): 0.2761 +/- 0.

## Multi CPU & Single GPU
With MPI reduction, before which the tensors had been pinned back to CPU

Nshot=1000 distributed on 4 cores
Elapsed Time (sec): 0.4326 +/- 0.2526
Avg Time/shot on each node (msec): 1.7303 +/- 1.0103

This is slower than multi-CPU, because of the traffic to the single GPU. 
Really not worth it.

## Multi (CPU,GPU) pairs
GPU 0: NVIDIA A100-SXM4-40GB
GPU 1: NVIDIA A100-SXM4-40GB
GPU 2: NVIDIA A100-SXM4-40GB
GPU 3: NVIDIA A100-SXM4-40GB
Nshot=1000 distributed on 4 cores
Elapsed Time (sec): 0.2214 +/- 0.2678
Avg Time/shot on each node (msec): 0.8856 +/- 1.0712

## Single CPU & Multi GPU
Requires lots of structural changes. Postpone

# Scan Nshot
Case A.size=(1024,), B.size=(2048,), namesOI=['A', 'AtA', 'B', 'AtB']
## No intermediate output request
Elapsed time in seconds
|  Nshot  |  #CPU=16  | #CPU=16, #GPU=16 |
| ----    |   ----    |   ----   |
| 1.6e4 |    1.2751 +/- 0.0713 | ? |
| 1.6e5 |   11.7832 +/- 0.4682 | ? |
| 1.6e6 |  121.5309 +/- 5.6016 | ? |
| 1.6e7 | 1520.2817 +/- 9.3496 | ? |

### "Dressed Rehearsal" Offline Analysis
Case A.size=(2048,), B.size=(29000,), namesOI=['A', 'AtA', 'B', 'AtB', "CAB"]
in tmoc00221 run 125.
Nshot=44917 distributed over 13 cores
Elapsed time = 87 seconds

