# Scaling baseline results — tmo100850024 r298 (MBES)

2026-09-01. psana `lcls2_080526`, milano partition, `--account=lcls:data --exclusive`.
Run: 9,760,803 events, 10 bigdata streams × ~38 GB (~39 KB/event on disk).
All points: 100k-event cold windows (globally unique per job), serially chained jobs.
Harness: `bench/tier_baseline.py` (tiers: 0 = bare event build, 1 = + detector raw
getters for the full MBES detector set, 2 = + smalldata with a scalar per event).
Raw data: `/sdf/data/lcls/ds/tmo/tmo100850024/scratch/bench/baseline_results.csv`.

## 1. Intra-node sweep (1 node, PS_EB_NODES=1 default)

| ranks | tier 0 kHz | tier 1 kHz | tier 2 kHz | tier-1 disk GB/s |
|---|---|---|---|---|
| 10 | 21.5 | 8.6 | 7.0 | 0.66 |
| 20 | **42.1** | 17.6 | 15.4 | 1.32 |
| 40 | 34.2 | **23.5** | **19.2** | 1.58 |
| 64 | 28.9 | 18.8 | 17.6 | 1.29 |
| 100 | 29.3 | 19.9 | 17.4 | 0.83 |
| 120 | 27.4 | 18.4 | 16.5 | 0.70 |

## 2. PS_EB_NODES sub-sweep (1 node)

Tier 0: 40 ranks → EB {1,2,4,8,16} = {34.2, 37.7, **49.8**, 35.5, 30.0} kHz;
120 ranks → {27.4, 25.2, 32.4, 49.7, **58.1**} kHz (disk hit 4.8 GB/s at the top).
Tier 1: 40 ranks → {**23.5**, 22.1, 18.9, 13.4†, 11.1†}; 120 ranks → {18.4, 18.4,
21.4, 13.1†, 18.8†}. († = different node; visible node-to-node variance.)

- Pure event building scales with EB ranks (≥58 kHz, not yet saturated at EB=16).
- With detector decode, one node is pinned at ~21–23 kHz regardless of the EB split →
  the single-node tier-1 limit is worker decode/memory bandwidth, not event building
  and not storage.
- psana BD ranks pull bigdata from disk even when no detector is accessed (tier 0
  reads 1.9–4.8 GB/s): tier0→tier1 gap is decode cost, not I/O.

## 3. Inter-node sweep (40 tasks/node)

| config | tier | kHz |
|---|---|---|
| 2 nodes, EB=8 | 0 | 6.7 |
| 4 nodes, EB=16 | 0 | 12.2 |
| 2 nodes, EB=4 | 1 | 12.3 |
| 2 nodes, EB=8 | 1 | 11.2 |
| 4 nodes, EB=8 | 1 | 12.1 |
| 4 nodes, EB=16 | 1 | 9.5 |
| 8 nodes, EB=16 | 1 | 12.2 |
| 8 nodes, EB=32 | 1 | 12.1 |

**Crossing node boundaries collapses throughput to a hard ~12 kHz cap** (2–8 nodes,
any EB setting). 320 cores across 8 nodes deliver half of what 40 cores on one node do.

Hypothesis tests (tier 1, 2×40, vs 12.3 kHz reference):
- `PS_EB_NODE_LOCAL=1` (psana forces 1 EB/node): 10.7 kHz — no.
- `PS_SMD_N_EVENTS=100000` (default 20000): 12.4 kHz — no effect; not smd batching.
- `OMPI_MCA_pml=ucx`: fails — but not because UCX is missing. Transport forensics
  (`bench/transport_diag.sh`, job 36659385): the OpenMPI 5.0.6 build ships pml/ucx,
  but `ucx_info -d` on milano nodes shows **only tcp (enp65s0f0 Ethernet), self, and
  shared memory** — no RDMA devices, no `/dev` IB hardware. `--mca btl ^tcp` →
  "unreachable proc": TCP is the only inter-node path. Measured 15.5 µs / 2.35 GB/s
  (`mpi_diag.py`) is TCP-over-Ethernet at its normal speed — no silent fallback,
  no mixed-fabric issue; the partition is uniformly Ethernet.
