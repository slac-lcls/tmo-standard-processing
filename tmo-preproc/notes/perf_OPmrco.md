# MRCO Outer-Product Performance Log
## Aug 28
JW implemented `ops_mrco.py` and debugged on tmox42619:Run187. Conducted two tests:
1. binning-free
```bash
sbatch ops_mrco.sh -r 187
```
2. 10 GMD-bin
```bash
sbatch ops_mrco.sh -r 187 -b0 0 -b1 0.4 --nbins=10 --suffix=10gmd
```

### Task Scope Overview
|      Quantity         |                     Dimension                   | 
|-----------------------|-------------------------------------------------|
| Single-shot   HSD     |  8channels x (50ToFbins_in+50ToFbins_out) = 800 |
| Single-shot "FZP"=VLS |              256                                |
| Single-shot  GMD      |               1                                 |
| Requested Tensors (f64 entries) | ~ 800x800 + 256x256 + 256x800  = 9.1e5     |

|    Name                       | Value |
|-------------------------------|-------|
| Total Nshot                   | 4e4   |
| #hit in All 100 ToFbins per shot per HSDchannel | mean=5  |
| HSDchannel Full-length (div.) | 17500 |
| Length of each ToFbin (div.)  | 20    |

### Performance

|                                  | Binning-free | 10 GMD-bin |
|----------------------------------|--------------|------------|
| Slurm Job Elapsed (sec)          | 19           |   18       |
| Nshot / Elapsed (kHz)            |  2.1         |   2.2      |
| Single-shot Load   (mean+/-std msec) | 3.4+/-0.2    |  3.4+/-0.2 |
| Single-shot OP add (mean+/-std msec) | 0.1+/-0.8    |  0.1+/-0.6 |
| 1/(Single-shot Processing time) (kHz)|  0.29        |   0.29     |
| MPI Reduce time (msec)           |  180        |   420      |
| H5 save time (msec)              |  7          |    43      |

psana config = 1SMD + 4EB + 26BD + 1SRV, on 2 nodes, 16 tasks each node


## Aug 29: Expanded Test Dataset
JW found Runs 187-191 & 193-198 are similar enough for the purpose of this test. Here're the numbered tests:

1. binning-free on 187-191
```bash
sbatch ops_mrco.sh -r 187-191
```
2. 10 GMD-bin on 187-191
```bash
sbatch ops_mrco.sh -r 187-191 -b0 0 -b1 0.4 --nbins=10 --suffix=10gmd
```
3. binning-free on 187-191 & 193-198
```bash
sbatch ops_mrco.sh -r "(187-191,193-198)"
```
4. 10 GMD-bin on 187-191 & 193-198
```bash
sbatch ops_mrco.sh -r "(187-191,193-198)" -b0 0 -b1 0.4 --nbins=10 --suffix=10gmd
```

Updated stats
|    Name                       | Value in Tests 1&2 | Value in Tests 3&4 |
|-------------------------------|--------------------|--------------------|
| Total Nshot                   |       1.8e5        |        3.9e5       |
| Mean #hit in All 100 ToFbins per shot per HSDchannel |   6   |   6      |

### Performance

|                                             | Test 1  | Test 2 | Test 3 | Test 4 |
|---------------------------------------------|---------|--------|--------|--------|
| Slurm Job Elapsed (sec)                     |  58     |  57    | 112    | 113    |
| Nshot / Elapsed (kHz)                       |  3.1    |  3.1   | 3.5    | 3.5    |
| Mean Single-shot Load   (msec)              |  3.6    |  3.7   | 3.6    |  3.6   |
| Mean Single-shot OP add (msec)              |  0.2    |  0.1   | 0.15   | 0.15   |
| 1/(Mean Single-shot (Load+OPadd) time) (kHz)|  0.26   |  0.26  | 0.27   | 0.27   |
| MPI Reduce time (msec)                      |  300    |   410  | 131    | 750    |
| H5 save time (msec)                         |  15     |    54  |   8    |  60    |

## Sept 5: Scaling Up ProcRate

Make the comparison on with Test 3

### Performance

|      Decription             | nodes | ntasks/node | nEB | Job Elapsed (sec)| Nshot/Elapsed (kHz) | From 1st evt To end (sec) |
|-----------------------------|-------|-------------|-----|------------------|---------------------|---------------------------|
| Float BD, Keeping 4EB       |   2   |     16      |  4  |     112          |         3.5         |                           |
| Float BD, Keeping 4EB       |   4   |     16      |  4  |      71          |         5.5         |                           |
| Float BD, Keeping 4EB       |   8   |     16      |  4  |      76          |         5.1         |                           |
| Float BD, Lock EB=1/8Nproc  |   2   |     16      |  4  |     112          |         3.5         |                           |
| Float BD, Lock EB=1/8Nproc  |   4   |     16      |  8  |      79          |         4.9         |                           |
| Float BD, Lock EB=1/16Nproc |   4   |     16      |  4  |      71          |         5.5         |                           |
| Float BD, Lock EB=1/16Nproc |   8   |     16      |  8  |      65          |         6.0         |   55.5                    |
| Float BD, Lock EB=1/16Nproc |  16   |     16      | 16  |      63          |         6.1         |   


