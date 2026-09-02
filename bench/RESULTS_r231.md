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
