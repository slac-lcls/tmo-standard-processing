# tmo_preproc Scaling Test Plan

Addresses [#41](https://github.com/slac-lcls/tmo-standard-processing/issues/41) (scaling
test campaign) and the offline-measurable side of
[#6](https://github.com/slac-lcls/tmo-standard-processing/issues/6) (online analysis
rates). Decisions below were settled 2026-09-01.

## Goal

Know the event rates users should expect from `tab` and `op` as a function of
`--nodes` / `--ntasks-per-node`, set defaults accordingly, and close the gap between the
full pipeline and the psana-limited ceiling.

**Success criteria:**
- `tab` (production-representative config) sustains **>= 90%** of the tier-1 baseline
  rate at the recommended default configuration.
- `op` sustains **>= 90%** of the `tab` rate at the same configuration.
- Remaining gaps are priced and documented (e.g. "FZP in h5 costs N%"), not mysterious.

## Scope

- **In:** offline batch processing (`tab` + `op`) reading XTC. The same
  `event_processor` code runs in shmem mode (`tab.py` with `mode='shmem'` opens
  `DataSource(shmem="tmo_meb1")`), so per-event costs measured here bound the online
  rate directly.
- **Deferred to beamtime:** shmem-transport timing (MEB worker wait, MonIn rate) — needs
  a running DAQ. See #6 for prior measurements and its psana-release regression
  (06-27-25 release: ~36 kHz build rate; 01-14-26 release: ~0.5 kHz — every result here
  must record the psana release for this reason).
- **Out:** FEX configuration comparison (needs a multi-experiment run survey — future
  work). GPU OP accumulation (`--partition=ampere`) is a *contingency*: only pursued if
  CPU `OutProdStreamer` provably cannot reach the success bar after optimization.

## Test data

| Instrument | Experiment | Run | Status | Notes |
|---|---|---|---|---|
| MBES (1–2 HSDs) | tmo100850024 | 298 | on psdm, 10 streams × ~38 GB | AcAc, good time dependence |
| MRCO (~16 tofs) | tmo101204825 | 231 | being restored to FFB only | reads via `SIT_PSDM_DATA=/sdf/data/lcls/drpsrcf/ffb` |

The two runs *are* the "single hsd vs 16" axis from #41. The FFB-vs-psdm read-rate
comparison happens implicitly: MBES numbers come off psdm, MRCO off FFB; a direct
same-run comparison is a second-round item.

## Code state / branch flow

1. Merge `origin/main` into `feature/tmo_preproc_restruct_v2` on a review branch
   (main-only commits `7e00dac`, `a564cff` touch only `tmo-utils/`, untouched by the
   restructure — expected clean). Review independently, push to PR #70.
2. Land PR #70 into `main`; fast-forward `dev`.
3. All benchmark work on a branch off `dev` (`bench/scaling-tests`): configs under
   `tmo_preproc/configs/bench/`, baseline scripts, opt-in timers, results doc.
   One PR, reviewed at the end of the campaign.

## Baseline: three tiers

All tiers run in the production environment (`setup_env.sh` venv), via `mpirun`, at the
same node/task geometry as real jobs.

- **Tier 0 — pure event build.** Bare `DataSource(exp=…, run=…)` loop touching only the
  event object. Ceiling set by psana2's serial components (smd0 reader +
  `PS_EB_NODES` event-builder ranks), in events/s.
- **Tier 1 — + detector fetch.** Same loop, calling the `raw`/`fex` getters for the
  benchmark detector set and discarding results. Adds bigdata I/O + decompression;
  ceiling set by storage bandwidth in bytes/s. **This is the reference for the 90% bar.**
- **Tier 2 — + SmallData plumbing.** Tier 1 plus `smalldata()` callback with
  `PS_SRV_NODES` writing one trivial scalar/event. Isolates SRV/callback overhead.

