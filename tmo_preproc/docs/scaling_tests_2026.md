# Scaling tests, September 2026 — summary and user guidance

Campaign addressing issues #41 and #6 (offline side). Full methodology in
`SCALING_TEST_PLAN.md`; complete result tables in `bench/RESULTS_r298.md`
(MBES) and `bench/RESULTS_r231.md` (MRCO); raw CSVs in each experiment's
`scratch/bench/`. psana release `lcls2_080526`, milano partition.

## What users should expect (after this branch)

Rates for a ~40 KB/event run at the defaults (1 node × 100 tasks,
`batch_size=1000`, EB=3/SRV=3):

| workload | rate |
|---|---|
| tab, MBES-style (2 HSD raw + piranhas + ATM + hit finding), scalar output | **~21 kHz** (~26 kHz at 120 tasks) |
| same, with FZP/ATM traces + waveforms in the h5 | ~15 kHz (traces cost ~22%) |
| op, fzp×hits covariance (A/AtA/AtB) | keeps up with tab (loop ~35–50 kHz) |
| tab, MRCO-style (16-tof FEX-padded) | ~10 kHz (memory-bandwidth-bound) |

For context, the pre-campaign defaults (1×10, `batch_size=1`) delivered
~1.5 kHz on the same workload — a 10× improvement. Against a properly matched raw-psana baseline (same
detector set, vectorized eventcodes, same EB split: 56.9 kHz), the full
pipeline is at ~37–46% — the gap is structural: a psana worker rank cannot
overlap its bigdata reads with its own analysis (single-threaded interleave),
so delivery wait and compute add instead of hiding each other. Fix paths:
async prefetch upstream in psana, or the producer/consumer architecture in
PLANNING.md. 120 tasks/node partially hides the stall for analyzer-heavy
configs (+~18%).

## Rules of thumb

1. **One node.** Multi node MPI jobs cap at ~12 kHz *total* regardless of node
   count on the current software stack. This is not a fabric limit: milano's
   100GbE delivers line rate (11.7 GB/s measured across parallel streams) and
   the E810 NICs are RDMA capable (irdma present but not enabled). The cap is
   psana's latency sensitive cross node protocol on single stream TCP
   (14.5 us). Until irdma lands or psana changes, scale a backlog with several
   independent single node jobs; two concurrent jobs measured 52 kHz aggregate.
2. **100 tasks/node** is the cross-instrument default (MBES alone peaks at 40;
   MRCO needs 100). `PS_EB_NODES=3` (tab's default) is optimal for real
   pipelines — more event builders only help when analyzers do almost nothing.
3. **`batch_size` ≥ 100 always** (default is now 1000). `batch_size=1` costs 8×.
4. **Output volume is a knob**: `return_all_data`/`return_waveform` flags cost
   ~22% at MBES rates; leave them off unless the traces are needed.
5. Storage is not the limiter for a single node (max ~5 GB/s observed vs
   ~7 GB/s available). Cold-cache rates are what these tables quote.

## Notable fixes landed with this campaign

- Vectorized `timing.raw.eventcodes` readout (psana unpacks 288 bits in a
  per-event Python loop, ~1 ms, and the pipeline paid it up to 4× per event) —
  the largest single win. Worth an upstream psana issue (`psana/detector/ts.py`).
- Removed a duplicate 250-tap convolution in ATM edge finding (bit-exact).
- `batch_size`/tasks-per-node defaults set from measurement.
- Offline multi-SRV h5 joins crashed at end-of-job on bool (`is_bg`,
  duck/goose `_q`) and `None` (`_bkg`) datasets — fixed.
- `op.py` could not start post-restructure (`op_support` imported the old
  `configs.` path) — fixed.
- `tab.py --max_events` for bounded test runs; path-form `-c` output names fixed.

## Known limits / future work

- The ~12 kHz cross-node cap: ask S3DF about RoCE/IB on milano; report the
  protocol round-trip sensitivity upstream.
- `DataSource(timestamps=…)` reads 3.7× fewer bytes than skipping but
  serializes delivery (~1.2 kHz) — efficient seek is an upstream ask; until
  then, sharding uses naive skip (skip I/O grows with shard depth).
- MRCO: padded-decode inflation (43 KB disk → ~3.8 MB memory per event) is the
  dominant cost — reading FEX `peaks` directly, or a float32 padded path, are
  the next optimization candidates.
- FEX configuration comparison across experiments: deliberately out of scope
  (needs a multi-experiment run survey).
