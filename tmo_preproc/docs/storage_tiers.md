# Storage tiers and when to check them

A preprocessing job reads at the pace of its slowest stream. On S3DF that pace is set less by
the code than by which storage tier the run's files sit on, so every rate measurement, and the
occasional baffling slow production job, starts here.

## The facts

- S3DF's Weka filesystem tiers data to an object store by age and access. A first read from
  the object tier runs at a few MB/s per stream. From SSD it runs near 1 GB/s per stream.
- A run's bigdata streams (`<exp>-r<run>-s<nn>-c000.xtc2`) and its index files
  (`smalldata/<exp>-r<run>-s<nn>-c000.smd.xtc2`) tier independently. Hot bigdata with cold
  index files still stalls the whole job, because every rank waits on the index reader.
- The FFB copy under `/sdf/data/lcls/drpsrcf/ffb` is always on SSD but has a finite retention,
  and it may lack the `smalldata/` index files. psana needs both halves in one directory.
- Reading a cold file does not reliably bring it back to SSD. Restoring a run is a request to
  data management, not something a job or a script can do.
- "Cold" means two different things. Tier is a property of the file and is the same from every
  node. Page cache is a property of the node that read the file: psana buffers 16 MB per
  stream, so a second job on the same node and the same event window reads warm.

## When it matters, by kind of test

**Throughput and scaling measurements.** Tier matters completely. Check every stream and the
index files before submitting, and check at the depth the job will reach, not only the first
gigabyte. On a tiered run only a prefix of each stream is typically hot. A job can run at full
speed for ten seconds and then collapse by a factor of a hundred when it passes the end of the
prefix. Prefer the FFB copy, or ask for a restore, and give the job the whole run.

**Analyzer A/B micro benchmarks on a few thousand shots.** Tier is irrelevant after the first
touch. Warm data is fine and preferred. What matters is pairing both variants on the same shots,
since analyzer time depends on hit content, and alternating the order (A, B, A).

**Production like cold reads.** You want the hot tier but an untouched page cache. Use a fresh
event window (`--max_events` plus a skip) and a node that has not read the run; submit.sh
takes `-x` for that. The data do not need to change, only the node.

**Writer and backpressure tests.** Tier only has to be not cold. The thing under test is the
h5 writers, and any SSD resident run exposes it.

**Short jobs, under a million events.** Usually fine on the hot prefix, and exactly the regime
where the cliff hides. Check the depth the job will reach.

## How to check

One timed first touch of 64 MB at the depth of interest, per file:

```bash
# offset in GB * 64 gives the skip in 16 MB blocks
time dd if=/sdf/data/lcls/ds/tmo/<exp>/xtc/<exp>-r<run>-s001-c000.xtc2 of=/dev/null bs=16M count=4 skip=0
time dd if=/sdf/data/lcls/ds/tmo/<exp>/xtc/<exp>-r<run>-s001-c000.xtc2 of=/dev/null bs=16M count=4 skip=512   # 8 GB in
time dd if=/sdf/data/lcls/ds/tmo/<exp>/xtc/smalldata/<exp>-r<run>-s001-c000.smd.xtc2 of=/dev/null bs=16M count=4
```

Under 100 MB/s is the object tier. Hundreds of MB/s is SSD under contention. Around 1 GB/s or
more is SSD or page cache. Repeat for the largest streams and at least one index file, and for
the FFB root if that is where the job will read. Do it on a login node when the question is
the tier, and not right before a cold cache measurement on the compute node that will run it,
because the check warms what it reads.

## How to tell afterwards that a run was cold

tab.py prints a whole job summary at the end of every run. A cold tier shows as:

- a large event building time per event in the Timing Summary, while the analyzer times are
  normal;
- `storage, last psana sample` at tens of MB/s on the index reader or the event builders;
- a loop wall far longer than the per rank sum implies.

In Grafana the same job shows the build band dominating the time breakdown panel and the
storage read speed panel at tens of MB/s. A rate from such a job is not a measurement of the
code and should not be quoted.

## If the run is cold

Ask data management to restore the run to the FFB or back to the hot tier. As a stopgap, a
directory of symlinks to the FFB bigdata files plus a copy of the index files, pointed at
through `PSDSKwargs['dir']` (bench/bench_config.py: `BENCH_XTC_DIR`), gives psana a complete
warm run. Treat it as a snapshot: it goes stale when either source moves.