- Both combined: 13.7 kHz — marginal.

Conclusion (corrected 2026-09-08 after a hardware level check, see §12): the cap
is psana's round trip heavy cross node protocol on single stream TCP. It is NOT a
fabric limit. Follow ups: ask S3DF to enable irdma on milano; report the protocol
sensitivity upstream; use run sharding meanwhile.

## 4. SmallData batch_size / SRV sweep (tier 2, 1×40, EB=2)

| batch_size | SRV=1 | SRV=3 |
|---|---|---|
| 1 | 2.1 | 5.5 |
| 100 | 14.1 | 15.5 |
| 1000 | **16.4** | 15.5 |

`batch_size=1` (the current `tab.py` default) costs **8×**. SRV count is negligible
once batched. The full-run smoke job (tab, gmd+evr config, defaults) measured 1.5 kHz
end-to-end — consistent with this.

## 5. Run-sharding test

Two *concurrent* independent 1×40 tier-1 jobs, disjoint mid-run windows (w53/w54):
**12.4 kHz each** (aggregate 24.9 kHz ≈ one solo job). Confounded, however, by the
skip phase: psana BD ranks read bigdata unconditionally, so each job streamed ~200 GB
of *untimed* skip I/O while the other measured. Clean rerun at windows 0/1 (negligible skip):
**26.3 + 25.8 kHz concurrently = 52.1 kHz aggregate from 2 nodes** (disk 1.6–1.9 GB/s
each). The w53/54 drop was skip-I/O contention, not a storage cap. Independent
single-node jobs stack essentially linearly — 4.3× the multi-node MPI cap at the same
node count.

Sharding design implication either way: naive event-skip sharding reads all bytes
before the shard start (O(N²/2) total I/O across N shards). Viable sharding needs
psana to skip bigdata reads outside the shard — candidates: `timestamps=` selection
in DataSource (already used by tab.py's op-tabulation path; verify it suppresses
bigdata reads) or stream-level splitting.

## 6. Real-pipeline ablation ladder (tab, 1×100, batch 1000, 100k events)

Configs `configs/bench/preproc_tab_ladder298_L{1..4}.py` (stanzas from the RUN24
production config). Rates from the h5 `walltime` dataset. Warm-cache by design
(same leading events each rung) — isolates compute, not I/O.

| rung | adds | before opt | after opt |
|---|---|---|---|
| L1 | gmd + xgmd + evr scalars | 21.9 kHz | **56.2 kHz** |
| L2 | + FZP readout/correction | 18.9 | **48.7** |
| L3 | + ATM edge finding | 11.9 | **22.0** |
| L4 | + HSD hit finding (full) | 8.0 | **15.3** |

"After opt" = the vectorized eventcodes fix (commit 4086c1e): psana's
`ts.eventcodes()` unpacks 288 bits in a per-event Python loop (~1 ms) and the
pipeline paid it up to 4× per event via `read_timing`. **Report upstream to psana.**

Full pipeline 15.3 kHz @1×100 (but see §10 — the tier-1 reference here is stale);
remaining per-event costs (ms): event build 0.75, ATM analyze 0.61, HSD read
0.31, FZP analyze 0.28, HSD analyze 0.11. Next candidates for the 90% bar:
ATM analyze internals (gaussian filters), HSD padded read.

Bugs found by the ladder (all crashed multi-SRV h5 joins or flushes, fixed on
this branch): bool datasets from `is_bg` and duck/goose `_q`; `None` `_bkg`
before ATM background initializes; `gen_fname` path-form filenames.

## 7. Second optimization round (2026-09-02)

- **ATM duplicate convolution removed** (`det_atm_step` convolved twice when
  `dead_rois` was empty; bit-exact over 300 randomized cases, 0.78 → 0.48 ms/call):
  ATM analyze 0.61 → 0.51 ms, L4 15.3 → 15.7 kHz. `r_contra_filt` now computed
  only under `return_all_data`.
