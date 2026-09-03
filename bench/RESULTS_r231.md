# Scaling baseline results — tmo101204825 r231 (MRCO)

2026-09-01. Same harness/method as `RESULTS_r298.md` (100k-event cold windows,
serial chains, `--account=lcls:data --exclusive`, psana `lcls2_080526`).
Run: 8,466,003 events, ~20 real streams, 363 GB (~43 KB/event on disk).
Preset `mrco25`: `mrco_hsd.padded` (FEX, 16 tofs), `fzp_piranha.raw`,
`atm_piranha_ip1.raw`, gmd/xgmd, eventcodes.
CSV: `/sdf/data/lcls/ds/tmo/tmo101204825/scratch/bench/baseline_results.csv`.

## Intra-node sweep (1 node, EB=1; tier 2 batch=1000/SRV=1)

| ranks | tier 0 kHz | tier 1 kHz | tier 2 kHz | tier-1 payload GB/s |
|---|---|---|---|---|
| 10 | 18.7 | 4.0 | 3.5 | 15.2 |
| 20 | **27.1** | 5.9 | 5.4 | 22.4 |
| 40 | 20.5 | 5.1 | 8.9 | 19.2 |
| 64 | 19.9 | 5.9 | 9.4 | 22.6 |
| 100 | 17.3 | **10.4** | **10.2** | 39.4 |
| 120 | 16.4 | 9.6 | 9.0 | 36.3 |

## MBES vs MRCO (the "1–2 hsd vs 16" axis, issue #41)

| | MBES r298 | MRCO r231 |
|---|---|---|
| events on disk | 9.76M, ~39 KB/evt | 8.47M, ~43 KB/evt |
| tier-0 peak | 42.1 kHz @20 | 27.1 kHz @20 |
| tier-1 peak | 23.5 kHz @40 | 10.4 kHz @100 |
| decoded payload/event | ~250 KB | **~3.8 MB** (88× disk size) |
| SmallData cost at peak | 10–18% | ~2% (decode-bound) |

Key findings:
- **FEX-padded decode dominates MRCO**: reconstructing 16 padded channels inflates
  43 KB on disk to ~3.8 MB in memory per event. Tier-1 moves ~39 GB/s of decoded
  data at peak — the node's memory bandwidth is the working ceiling, not I/O
  (disk stayed < 1 GB/s) and not event building.
- **The optimal tasks/node is instrument-dependent**: MBES peaks at 40 ranks and
  *degrades* beyond; MRCO keeps gaining to 100 (NUMA spread effects on a
  memory-bound decode). A single default of **100 tasks/node** is the best
  compromise: MBES loses ~15% vs its optimum, MRCO loses nothing.
- Non-monotonic MRCO curve (dip at 40, jump at 100) suggests rank-to-NUMA placement
  matters; explicit `--cpu-bind` binding is worth a follow-up test.
- Optimization leads for the pipeline ladder: read FEX `peaks`/`peak_times`
  directly instead of reconstructing padded waveforms where the analysis allows;
  check dtype of the padded reconstruction (float64 → float32 halves the memory
  traffic).

## Optimization-round measurements (2026-09-03)

### Matched ceilings (1×120, EB=3, cold windows)
| preset | wall-metric | rate_sum (per-rank capacity) | decoded payload |
|---|---|---|---|
| `mrco25` (padded, 16 ch) | 13.3 kHz | 45.8 kHz | **50.5 GB/s** |
| `mrco25_peaks` (sparse FEX) | 14.5 kHz | **93.9 kHz** | **0.07 GB/s** |

Serial probe: `padded()` = 1.64 ms/event (16 ch × 29,680 f64 samples + times
≈ 7.6 MB/event); `peaks()` = 0.16 ms — same physics content, 10× cheaper,
700× less memory traffic.

### Pipeline ladder (tab, 1×120, batch 1000, 100k events)
Note: every rung tabulated exactly 49,984/100k events — gmd appears on only
half of r231's shots and `break_bool=True` drops the rest. Rates below are
tabulated-events/s.

| rung | rate | compute/event |
|---|---|---|
| L1 scalars | 34.3 kHz | 0.04 ms |
| L2 +fzp | 27.7 | 0.30 |
| L3 +atm | 16.5 | 1.69 |
| L4 16-tof full gate | **4.4 kHz** | **10.5 ms** |
| L4 single-tof | 6.1 | 6.8 |
| L4 single-tof + waveform out | 6.0 | 6.8 |

Timing split (L4 vs L4ch1): **`padded` read costs 3.7–4.2 ms/event regardless
of how many channels the config uses** — psana's Cython reconstructs all 16
unconditionally. Hit finding adds ~0.30 ms per channel at full gate
(production's roi 0–5485 would cut that ~5×). ATM analyze costs 1.6 ms here
vs 0.5 on r298 — unexplained, separate lead.

### Conclusions
1. **A FEX-peaks-direct analyzer is the flagship MRCO optimization**: it
   replaces the 3.7–4.2 ms unconditional decode (and potentially the
   per-channel find_peaks) with a ~0.2 ms sparse read — projected L4-16ch
   compute 10.5 → ~2.2 ms/event (~5×), making MRCO delivery-bound like MBES.
   Requires an analyzer that consumes `peaks()` segments; hit-finding parity
   with the padded path is a physics decision for the team.
2. Config guidance meanwhile: set the hsd `roi` to the physical region
   (not full gate), and don't pay `padded` for a single channel expecting
   savings — the decode is all-or-nothing.
3. gmd-on-half-shots: MRCO configs should consider `break_bool: False` or
   filtering on xgmd to avoid silently halving tabulated statistics.

### 16-tof op benchmark (1×120, evr_282 filter)
`op_bench231.py`: A=fzp(800), K–Z = 16 binned tof-hit-time registers,
AtA + 16 At{tof} (800×250) matrices. Ntot=[49984] (every gmd-valid event
accumulated). Loop ~7–8 s for 100k deliveries (~13 kHz) — identical to the
padded-decode-limited tab front end; the accumulator adds no measurable cost
even at 17 covariance matrices. Bottleneck remains upstream decode, exactly
as issue #41 anticipated. (First attempt used evr_136, which never fires on
r231 — Ntot was 0; filter corrected to evr_282.)
