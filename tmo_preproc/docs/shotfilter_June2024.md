# Shot Filter in FZPxMBES Outer Product

## Use `smd_callback` to Improve Shot-Filter Efficiency
On June 26 JW accumulated L10309/run106 using the production version tagged on June26, where the shot filter is conducted in the global environment of the BigData (BD) cores. 
```console
(ps-4.6.3) sacct --format="JobName,Elapsed,State,AllocCPUS,Partition" | grep "r106[s|g].*COM"
    r106s0   01:58:51  COMPLETED         68       roma 
    r106s2   01:49:18  COMPLETED         68       roma 
    r106s3   01:57:55  COMPLETED         68       roma 
    r106s4   00:58:38  COMPLETED         68       roma 
    r106s5   01:05:39  COMPLETED         68       roma 
    r106s6   00:56:49  COMPLETED         68       roma 
    r106s7   00:58:10  COMPLETED         68       roma 
    r106s9   01:29:55  COMPLETED         68       roma 
   r106s11   01:05:17  COMPLETED         68       roma 
   r106s12   01:02:40  COMPLETED         68       roma 
   r106s13   01:47:58  COMPLETED         68       roma 
   r106s14   01:44:03  COMPLETED         68       roma
    r106g1   01:21:17  COMPLETED         68       roma
```

On June 27 JW read thru the psana source code and realized that skipping a step in the `run.steps()` iterator does not skip the event building for the events in those steps. So he really wanted to use the `smd_callback` argument of `ps.DataSource` to filter shots on the EventBuilding (EB) cores. The issue is, the scan variables (e.g. "step_value") are read as None in the `smd_callback`, so each event cannot be filtered by merely its own data. 

Luckily, it seems that in the first batch of events for each step, the scan variables are successfully read out. Therefore JW implemented `class StepLatchGooseFilter` to record the selected/unselected state of the current step in the scan. With goose filter integrated, the performance is significantly better than filtering in the global env.

```console
(ps-4.6.3) sacct --format="JobName,Elapsed,State,AllocCPUS,Partition" | grep "r106[s|g].*COM"
    r106g1   00:32:12  COMPLETED         68       roma 
    r106s2   00:09:13  COMPLETED         68       roma 
    r106s6   00:09:32  COMPLETED         68       roma 
   r106s11   00:10:10  COMPLETED         68       roma
```

### Throughput calculation
| Total Nshot | psana config             | len(FZP)   | len(MBES) in+out anodes |
| ----------- | ------------------------ | ---------- | ----------------------- |
| 10.3e6      | 1SMD + 4EB + 62BD + 1SRV | 800        | 25000+25000             |

The experiment run106 took 1693sec~29min.

|                     | Elapsed (sec) | accum'd Nshot  | ProcRate (Hz) | Eff. ThruPut (GBytes/sec/BDcore) |
| ------------------- | ------------- | -------------- | ------------- | -------------------------------- |
| Delay binned duck   |  570 (typ.)   |  454152 (typ.) | 797 (typ.)    | 4.2  |
| All goose           |  1932         |  794775        | 411           | 2.2  |


### Structure Tweak of shot filter classes
On June 28

Added GMD binning feature, with which JW reorganized the binning condition to two categories:
1. event-level condition, e.g. GMD and event code, implemented as `class ShotFilter`
2. step-level condition, this one needs the latching mechanism, implemented as `class StepLatchShotFilter(ShotFilter)`
After these updates, the performance is benchmarked and barely changed.

```console
(ps-4.6.3) sacct --format="JobName,Elapsed,State,AllocCPUS,Partition" | grep "r106[s|g].*COM"
    r106s2   00:08:23  COMPLETED         68       roma 
    r106s6   00:09:35  COMPLETED         68       roma 
```
Again, these are with EB shot filters.

## Tests: Distribute to Multi-nodes 
### Revisit Shot Filter on BD Cores (July 29)
Branched from the historical version where the shot filter was still done on the BD cores. Checked d1s2 and g1 again:
```console
r106s2       01:24:31  COMPLETED         68       roma
r106g1       01:49:14  COMPLETED         68       roma
```
Similar to the results on June 26, although swapped.

When splitting the 68 cores to 2 nodes, each 34 tasks, the speedup is 1.6x. When splitting to 4x16 tasks, or 8x8 tasks the speedup is 2.6x and 4.5x.
```console
r106g1N1     01:49:14  COMPLETED         68       roma
r106g1N2     01:09:28  COMPLETED         68       roma
r106g1N4     00:42:10  COMPLETED         64       roma
r106g1N8     00:24:53  COMPLETED         64       roma
r106g1N16    00:15:27  COMPLETED         64       roma
```
so having too many tasks crowded on the same node indeed lowered the speed.

### Shot Filter on EB Cores (July 31)
Increase node counts while keeping AllocCPUS~68
```console
r106g1N1     00:32:12  COMPLETED         68       roma 
r106g1N4     00:29:24  COMPLETED         64       roma 
r106g1N8     00:28:55  COMPLETED         64       roma 
```
Does not speed up as much as for the BD filter.