- **Pipeline is delivery/output-bound now, not compute-bound**: per-rank analyzer
  time is 1.35 ms (≈69 kHz theoretical across 93 workers) yet measured 15.7 kHz;
  `event building time` (worker idle wait) is 0.77 ms/event.
- **EB scan at full pipeline**: `PS_EB_NODES` {3,6,8} → {15.7, 14.5, 11.6} kHz.
  tab's default EB=3 is already optimal; more EBs steal workers.
- **`OMP_NUM_THREADS=1` already set** by `setup_env.sh` — torch/BLAS
  oversubscription is not a factor (torch intra-op default = 1 here).
- **`timestamps=` sharding test**: works and reads only 10.85 GB where naive
  skip reads ~40 GB (3.7× I/O saving), but delivery serializes at ~1.2 kHz —
  not viable for throughput today. Practical sharding remains naive-skip
  (52 kHz aggregate demonstrated); efficient timestamp seek is an upstream
  psana ask. (Also: rank-concurrent h5py reads of the same file crash — read
  on rank 0 and broadcast.)
- **HSD `padded` is Cython** — the 0.31 ms read is compiled assembly work, not
  a Python-loop bug like eventcodes.
- L4-lean (full analysis, scalar-only output) pending — isolates the h5
  output-volume cost (#41 item 7).

## 8. op benchmark (1×100, 100k events)

`configs/bench/op_bench298.py`: fzp(800) auto/cross covariance vs binned mbes
hit times, 2 goose bins, registers A/B/I/J/AtA/AtB. Job completed in 34 s
total; the event loop itself took ~2–3 s (**~35–50 kHz**) — the OutProdStreamer
accumulation rides on BLAS and outpaces event delivery. Output verified
(AtA 2×800×800, AtB 2×800×138). **op is not a bottleneck at this register
load**; heavier MRCO-style XtY_all_HSD loads remain to be tested.

Found along the way: `tmo_utils/op_support.py` imported the pre-restructure
`configs.config_utils` path — `op.py` could not start at all on merged main
(fixed here; cherry-pick candidate).

## 9. Methodology note: deep-window skew

Repetitions at deep windows (w55/56, ~5.5M-event skips) read 17× low on the
global-wall metric: long skips desynchronize worker ranks, so
`max(t_end)−min(t_start)` counts idle waiting, and `max_events` can cut quotas
short. The harness now also records `rate_sum_hz` (sum of per-rank rates over
each rank's own active span), which is skew-immune: deep w57 reads 27.7 kHz on
`rate_sum` vs 10.5 kHz on the old metric, matching shallow-window throughput.
All headline numbers in this document came from shallow windows (≤18) where
the two metrics agree; they are unaffected.

## Emerging recommendations (draft)

1. `tab.py`: default `batch_size` → 1000 (from 1). Biggest single win, ~8×.
2. `submit.sh` defaults: 1 node × 40 tasks (from 1×10), `PS_EB_NODES` guidance:
   1–2 for real pipelines (workers are the scarce resource), 4+ only for
   light-processing jobs.
3. Do **not** use multi-node MPI jobs with the current stack; scale offline
   throughput by splitting runs/event-ranges across independent single-node jobs.
4. Expected rates (MBES-like payload, ~39 KB/event): full-detector fetch ~23 kHz/node;
   with SmallData ~16–19 kHz/node; pure counting ~50–58 kHz/node.
5. Report the ~12 kHz cross-node cap + TCP-only OpenMPI upstream (psana / env owners).

## 10. Corrected ceiling (matched baseline)

The §6 "77% / 101% of tier-1" claims used a stale reference: the original
tier-1 preset fetched a different detector set (incl. itof, raw-not-padded
hsd), still paid psana's slow eventcodes call, and ran EB=1. A matched
baseline (exactly L4's fetch list, vectorized eventcodes, EB=3, 1×100,
warm window 0) measures **56.9 kHz**. Against it:

| | rate | % of matched ceiling |
|---|---|---|
| L1 (scalars via SmallData) | 56.2 kHz | ~99% |
| L4-lean (full analysis, scalar output) | 21.1 kHz | **37%** |
| L4 (full trace output) | 15.7 kHz | ~28% |

The ≥90% criterion is NOT met. Analyzer compute (~1.05 ms/rank) supports
~85 kHz, and L1 shows SmallData-with-scalars is nearly free — so the
L1→L4lean collapse points at the per-event `smd.event(**evt_data)` call,
which no existing timer covers (it falls between the loop timer and the
event-build timer in tab.py). Next step: instrument it and reduce the
per-event dict cost (fewer keys, pre-flattened arrays).

## 11. Interleave diagnosis and knob exhaustion

With smd.event timed (0.05 ms — exonerated), the worker cycle is
wait (1.15) + analyze (1.05) ms **added serially**: the wait does not shrink
when compute grows (L1's wait is the same 1.1 ms with 15× less compute),
i.e. a BD rank's bigdata read/delivery does not overlap its own analysis —
single-threaded interleave. Ideal overlap would give ~85 kHz.

Empirical knob results (L4-lean):
- `PS_BD_CHUNKSIZE` {4 MB, 16 MB default, 64 MB}: no effect beyond noise.
- 120 tasks/node instead of 100: **26.1 kHz** (~+18%) — extra ranks partially
  hide the stall. Best full-analysis result: **~26 kHz = ~46% of the matched
  57 kHz ceiling**.

Remaining path to the 90% bar is structural, not a knob: overlap read and
compute (async prefetch in psana's BD loop upstream, or the PLANNING.md
producer/consumer split), or cut per-event analyze further (~0.5 ms ATM math
is the biggest remaining compute item).


## 12. Fabric hardware verification (2026-09-08)

The "Ethernet only fabric" attribution in §3 conflated the software stack with
the hardware, so we checked the hardware directly (`bench/fabric_inventory.sh`,
`fabric_capability.sh`, jobs 37412972/37413030/37413057, sdfmilan022/023):

- The data NIC is an **Intel E810-C at 100 Gbit** (driver `ice`). No InfiniBand
  HCA, matching the S3DF architecture docs.
- **The link delivers line rate**: aggregate one way bandwidth across cross node
  MPI pairs measures 3.7 / 10.5 / **11.7 GB/s** with 2 / 4 / 8 concurrent
  streams (11.7 GB/s is ~93 Gbit). Single stream TCP tops out around
  2.4 to 3.9 GB/s with 14.5 to 15.5 us latency.
- The **E810 is RDMA capable (RoCEv2/iWARP)** and the Intel `irdma` kernel
  module is present on the nodes but not loaded, so no RDMA devices are
  instantiated. The conda env's libfabric ships a verbs provider that would
  likely work the moment irdma is enabled; today `--mca btl ofi` has no cross
  node path and `--mca pml cm/mtl ofi` loads nothing.

So the corrected statement: the ~12 kHz multi node cap is a property of psana's
latency sensitive protocol on single stream TCP, not of the fabric. Bandwidth is
not the constraint at all (smd traffic is tiny). The practical asks are
(1) S3DF enables irdma on milano, which should cut effective latency several
fold and may lift the cap substantially, and (2) psana reduces cross node round
trips. Sharding remains the scaling path meanwhile.
## 13. Storage ceiling measured directly (2026-09-09)

Four concurrent single node tier 0 jobs (1x120, EB=16, disjoint 1M event
windows, all started the same second on four nodes): per job disk pull
3.43 / 2.28 / 2.53 / 2.34 GB/s, **aggregate ~10.6 GB/s** and ~119k events/s.
Solo the same configuration does 4.8 GB/s per node, so contention reduces per
node throughput 30 to 50% while more than doubling the aggregate, the shape of
a shared ceiling being approached rather than a wall.

Conclusions: the filesystem serves at least ~10.6 GB/s for this access
pattern, above the ~7 GB/s figure inherited from psana-gpu (which therefore
looks like a client side ceiling, not the filesystem's). No single node
configuration can reach it (event build caps ingestion at ~4.8 GB/s per node,
the full pipeline at ~1 GB/s), so storage only becomes the binding constraint
with 5 to 10 sharded full pipeline jobs running concurrently.