Diagnosis rule: tier 0 flattens → psana-architecture-bound (tune `PS_EB_NODES`,
`batch_size`); tier 0 scales but tier 1 flattens at constant aggregate GB/s → storage-
bound, and that GB/s is the horizontal-scaling limit quoted to users.

## Sweep design

Per tier and per run, `sbatch --partition=milano --account=lcls:data --exclusive`:

1. **Intra-node:** 1 node, tasks/node ∈ {10, 20, 40, 64, 100, 120} (milano = 128
   cores). Finds per-node sweet spot, exposes NUMA/memory-bandwidth effects.
2. **Inter-node:** tasks/node fixed at sweet spot, nodes ∈ {1, 2, 4, 8}. The knee in
   aggregate events/s (and GB/s) is the saturation point.
3. **Knob sub-sweep at the knee only:** `PS_EB_NODES`, `batch_size`.

**Measurement discipline:**
- **100k events per point, COLD.** Each repetition measures a *disjoint* event window
  (rep 1: events 0–100k, rep 2: 100k–200k, rep 3: 200k–300k). psana only fetches
  bigdata when a getter is called, so skipping to the window is cheap and the measured
  bytes are cold at every cache layer. (Verify run has >= 300k events first.)
- Timer starts at the window's first event; startup + skip time logged separately
  (startup latency goes in the user guidance too).
- 2–3 reps per point, randomized submission order (shared-filesystem variance is data).
- Every job logs: psana release, all `DataSource` kwargs, geometry, hostnames, events
  processed, wall time → events/s and derived GB/s. One CSV row per measurement.

## Pipeline decomposition (bottleneck ladder)

Primary method — **config-driven ablation** (unmodified pipeline, one stage enabled at a
time via bench configs):

`tier-1 baseline → + readout via det_evt_readout → + ATM → + hit finding (sweep
aggressiveness: height/prominence/distance) → + FZP correction → + h5 output
(with/without FZP payload) → full tab` and `op: registers list, chunk size`.

Secondary — **opt-in in-code timers** (config/env flag, permanent, useful at beamtime)
where ablation can't separate co-running stages; `py-spy dump/record` on a worker rank
for anything surprising.

Known suspects to check early:
- **Torch thread oversubscription:** every MPI rank instantiates PyTorch for
  `OutProdStreamer`; default intra-op threads × 100+ ranks/node would thrash. Check
  whether `OMP_NUM_THREADS=1` / `torch.set_num_threads(1)` is set; if not, it may be
  the single biggest op fix.
- **SmallData batch/gather cadence** vs event rate.
- **h5 payload size** with FZP included (#41 item 7).

## Configs

No in-tree config runs these runs as-is (RUN-suffix configs track run periods;
`preproc_tab_accum_mbes_RUN24` matches r298's detector names but is shmem-mode;
`op_mbes_RUN26` has the right structure). Bench configs are authored under
`tmo_preproc/configs/bench/`, loaded via the `-c` path/name form, derived from the
closest production config, and validated against the run's DAQ rollcall
(r298: `mbes_hsd`, `itof_hsd`, `tmo_fzppiranha`, `tmo_atmpiranha`, `tmo_atmopal`,
`gmd`, `xgmd`, `laser_wav8`, `pcav`, `timing`). Every config used for a published
number is committed.

## Deliverables

1. `tmo_preproc/docs/scaling_tests_2026.md` — methodology, results tables, bottleneck
   analysis, config pointers.
2. New `submit.sh` defaults (`NODES_NUM`, `TASKS_PER_NODE`) from the sweet spot, plus
   env fixes in the wrap line (e.g. `OMP_NUM_THREADS=1` if confirmed).
3. README user-guidance table: nodes × tasks → expected rate per workload class, plus
   the storage-saturation warning.
4. Optimization commits, each with before/after rates in the message.

(Issue comments on #41/#6 are written jointly afterwards, not part of the bench PR.)
