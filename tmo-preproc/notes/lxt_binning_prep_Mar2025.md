# MBESxFZP Validation March 2025
## 03/13 - 03/14
### On L10309:Run96
Using the scantab to bin on lxt_ttc
```bash
sbatch ops_mbesFZP.sh -r 96 -n -1 --suffix=dbg
# -n -1 means auto-detect number of bins from scantab
# the suffix is just a tag. Drop it if you'd like.
```
| MBEScfg.roi | FZPcfg.roi | Nbin | Nshot | 
| ----- | ----- | ----- | ----- |
| [ 5000, 25000] | [ 500, 1700] | 16 | 1.23e5 |

| nodes | ntasks/node | nEB | Job Elapsed (sec)| Nshot/Elapsed (kHz) | Note |
| ----- | ----- | ----- | ----- | ----- |--- |
| 4     | 16    |  4    | 149   |  0.83 |
| 4     | 32    |  4    | 164   |  0.75 |
| 8     | 16    |  8    | 84    |  1.46 |
| 16    | 16    | 16    | 102   |  1.21 | Since this test: Updated FZP Analyzer to OOP |
| 8     | 16    | 16    | 102   |  1.21 |
| 8     | 16    |  8    | 105   |  1.17 |
| 8     | 16    |  8    | 99   |  1.24 | Rolled back FZP Analyzer, not much diff, so the prev was a fluke. Restoring OOP FZPAnalyzer |
| 16     | 16    |  8    | 97   |  1.24 | Since this test: restored OOP FZPAnalyzer |
|  8     | 16    |  8    | 96   |  1.24 | 


### On L10309:Run106
Using the scantab to bin on lxt_ttc
```bash
sbatch ops_mbesFZP.sh -r 106 -n -1 --suffix=dbg128
# the suffix is just a tag. Drop it if you'd like.
```

| MBEScfg.roi | FZPcfg.roi | Nbin | Nshot | 
| ----- | ----- | ----- | ----- |
| [0, 25000] | [ 500, 1300] | 18 | 1.033e7 |

| Config | nodes | ntasks/node | nEB | Job Elapsed (sec)| Nshot/Elapsed (kHz) | Note |
|---| ----- | ----- | ----- | ----- | ----- |--- |
| 1 |  8     | 16    |  8    | ?   |  ? | jobid=383885, **FAILED** Error: not able to completely read big data (asked: 16669448 bytes/ got: 11364 bytes) |
| 2 |  16     | 16    |  8    | 1730  |  6.0  | jobid=440752,  |
| 3 |  24     | 16    |  8    | 410   |  25.2 | jobid=443329,  |
| 4 |  16     | 16    |  5    | 509   |  20.3 | jobid=445234,  |
| 3 |  24     | 16    |  8    | 390   |  26.5 | jobid=456308, After switching to read HSD FEX. All previous ones are reading raw wf. Also the MBES roi -> (5000,25000), unlike the previous ones.|

Both Tests 3 and 4 deliver reasonable thruputs. I'll keep the config as Test 3.

#### Binning vs Filtering Mode
Apple-to-apple comparison with the filtering mode tested **in July 2024** on L10309:Run106, see `shotfilter_july2024.md`. 
Specifically, compare to the one using

* 1x68 tasks per delay bin of duck shots, plus
* 8x8 tasks on goose shots.

For reference, run106 took 1693sec~29min in lab time, running at 8kHz.

| Mode | Job Run Time (sec) | Nodes used | Total Tasks created | Per-Node Mem Alloc (Estimated, GB) | Total Mem Alloc (Estimated, GB)
|------|------|------|------|------|---|
| Binning   | **390**  | 24 |  384 | 93.6 | 2247 |
| Filtering | 1493 | 25 | 1220 | **22** | **397**|

* First glance: binning mode is time-efficient, Filtering mode is memory-efficient.
* But the cause for the memory efficiency of the filter mode is: each slurm job is dedicated to a single bin, unlike the binning mode keeps all nodes for all bins.
* * The scaling of memory complexity of the current binning mode is a **risk**. On each node, the memory request is #task_per_node * #bin * #mem_per_opstreamer.
  * In contrast, the memory request of the filter mode is independent from #bin.
  * This risk can be resolved in future dev of the binning mode by
  * 1. split the MPI tasks into subsets
    2. designate each subset with a bin
    3. in smd_callback function, figure out the bin index, and then use the destination to send each shot to one of the designated processes for the bin it belongs to.

### On L10309:Run91
| MBEScfg.roi | FZPcfg.roi | Nbin | Nshot | 
| ----- | ----- | ----- | ----- |
| [5000, 25000] | [ 500, 1300] | 18 | 1.666e7 |

| Config | nodes | ntasks/node | nEB | Job Elapsed (sec)| Nshot/Elapsed (kHz) | Note |
|---| ----- | ----- | ----- | ----- | ----- |--- |
| 4 |  16     | 16    |  5    | 3104   |  5.4 | jobid=451024, reading raw waveform. BD total analysis (highly correlated with BD Total Processing) rate started at 32kHz, but started rolling off after 5min, to a minimum of 2kHz, which then recovered back to 6kHz. This instability is suspected to result from first-time xtc-reading after a long time.|
| 3 |  24     | 16    |  8    | 604   |  27.6 | jobid=457141, reading FEX |
| 4 |  16     | 16    |  5    | 743   |  22.4 | jobid=458022, revisit reading raw waveform. 10min after start, the BD Total Processing Rate and BD Total Analysis Rate maintain at >26kHz. This strongly indicates that the 5.4kHz measured above was constrained by bigdata-fetching on old data. |

### Take-aways
1. Config 3 is expected to support 27kHz processing rate for the data dimension 
above (Nchn=2, Nt=2e4, Nw=800, Nbin=18).
2. Config 4 is a back-up, in case Config 3 is pending for too long due to an aggressive resource allocation request. It offers 20kHz processing rate.