# bench: measuring tmo_preproc

What a benchmark job changes relative to a production job, and the three files that implement
it. Results from past campaigns live in the GitHub issues (#41, #99, #108), not here.

## What a benchmark changes

1. **Slurm account and node choice.** Benchmarks charge `lcls:data` and may need to avoid
   nodes that already read the run. `submit.sh -A lcls:data -x <nodes>`. `--mem=0` is already
   the default and gives the job the whole node.
2. **Knobs from the environment, not the config file.** Writer count, event builder count,
   monitoring, data location. `bench_config.py` applies them on top of any production config.
3. **Monitoring on.** `BENCH_MONITOR=1` sets `PSDSKwargs['monitor']` and tab.py publishes its
   gauges next to psana's. Off in production.
4. **Bounded, isolated output.** `--max_events`, an h5 named after the Slurm job id under
   `<exp>/scratch/bench/`. The data product is the log; delete the h5 afterwards.
5. **Storage tier discipline.** Rates from a run on the cold tier are not measurements. Read
   `tmo_preproc/docs/storage_tiers.md` before submitting.
6. **The detector set is not bench's business.** The thing measured is a production config as
   it is. A subset for an ablation is a two line config that imports the production one.

Everything a job needs to be reproducible is printed by tab.py itself for every job: code
version, psana release, interpreter, host list, rank layout, DataSource arguments at the start,
and the whole job delivered rate at the end. submit.sh adds a `JOB` line with the Slurm id, node
list and epoch seconds at both ends of the log.

## Running one

```bash
cd <repo root>
BENCH_BASE=tab_mrco BENCH_SRV=16 BENCH_EB=4 BENCH_MONITOR=1 \
tmo_preproc/launchers/submit.sh -m tab -e <exp> -r <run> -c bench/bench_config.py \
    -n 4 -t 100 -A lcls:data -- --max_events 1000000
```

`BENCH_BASE` is a name under `tmo_preproc/configs/`, a dotted module, or a path to a `.py`.
The other knobs and their defaults are in the docstring of `bench_config.py`. Vary one knob per
job: nodes or tasks per node first, then writers, then event builders. The log goes to
`/sdf/data/lcls/ds/tmo/<exp>/scratch/tab/`.

## Reading the result

At the end of the log:

```
  Delivered rate — whole job
  worker ranks that built events: 393 on 4 host(s)
  events built: 1000000
  loop wall (first event anywhere to last anywhere): 13.0 s  ->  delivered 76.9 kHz
  per rank: median 196 Hz  min 150  max 210  ->  sum 79.3 kHz
  rank start spread: 2.1 s   rank end spread: 0.9 s
  storage, last psana sample: index reader 1100 MB/s, event builders 600-1400 MB/s
```

Quote the delivered rate. The per rank sum is the capacity of the workers if nothing waited,
immune to rank skew. If the start spread is a large fraction of the loop wall the job was too
short to measure; use more events. The Timing Summary above it splits the per event time by
analyzer, with the event building time (waiting for the next event) printed separately.

## Grafana

`grafana/make_dashboard.py` generates `grafana/tmo_preproc_dashboard.json`. Import it once on
pswww Grafana (Dashboards, New, Import). Pick the Slurm job id in the dropdown; it appears
about a minute after the ranks enter the event loop, and the page refreshes every 10 s.

Read top to bottom. Delivered rate is the headline. The stacked build, loop and send bands say
what limits it: send is writer backpressure (raise `BENCH_SRV`), build is event builders or
storage (check the storage read speed panel, then `BENCH_EB`), loop is the analyzers, the only
band code changes move. Every panel description carries the full interpretation. To change a
panel, edit the `PANELS` list and reimport.

Two psana gauges to treat with care: `psana_bd_rate` is sampled on the event builders and reads
about three times low, and `psana_srv_rate` is the writer's speed while appending, not its
throughput. The tmo_* gauges and `psana_bd_ana_rate` are the reliable ones.