## Sept 10: Performance Benchmark on 3e7-shot Test Dataset
JW and Chris touched base and decided to test with the high-rep-rate short-waveforms taken by Ricardo in tmox1009422:run61.

### Task 5: binning-free on run61
```bash
sbatch ops_mrco.sh -r 61
```

|      Quantity           |                     Dimension                    | 
|-------------------------|--------------------------------------------------|
| Single-shot   HSD       |  16channels x (80ToFbins_in+80ToFbins_out) = 800 |
| Single-shot "FZP"=HSD17 |                320                               |
| Single-shot  GMD        |                 1                                |
| Requested Tensors (f64 entries) | ~ 2560x2560+320x320+320x2560+2560 = 7.5e6     |
| Total Nshot             |          3e7                                     |
| Mean #hit in All 100 ToFbins per shot per HSDchannel |    80               |

![](./img/opMRCO_arch.png)

Emulation Strategy:
1. FZP = HSD channel 17
2. Kept HSD baseline correction 
3. Added peaks: one peak (0,110,-2,0) every four HSD samples

Maintaining total ntask=256

|      Decription         | nodes | ntasks/node | nEB | Job Elapsed (sec)| Nshot/Elapsed (kHz) | From 1st evt To end (sec) |
|-------------------------|-------|-------------|-----|------------------|---------------------|---------------------------|
| sparse dist 16nodes     |  16   |     16      |  16 |     496          |         60          |            479            |
| 8 nodes nEB=16          |  8    |     32      |  16 |     576          |         52          |            543            |
| 8 nodes nEB=8 (**Current Opt.**)  | 8 |  32   |  8  |     569          |       **53**        |            535            |
| 5 nodes nEB=8           |  5    |     51      |   8 |     660          |         45          |            625            |
| 4 nodes nEB=20          |  4    |     64      |  20 |     658          |         46          |            631            |
| 4 nodes nEB=16          |  4    |     64      |  16 |     655          |         46          |            627            |
| 4 nodes nEB=8           |  4    |     64      |   8 |     651          |         46          |            613            |


### Task 6: binning-free on run62
There is FZP data in this test run, so drop Emulation Strategy 1. In total there are 1.97e9 shots in this test, but only 1/13 of the dataset (1.51e8 shots) are with valid `.raw.waveform` from the HSD.
```bash
sbatch ops_mrco.sh -r 62
```

|      Description        | nodes | ntasks/node | nEB | Nshot | Job Elapsed (sec)| Nshot/Elapsed (kHz) | From 1st evt To end (sec) |
|------------------------|-------|-------------|-----|-------|------------------|---------------------|---------------------------|
| Baseline: keep emulating FZP with HSD17, full dataset  |  16   |     16      |  16 | 1.51e8 |    4622         |       32.8          |            4606            |
| Keep emulating FZP with HSD17, max_events=9e7  |  16   |     16      |  16 | 7.42e6 |     246    |       30.2          |          225           |
| Read actual FZP,  max_events=9e7               |   16   |     16      |  16 | 7.42e6 |    254     |       29.2          |        234            |
| Read actual FZP,  max_events=9e7               |   8   |     32      |  8  | 7.42e6  |    460          |       14.3          |            140            |

* Reading ~90% empty shots slows down the task 5 processing to 33kHz with the 16x16 nEB=16 setup.
* Compare to the FZP-emulated test, the FZP-readout test is 3% slower, which is a negligible slow-down
* 32task x 8node is still good for actually reading out the FZP.

## Nov 1: Performance Benchmark on X10168 Run207

|      Quantity           |                     Dimension                    | 
|-------------------------|--------------------------------------------------|
| Single-shot HSD       |  16channels x (3747ToFbins_in+3077ToFbins_out) = 1.09e5 |
| Single-shot FZP    |                800                               |
| Single-shot  GMD        |                 1                                |
| Requested Tensors (f64 entries) | ~ 800x1.09e5+800x800+800+1.09e5 = 8.79e7     |
| Total Nshot             |          1.78e6                                     |

|      Description        |  Nshot | Job Elapsed (sec)| Nshot/Elapsed (kHz) | nodes | ntasks/node | nEB |
|------------------------|-------|-------------|-----|-------|------------------|---------------------------|
|  (FZP,GMD)x(KEroi0, KEroi1), no BtB |   1.78e6 |    **111**        |       16.0                      | 8   |     32     |  8 |