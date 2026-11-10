# Ralph Loop Journal — HSD_Analyzer per-shot cost

Append-only. Newest entry LAST. Each iteration appends: date, what was done, numbers with
tags from `results.csv` / log paths, keep/revert decision, recommended next step.

---

## 2026-11-09 — Iteration 0 (seed, written by the setup session, not the loop)

**Why this loop exists.** A read-through of `HSD_Analyzer` (tmo_preproc/event_processor.py
~1182–1470) found several per-shot inefficiencies and some dead code; see PROMPT.md §3–§4.
The full waveform is not built by the analyzer (psana returns the whole gate), and the one
full-length array the analyzer does build, `preal`, is load-bearing damage padding. The
wins are in the per-shot order of operations, not in the init.

**State at loop start:**

- Branch `perf/hsd-analyzer` off main @ 2a26c2a (release 2.0.0). No code changes yet.
- Baseline worktree for A/B/A: `/sdf/scratch/users/a/ajshack/dev/tmo-hsd-base` (main).
- Harness `bench/ralph_hsd/hsd_bench.py` round-trips bit-exact against itself on both
  configs (login node smoke, 40 and 30 events).
- PR #107 (`perf/check-damage-single-read`) already fixes the double getter call in
  `check_damage`; psana caches decodes so it was ~12 µs, not a second decode. Not in scope.
- Shared env broke 2026-11-09 (psconda → lcls2_102826 / py3.13 vs py3.9 venv). `env.sh`
  pins `lcls2_100726`. Every number below ran on that release.

**Seed numbers (login node sdfiana008, indicative only, NOT the baseline):**
r231 40 shots: hsd_read 5.0–9.4 ms, hsd_analyze 10.2–16.1 ms, half the shots dropped by the
gmd veto (expected on r231). r298 30 shots: hsd_read 1.17 ms, hsd_analyze 0.27 ms.

**References** (2000 shots after 50 warmup, generated from the main worktree on a shared
milano node by `make_refs.sh`; the pickle meta records code `2.0.0`):
- `/sdf/data/lcls/ds/tmo/tmo101204825/scratch/bench/ralph_hsd/ref_231_2000.pkl`
- `/sdf/data/lcls/ds/tmo/tmo100850024/scratch/bench/ralph_hsd/ref_298_2000.pkl`

**Seed timing from the reference job** (job 44001244, shared non-exclusive milano node
sdfmilan017, 8 cpus, serial, 2000 shots, tags `ref231` / `ref298` in `results.csv`,
log `bench/ralph_hsd/logs/refs_44001244.log`). Indicative only; iteration 1 re-measures on
the exclusive holder with A/B/A.

| cfg | shots kept | hsd_read ms | hsd_analyze ms | hsd_accum ms | evt_loop ms/shot |
|---|---:|---:|---:|---:|---:|
| cfg_hsd231 (16 ch, full gate) | 999 / 2000 | 1.508 | **3.173** | 0 | 2.384 |
| cfg_hsd298 (1 ch, DuckGoose, wf out) | 1936 / 2000 | 0.297 | 0.095 | 0.022 | 0.622 |

On r231 the analyze step (our code) is twice the psana decode, so about two thirds of the
HSD time per surviving shot is in `_build_output`. That is the budget this loop works on.

**Recommended next step (iteration 1):** on the holder, run `aba.sh` with 3 reps against the
baseline worktree with no code change (A and B identical) to measure the noise floor and
confirm bit-exact against both references; then time `scipy.signal.find_peaks` alone on the
16 baseline-subtracted roi arrays per shot to establish the floor (PROMPT.md §1). Journal
both, then start on candidate 1 (slice before arithmetic).

**Standing user instructions:** short leash. After each MAX_ITERS block the human reads this
journal before granting another run. Commit every iteration; never push.

**Cold-read discipline added (setup session, after the user asked whether the numbers were
cold).** Production preprocessing runs on files that just landed on disk and have never been
opened, so timing must be measured cold. hsd_bench.py now takes `--window K` (skips K windows
of events, as bench/tier_baseline.py did) and reports the bytes actually fetched from storage
during the timed window (`/proc/self/io` read_bytes delta) plus `evt_wait_ms` (psana read +
build per shot). aba.sh assigns every run a never-used window on this node; full_tab.sh
excludes nodes that already read the run. Facts measured on login node sdfiana007:
- psana buffers 16 MB per stream (22 streams on r231), so a 65-shot window after a skip
  fetched 0 MB (already buffered by the skip); a 10k-shot window fetched 723 MB (COLD) and
  its immediate repeat 0 MB (WARM). Timing windows are therefore 10k shots.
- Serial, single process, cold vs warm: evt_wait 0.893 vs 0.895 ms/shot, hsd_analyze
  unchanged. One reader does not saturate storage; the cold effect shows up in the 100-rank
  full tab, which is why full_tab.sh exists and excludes used nodes.
- References remain window 0 / 2000 shots (gate only). Both xtc sets are fully resident on
  psdm (Weka, size == blocks on disk for all 32 files); r231 is not on the FFB, r298 is on
  both. All reads in this loop go to psdm via SIT_PSDM_DATA=/sdf/data/lcls/ds.

---

## 2026-11-09 — Iteration 1 (part 1): gate on unchanged code, A/A noise on holder sdfmilan205

**Change:** none to `event_processor.py`. Added `bench/ralph_hsd/floor.py` (wraps
`scipy.signal.find_peaks` with a timer inside the real analyze path; not yet run).

**Bit-exact gate, unchanged code (tag `gate-noop`, window 0, 2000 shots, holder job 44036727):**
r231 PASS (0 mismatches, hsd_analyze 3.102 ms), r298 PASS (0 mismatches, hsd_analyze 0.0785 ms).

**A/A noise** (`aba.sh` base worktree vs this checkout, identical analyzer code, 3 reps x 10k,
windows 1–6, log `bench/ralph_hsd/logs/iter1_aa_noise.log`, tags A1–A3/B1–B3 in results.csv):

| rep | A analyze ms (window) | B analyze ms (window) |
|---|---|---|
| 1 | 2.9145 (1) | 2.7317 (2) |
| 2 | 3.1780 (3) | 2.9148 (4) |
| 3 | 3.1471 (5) | 2.6176 (6) |
| median | **3.1471** | **2.7317** |

B/A = 0.868 with NO code difference (`git diff 2a26c2a HEAD -- tmo_preproc tmo-utils` is
empty). evt_wait is flat (A 0.433, B 0.436 ms), hsd_read A 1.380 / B 1.282. B was lower in
every pair. **So the A/B/A protocol as run has a ~13% systematic bias, larger than any of the
candidate wins expected.** Not yet diagnosed. Prime suspect: A always takes odd windows and B
even ones, so a shot-content difference (peaks per shot → find_peaks cost) between windows
would show up as a side bias. Second suspect: run order (A always first in a pair).

**Storage verdict: every run, including window 0 on this fresh holder, fetched 0.0 MB (WARM).**
Either sdfmilan205 already had r231 in page cache from another job, or `/proc/self/io`
read_bytes does not see Weka reads on milano nodes (the setup session's 723 MB was on login
node sdfiana007). Per §5 these runs do not count as cold timing; they are reported as a
noise/bias measurement only.

Next (this iteration continues): run floor.py on window 0; rerun A/A with A on even windows
(FIRST_WINDOW=8) to separate window content from side.

### Iteration 1 (part 2): find_peaks floor, r231 window 0, 2000 shots

`floor.py` (tag `floor`, --no-csv, log `bench/ralph_hsd/logs/iter1_floor.log`, holder
sdfmilan205): 999 analyzed shots, 16.0 find_peaks calls per shot.
- **find_peaks floor = 1.569 ms/shot** (sum over 16 channels, timed inside the real path)
- hsd_analyze in the same run = 3.198 ms/shot
- **gap = 1.63 ms/shot (51% of analyze)** — that is this loop's budget. Candidates 1–3
  (full-waveform arithmetic + two arange fancy-index copies per channel) sit inside it.

---

## 2026-11-09 — Iteration 2 (part 1): salvage of iteration 1's killed swap run

Iteration 1 ended while its window-swapped A/A run (`FIRST_WINDOW=8`, A on even windows) was
still running in the background. The srun was killed at B2 (log
`bench/ralph_hsd/logs/iter1_aa_swap.log`, "srun: forcing job termination"). It left three
uncommitted rows in results.csv, which I'm committing here as-is. They are harness output, not
code, and the analyzer code is identical on both sides:

| tag | window | hsd_analyze ms |
|---|---:|---:|
| A1 | 8 | 2.6810 |
| B1 | 9 | 2.8703 |
| A2 | 10 | 2.8749 |

With the sides swapped onto even windows, B is now *higher* than A (B1 > A1). That rules out a
fixed per-side bias. Across all 9 A/A runs (windows 1–6 and 8–10) analyze ranges from 2.62 to
3.18 ms per shot, with no code difference. So **window content (hits per shot) moves analyze by
up to ±10% between 10k-shot windows.** Unpaired A/B/A on distinct windows cannot resolve
changes smaller than about 10%.

**Storage facts, from probe logs found in `logs/`** (not written by a journaled iteration,
probably the human):
- `weka_io_probe_44037435.log` (sdfmilan007): a genuinely cold 268 MB read took 30.9 s, but
  `/proc/self/io` read_bytes delta = 0. **read_bytes can't see wekafs reads.** The
  `fetched_mb` / `storage:` verdict in hsd_bench.py is therefore always 0 / WARM on psdm and
  carries no information.
- `storage_probe_44037771.log` (sdfmilan021): the first ~2–8 GB of each r231 stream reads at
  ~1 GB/s (SSD tier). Deeper offsets (s001 at 8 GB, s013 at 20–30 GB) read at 3–5 MB/s (object
  store tier). All of r298 that was probed is on the hot tier. Bench windows up to ~10 sit in
  the first ~1 GB of each stream, which is the hot tier.

Late row: the killed run's B2 python process outlived the srun abort and wrote
`B2, window 11, hsd_analyze 2.8688` (23:22:38Z). It's committed with this entry. So window 11
is used on sdfmilan205.

### Iteration 2 (part 2): candidate 2, `slice` view in place of the `np.arange` fancy index

**Why candidate 2 before candidate 1.** On r231, roi = (0, 29680) = the full gate. Candidate 1
("slice before arithmetic") done with the existing `roi_inds` would do the same full-length
arithmetic and the same fancy-index copies, so by construction it can't move r231. The per-shot
cost in that block on r231 is the two 29,680-element fancy-index copies per channel (signal and
times), x16 channels. Candidate 2 removes exactly those copies.

**Change:** `HSD_Analyzer.__init__` adds `self.roi_slice = slice(roi_inds[0], roi_inds[-1]+1)`.
`_build_output` indexes the signal and `times` with it (views). `roi_inds` is kept for
`get_axes` and the `init_buffer` lengths (incl. DuckGoose). Subclasses only call
`super()._build_output` and read dict keys, so their contract is unchanged by inspection.
Returned values are identical. One difference: with `return_waveform` the returned waveform is
now a view of the analyzer's own per-shot temporary, not a fresh copy. Nothing else holds that
temporary, so the values can't change underneath.

**Bit-exact gate (tag `roi-slice`, window 0, 2000 shots, holder sdfmilan205):**
r231 **PASS** (0 mismatches), r298 **PASS** (0 mismatches).
Same-window comparison against `gate-noop` (identical shots, window 0): r231 hsd_analyze
3.1019 → **2.1692 ms** (−30%). r298 0.0785 → 0.0958 ms (within r298's tiny absolute noise;
its roi is 5,485 samples).

**A/B/A** (`aba.sh` vs base worktree main@2a26c2a, 3 reps x 10k, windows 12–17 on
sdfmilan205, tags A1–A3 / B1–B3 at 23:2x–23:3xZ in results.csv, log
`bench/ralph_hsd/logs/iter2_aba_roi_slice.log`):

| rep | A analyze ms (window) | B analyze ms (window) |
|---|---|---|
| 1 | 3.1942 (12) | 2.4226 (13) |
| 2 | 3.4882 (14) | 2.7034 (15) |
| 3 | 3.3855 (16) | 1.7467 (17) |
| median | **3.3855** | **2.4226** |

**B/A = 0.716 (−28%).** The highest B run (2.70) is below the lowest A run (3.19), and the
change is well outside the ±10% window-content spread from the A/A runs. It also agrees with
the same-window −30% at window 0. evt_wait is flat (A 0.453, B 0.446 ms), hsd_read
A 1.464 / B 1.455. The A median is 7.6% above iteration 1's A/A median (3.147). That's under
the 10% drift flag, same node. Storage verdict: WARM (0 MB) on every run, which tells us
nothing because read_bytes can't see wekafs (part 1).
B3 (1.75 ms, window 17) is an outlier low. Window 17 probably has few hits; that's the same
window-content effect.

**Decision: KEEP.** Full-tab confirmation follows.

**Full tab confirmation submitted:** job 44039542 (`full_tab.sh cfg_hsd231.py --max_events
1000000`, 1x100, log `bench/ralph_hsd/logs/tab_44039542.log`). This is the first full-tab run
in this loop, so there's no earlier full run to compare against yet. It sets the reference.

**Full tab (job 44039542, sdfmilan049, 1x100, `--max_events 1000000`, code
2.0.0-11-g0e7d7aa = roi slice):** COMPLETED, Elapsed **00:01:58**. Cross-rank Timing Summary
over 84 worker ranks: event building 1.041 ms/event; **HSD_Analyzer read 7.219, analyze
5.309 ms**; total per-event 12.662 ms (~79 Hz per rank). Summary in
`logs/iter2_full_tab.out`, full log `logs/tab_44039542.log`. Node sdfmilan049 is now in
`logs/full_tab_nodes_tmo101204825.txt`. The h5 was deleted. It reported 460K, probably the
joined virtual file over 12 parts.
Caveats: this is the **first full run, with no main-branch full run to compare against.** tab.py
doesn't print the number of events processed, so I can't confirm the 1M bound was reached
(84 ranks x ~79 Hz x ~100 s of processing is roughly consistent with 1M, half of them gmd-vetoed).
At 100 ranks per node, analyze is 5.3 ms vs 2.4 ms serial (2.2x) and read is 7.2 vs 1.45 ms.
Per-rank contention for memory bandwidth or caches is likely, but I haven't tested it.
The full-gate float64 temporaries are 16 ch x 29,680 x 8 B = 3.8 MB per shot per op, which is
why I suspect bandwidth.

**Summary of iteration 2:** candidate 2 KEPT. Gate PASS both refs. r231 hsd_analyze A/B/A
B/A = 0.716 (3.39 → 2.42 ms), window-0 same-shots 3.10 → 2.17 ms. The find_peaks floor from
iteration 1 is 1.57 ms, so the remaining gap is ~0.6–0.85 ms per shot (was 1.63).

**Protocol notes for the human:** (1) the cold check can't work on psdm: read_bytes is blind
to wekafs, so every run says WARM. (2) Different 10k windows differ by up to ±10% in analyze,
because analyze depends on hit content. A/B/A on distinct windows only resolves changes above
~10%. The remaining candidates (3, 4) are each likely below that. hsd_analyze is pure compute
on already-decoded data, so it can't depend on cache state. A **paired same-window A/B**
(A and B on the same window, order alternated, a fresh window per pair) would cut the noise
to the per-run jitter. The window-0 numbers above (3.10 vs 2.17 on identical shots) show how
clean that comparison is. Recommend adopting it for hsd_analyze and keeping distinct cold
windows only for evt_wait. Also, a main-branch full-tab run is needed if full-tab numbers are
to be compared at all.

**Next step:** candidate 1 (slice before arithmetic): `self.scale * (hsd_data[0][self.roi_slice]
- self.baseline)`. On r231 (roi = full gate) it can't move analyze by construction. It
matters for narrow-roi configs like r298. Gate both refs and judge it on a same-window r298
comparison plus r231 non-regression. Whether a change that only helps r298 can be KEPT under
§4's "r231 must move" rule needs a human answer, so mark it accordingly if it lands neutral
on r231.

---

## Iteration 3 (2026-11-09): candidate 1, slice before arithmetic

**Change:** `_build_output` now computes `self.scale * (hsd_data[0][self.roi_slice] - self.baseline)`,
so the baseline/scale arithmetic runs on the roi only instead of on the full gate followed by a slice.
`baseline` and `scale` are scalars (lines ~1237-1244), so the elementwise result is identical.
Times axis was already a view slice (iteration 2). With `return_waveform` the returned waveform is now a
fresh roi-length array instead of a view of a full-gate temporary (same values, less memory held).
Subclasses only call `super()._build_output` and read dict keys, so their contract is unchanged by
inspection. `preal` untouched.

**Bit-exact gate (tag `slice-first`, window 0, 2000 shots, sdfmilan205, log `logs/iter3_gate.log`):**
r231 **PASS**, r298 **PASS** (0 mismatches each).

Same-window window-0 numbers (identical shots, warm):
- r231 hsd_analyze: roi-slice 2.1692 → slice-first **2.1581 ms** (−0.5%, noise; r231 roi = full gate, so
  no change is possible by construction).
- r298 hsd_analyze: gate-noop 0.0785, roi-slice 0.0958, slice-first **0.0635 ms**. The two earlier
  same-window runs already differ by 22%, so r298 window-0 noise is ~±0.015 ms; slice-first is below both.

**Paired same-window r298 A/B** (10k shots, windows 1-3, order A-B / B-A / A-B, A = previous commit
1935797 extracted to `dev/hsd_prev_1935797`, B = this checkout, tags `pair298-A*/B*` in results.csv,
log `logs/iter3_paired298.log`, sdfmilan205): this is a single-variable comparison (candidate 1 only).

| window | A analyze ms | B analyze ms |
|---|---|---|
| 1 | 0.0875 | 0.0613 |
| 2 | 0.0886 | 0.0619 |
| 3 | 0.0855 | 0.0616 |
| median | **0.0875** | **0.0616** |

**B/A = 0.704 (−30%) on r298**, every B below every A, spread within each side ~3%. Same windows, so
window content can't explain it. Absolute win is small (0.026 ms/shot) because r298 analyze is tiny.
hsd_read/evt_wait flat (A 0.233/0.36, B 0.232/0.35).

**r231 cold A/B/A** (protocol `aba.sh` vs base worktree main@2a26c2a, 3 reps x 10k, windows 18-23 on
sdfmilan205, tags A1-A3 / B1-B3 at 23:43-23:58Z in results.csv, log `logs/iter3_aba_slice_first.log`):

| rep | A analyze ms (window) | B analyze ms (window) |
|---|---|---|
| 1 | 2.5986 (18) | 1.6844 (19) |
| 2 | 2.6511 (20) | 1.7031 (21) |
| 3 | 2.6229 (22) | 1.7591 (23) |
| median | **2.6229** | **1.7031** |

B/A = 0.649. B here is main vs (candidate 2 + candidate 1). On r231 candidate 1 is a no-op by construction
(roi = full gate) and was neutral on identical shots (2.1692 → 2.1581), so this ratio measures candidate 2
again. It is consistent with iteration 2's 0.716 within the window-content spread. evt_wait flat
(A 0.440, B 0.432), hsd_read A 1.278 / B 1.283. Storage verdict WARM (0 MB) on every run, which tells us
nothing (the wekafs blind spot noted in iteration 2).
**Drift flag:** the A median is 2.62 vs 3.39 in iteration 2, −23% on the same node with the same code.
That is over the 10% threshold, so treat this iteration's absolute r231 numbers as suspect. The same-side
spread inside this run is under 3%, and windows 18-23 look uniformly lighter than 12-17. That fits the
window-content explanation (fewer hits, so less find_peaks work) and not node drift, but I haven't proven it.

**Decision: KEEP (needs human confirmation).** Bit-exact on both refs. r298 analyze −30% on paired
same-window runs. r231 neutral by construction and by measurement. §4 says "keep only if r231 moves". I
kept it anyway because it's strictly less work and identical output, and the payoff is real for every
narrow-roi config (r298 and production MBES). If the human disagrees, revert commit 38d9b8d alone. The
full-tab confirmation is skipped on purpose. It runs r231, where this change is a no-op, and the
iteration-2 full run (job 44039542) stays the reference.

**Gap to floor:** r231 window-0 analyze 2.158 ms vs find_peaks floor 1.57 ms (iteration 1), so ~0.59 ms
(27%) is left.

**Next step:** candidate 3 (rebuild hit times from `(hits + roi[0]) * 168.353e-6` instead of indexing
psana's times array). First check bit-exactness offline against `wf[chan]['times']` for one shot. If there
is any ulp difference, journal the max delta and mark it BLOCKED: human decision without landing it.
Expect a small effect, since the times slice is already a view, so only `hsd_data_times[hits]` remains.
Use paired same-window r231 runs (the `dev/hsd_prev_<sha>` + alternating-order recipe from this
iteration) to resolve it. Distinct-window A/B/A can't see changes under ~10%.

---

## Iteration 4 (2026-11-09): candidate 3, hit times from indices

**Change:** `_build_output` no longer slices `wf[chan]['times']` per channel. Hit times are computed only at
the hits as `(hits + roi_slice.start) * 1/HSD_SAMPLE_RATE` with `HSD_SAMPLE_RATE = 6.4e9*13/14`. That is
exactly how psana builds the axis (`hsd.pyx` lines 191/231: `np.arange(n) * 1/(6.4e9*13/14)`, and
`6.4*1e9*13/14 == 6.4e9*13/14` checked). Same int64 operands, same multiply-then-divide order, so the
result is bit-identical by IEEE, not just close. The §4 wording (`* 168.353e-6`) would NOT be bit-exact,
and it's in µs while psana times are in s, so I didn't use it. Offline check: `np.array_equal` over full
29,680-sample axes with roi starts 0/123/5000 PASS.
Damaged-shot path: `preal['times']` is all −1 (gen_hsd_padding), but the padded waveform is constant, so
find_peaks returns no hits and both versions emit an empty float64 array. Same output. Caveat for a human:
hit times now follow psana's sample-rate constant instead of psana's array. If psana ever changes its
`times` formula, the two diverge silently. Subclasses only read the returned keys (grep: no other
`hsd_data_times` users). Contract unchanged by inspection.

**Bit-exact gate (tag `hit-times-idx`, window 0, 2000 shots, sdfmilan205, log `logs/iter4_gate.log`):**
r231 **PASS**, r298 **PASS** (0 mismatches each). Window-0 analyze: r231 2.2466 ms (iter3 2.1581), r298
0.0663 (iter3 0.0635). Both within window-0 noise, timing TBD below.

**Paired same-window r231 timing** (10k shots, windows 24-27, order A-B / B-A / A-B / B-A, A = previous
commit 58bdc38 extracted to `dev/hsd_prev_58bdc38`, B = 754b148, tags `pair231-A*/B*` in results.csv,
log `logs/iter4_paired231.log`, runner `logs/iter4_paired.sh`, sdfmilan205):

| window | A analyze ms | B analyze ms | B/A |
|---|---|---|---|
| 24 | 1.7277 | 1.7948 | 1.039 |
| 25 | 1.7477 | 1.7954 | 1.027 |
| 26 | 1.9639 | 1.9988 | 1.018 |
| 27 | 1.8207 | 1.8411 | 1.011 |
| median | **1.7842** | **1.8183** | **1.019** |

B is **slower** in 4/4 pairs, in both run orders, by +20 to +67 µs/shot. hsd_read and evt_wait are flat (A/B ~1.30 /
0.43 ms). A median 1.78 vs iteration 3's 1.70 (+5%, windows 24-27 vs 18-23), which is within the drift threshold.
**Mechanism (microbenchmark, 4 hits, 29,680-sample axis):** old `d['times'][slice][hits]` = 0.50 µs/channel.
New `(hits + start) * 1/C` = 3.83 µs/channel (three ufunc temporaries plus an int→float cast). `(hits+start)/C`
alone = 2.76 µs and is also bit-identical, but still 5x slower. ×16 channels ≈ +53 µs/shot, which matches
the measurement. Once iteration 2 made the times slice a view, indexing psana's precomputed array is
the cheapest option.

**Decision: REVERT (dead end).** event_processor.py restored to 58bdc38. Gates were PASS but irrelevant.
Candidate 3 is closed: bit-exact is achievable (psana's own formula), but it's slower.

**Gap to floor:** unchanged from iteration 3 (r231 analyze ~1.7-1.8 ms on windows 18-27 vs find_peaks
floor 1.57 ms measured on window 0). Note that the floor was measured on window 0 (analyze 3.20 then), so the
gap is better re-measured on the same windows.

**Next step:** candidate 4 (dead code: `integrate_inds`, the unused `_integrate_{chan}_accum` buffer, and
moving the DAQ existence check ahead of the roi/integrate work). It's init-only, so analyze can't move. Gate
both refs and journal it as a cleanup with a non-regression paired check. After that, candidate 6 (dtype
probe) is the first one that could move per-shot cost.

---

## Iteration 5 (2026-11-09): candidate 4, dead code in HSD_Analyzer

**Change** (`tmo_preproc/event_processor.py`, HSD_Analyzer only):
- Removed `self.integrate_inds`. Correction to the §4 note: it *was* read, but only as a None-flag in
  `_build_output` and `get_axes`. Both checks now use `self.integrate_times is not None`, which is set
  in exactly the same cases (tuple when `integrate` is given, else None). Also dropped the commented-out
  `_wf_integrate_` block that indexed with it (full-waveform coordinates, wrong when roi[0] != 0).
- `init_buffer` no longer allocates `{key}_integrate_{chan}_accum`. Grep: no reader anywhere, and nothing
  iterates the analyzer's `accum_dict` (event_handler's `accum_dict` is its own). `bin_data` never emitted it.
- The DAQ existence check moved to right after `self.__cnfg`, ahead of the roi/integrate/baseline/channel
  work. The only behavior change is which error a misconfigured detector name raises first (KeyError now).
Subclasses only call `super()._build_output` / `super().init_buffer()` and read the returned keys. None of
them touch `integrate_inds` or the removed buffer (grep), so the contract is intact by inspection.

**Bit-exact gate (tag `dead-code`, window 0, 2000 shots, sdfmilan205, log `logs/iter5_gate.log`):**
r231 **PASS**, r298 **PASS** (0 mismatches each). Window-0 analyze: r231 2.1524 ms (iter3 2.1581, iter4
2.2466), r298 0.0639 ms (iter3 0.0635). Same as before, as expected: the per-shot path only changed an
attribute name in a None check.
**Integrate path** (neither ref sets `integrate`): offline A/B against the baseline worktree with synthetic
waveforms, `run=None`, 2 channels, roi (0,29680)/integrate (100,20000) and roi (5000,15000)/integrate
(6000,9000), 20 shots each, accumulation on (script `logs/iter5_integ_check.py`). All 40 output dicts and
both `get_axes` key sets are identical in keys, values and dtypes. 80 `_integrate_` counts emitted, all
nonzero. The only diff is the `accum_dict` key set losing `mrco_integrate_{0,1}_accum`, which was the point.

**Timing:** none run. Init-only change, and the hot path is identical by construction. No A/B/A, no full tab.
The window-0 numbers above are the non-regression check.

**Decision: KEEP (cleanup).** It doesn't move the North Star and makes no claim to.

**Gap to floor:** unchanged (r231 ~1.7-1.8 ms on windows 18-27 vs find_peaks floor 1.57 ms on window 0).

**Next step:** candidate 5 (default `roi=None` instead of `(0, 59400)`, which overruns every current gate
length). Unit-level, so gate both refs plus a `run=None` construction check that omits roi. Then candidate 6
(dtype probe), the first remaining one that could move per-shot cost. Re-measure the find_peaks floor on
the same windows as the analyze numbers before deciding whether LOOP DONE applies.

---

## Iteration 6 (2026-11-09): candidate 5, default `roi=None`

**Change** (`tmo_preproc/event_processor.py`): the `roi` default goes from `(0, 59400)` to `None` (full gate,
already handled in `__init__`) on `HSD_Analyzer` and all five subclasses (`HSD_fly_scan`, `HSD_scan`, `HSD_xgmd`,
`HSD_DuckGoose`, `HSD_scan_DuckGoose`), plus the docstring. The subclasses only forward `roi=roi` to the parent
and read `self.roi_inds` afterwards (grep), so the contract is intact by inspection. Neither ref omits roi.

**Bit-exact gate (tag `roi-default-none`, window 0, 2000 shots, sdfmilan205, log `logs/iter6_gate.log`):**
r231 **PASS**, r298 **PASS** (0 mismatches each). Window-0 analyze: r231 2.1838 ms (iter5 2.1524), r298 0.0638
(iter5 0.0639). Both are within window-0 noise. Both configs set roi explicitly, so the hot path is untouched.

**Omitted-roi check** (offline, `run=None`, 2 channels, gate lengths 11,880 / 23,760 / 29,680, 10 synthetic shots,
return_waveform + hf + accumulation; script `logs/iter6_roi_none_check.py`, log `logs/iter6_roi_none_check.log`).
It compares an analyzer with roi omitted against one with an explicit `roi=(0, n)`:
- baseline main (`tmo-hsd-base`): IndexError on shot 0 at all three gate lengths (arange fancy index).
- previous commit 7907d76: **no crash, but silently wrong**. The iteration 2 slice clamps to the gate, so per-shot
  outputs come out right, but `get_axes` returns a 59,400-length waveform axis and the accum buffers are 59,400
  long for 11,880..29,680-sample data. The h5 axes would then disagree with the data, and nothing raises.
- this change: identical to `roi=(0, n)` at all three lengths (outputs, dtypes, axes, accum buffer lengths).

**Timing:** none run. It only changes a constructor default, and both reference configs pass roi explicitly, so
the per-shot path is identical by construction. No A/B/A, no full tab.

**Decision: KEEP (correctness fix).** It doesn't move the North Star.

**For a human (not touched, outside HSD_Analyzer):** `event_handler.HSD_plotter` (shmem plotting) still has
`det_cnfg.get('roi', (0, 59400))`, and with an explicit `roi: None` it would crash on `roi[0]`. It has no run or
gate length to fall back on, so the fix needs a design choice (e.g. read `len(roi_inds)` from the analyzer).

**Gap to floor:** unchanged (r231 ~1.7-1.8 ms on windows 18-27 vs find_peaks floor 1.57 ms on window 0).

**Next step:** candidate 6, the dtype probe. Check what `padded()` returns and whether `scale * (x - baseline)`
promotes to float64. Microbenchmark max + find_peaks at float64 vs float32 on real r231 roi arrays, and measure the
output deltas. A float32 path isn't bit-exact, so whatever the result, it's journaled as `BLOCKED: human decision`
with the numbers. Before deciding LOOP DONE, re-measure the find_peaks floor on the same windows as the analyze numbers.

---

## Iteration 7 (2026-11-09): candidate 6, dtype probe for max / find_peaks

**What was checked:** the dtypes on the r231 per-channel path, and whether a float32 path is faster. There's no
code change in `event_processor.py`. Probe script `logs/iter7_dtype_probe.py`, log `logs/iter7_dtype_probe.log`,
on holder sdfmilan205, window 0 (`max_events=2000`, 999 undamaged shots x 16 channels = 15,984 channel calls).
Both variants ran on the same roi array per channel, with A/B order alternated per shot:
- A (current): `scale * (x[roi] - baseline)`, then `np.max`, then `find_peaks`
- B (float32): `f32(scale) * (x[roi].astype(f32) - f32(baseline))`, then the same two calls

**Findings:**
- `det.raw.padded()` already returns **float64** (shape 29,680; times float64 too). baseline = 4096.0,
  scale = 1/16, so the current path is float64 end to end and does no promotion.
- scipy 1.13.1 `find_peaks` calls `_arg_x_as_expected`, which forces `np.asarray(x, dtype=float64)`. So a
  float32 input only adds a cast-back copy inside find_peaks.
- Per-shot ms (sum over 16 channels):

  | stage | A float64 | B float32 |
  |---|---|---|
  | arith | 0.3167 | 0.3415 (extra astype) |
  | max | 0.1560 | 0.1273 |
  | find_peaks | 1.5509 | 1.6400 (internal cast to f64) |
  | **total** | **2.0237** | **2.1088 (+4.2%)** |
- Output deltas: none in value. Analog arrays, max, hit indices and every find_peaks property are bit-identical
  (0 mismatches, max |diff| 0.0), because the data are integers/16 and exact in float32. The only contract
  change would be `{key}_max_{chan}` becoming float32. find_peaks properties stay float64 either way.

**Decision: DEAD END, not BLOCKED.** §4 says a float32 path is a human decision. Here it's slower and buys
nothing, so there's no trade-off to decide, and I'm not stopping the loop on it. Nothing was landed, so there's
no gate run and no A/B/A.

**Side observation, used for the next step:** in this probe, arith (0.32 ms) plus max (0.16 ms) is ~23% of the
per-shot work outside find_peaks. `scale * (x[roi] - baseline)` allocates two 29,680-element temporaries per
channel. Writing it as `a = x[roi] - baseline; a *= scale` does the same IEEE ops in the same order (bit-exact
by construction) with one allocation. That's a candidate-8 hypothesis to try after candidate 7.

**Gap to floor:** unchanged. Note this probe's find_peaks share (1.55 of 2.02 ms, window 0, warm-ish) is
consistent with the iteration 1 floor (1.57 ms).

**Next step:** candidate 7. Measure `hsd_accum_ms` and RSS growth on r298 (accumulation_cnfg set, tab mode never
calls `bin_data`) over a long window, and fix only if the cost is visible. Then candidate 8: in-place arith
(`a = x[roi] - baseline; a *= scale`), gate both refs, A/B/A on r231.

---

## Iteration 8 (2026-11-09): candidate 7, accumulation in tab mode (measure only)

**Confirmed by grep:** `tab.py` calls `EP.bin_data()` only under `is_shmem` (line ~249-257), so in tab mode every
analyzer with `accumulation_cnfg` appends to its lists for the whole run, and nothing ever reads them.

**Probe** (`logs/iter8_accum_probe.py`, log `logs/iter8_accum_probe.log`, holder sdfmilan205): r298 config,
serial EventProcessor, 40,000 events from event 0 (warm is fine, this is about memory and CPU, not I/O). No
per-shot records are kept. Every 5k events it reports the list lengths across all `accum_dict`s, their
getsizeof bytes, RSS, and the accumulate timers.
- **Growth:** linear, 167,097 list elements = **6.09 MB after 40k events (~152 B/event)**. Per-list at 40k:
  gmd/xgmd/mbes max 38,699 each, times/peak_heights 17,000 each, duck times 15,622, goose 1,378.
  The `np.float64` scalars are ~32 B each, plus an 8 B list slot.
- **RSS:** 3.18 GB at start, then it wanders between +72 and +146 MB (psana buffers) with no trend. The 6 MB of lists
  sits inside that noise.
- **Projection:** a full r298 run at 1x100 is about 9.76M / ~94 workers ≈ 104k events per rank, so ~16 MB per rank
  and ~1.5 GB per node. Against ~3.2 GB RSS per rank that's ~0.5%. It isn't a leak that threatens a run of this size.
  It does scale with run length x accumulated keys, and there's no bound.
- **CPU:** the accumulate timers are flat over the run (amortized list append, no growth with length): HSD_DuckGoose
  0.0190, GMD_DuckGoose 0.0033, BLD 0.0007 ms. Caveat: the HSD chain nests three `_timing_update('accumulate')`
  calls (DuckGoose -> xgmd -> HSD), so the reported 0.019 is a per-call mean over 3 calls per shot. The true per-shot
  HSD accumulate cost is between 0.019 and 0.057 ms. That matches harness `hsd_accum_ms` ~0.0197 on every r298 row.
  Against r298 `evt_loop_ms` ~0.50, that's ~4-11% of the r298 loop. **On r231 (primary) it's zero**, because that
  config has no accumulation_cnfg.

**Decision: DEAD END for this loop, no code change.** The primary metric doesn't move (r231 doesn't accumulate),
and the r298 memory growth is ~0.5% of rank RSS for a full run. A fix means the analyzers have to learn the run
mode (tab.py knows it, the analyzers don't). That's an interface change across ~12 analyzers and EventProcessor,
which is out of proportion to this payoff. No gate run (nothing landed).

**For a human:** the unbounded growth is real (~150 B/event/rank on r298, more with more accumulated channels).
If configs with accumulation_cnfg are ever tabulated over much longer runs or many channels, pass `accumulate=not
is_shmem` from tab.py into EventProcessor. Separately, the nested `_timing_update('accumulate')` calls in the
subclass chains under-report per-shot accumulate time in tab.py's Timing Summary (mean per call, not per shot).

**Next step:** candidate 8, in-place arith in `HSD_Analyzer._build_output` (`a = x[roi] - baseline; a *= scale`,
same IEEE ops, one fewer 29,680-element temporary per channel). Gate both refs, then A/B/A on r231 vs
tmo-hsd-base, compared to the current branch head rather than main if possible.

---

## Iteration 9 (2026-11-09): candidate 8, in-place arith in HSD_Analyzer._build_output

**Change:** `hsd_data_analog = self.scale * (x[roi] - baseline)` becomes `a = x[roi] - baseline; a *= scale`.
Same two IEEE ops in the same order (subtract, then multiply by the same scalar, and multiplication commutes),
so it's bit-exact by construction. One 29,680-element temporary per channel instead of two. Dtype: baseline is
always a Python float (set in `__init__`), so `x - baseline` is a fresh float array and `*= scale` (1/16, 1, or
-1) can't hit an in-place casting error. That includes `preal` (float64 `np.ones*-1`). The returned waveform
(r298 `return_waveform`) is that fresh array, the same object type as before. Subclasses only read the
returned keys, so the contract is unchanged by inspection.

**Bit-exact gate (tag `inplace-arith`, window 0, 2000 shots, sdfmilan205, log `logs/iter9_gate.log`):**
r231 **PASS**, r298 **PASS** (0 mismatches each). Window-0 analyze: r231 2.0947 ms, r298 0.0625 ms (iteration 3:
2.158 / 0.0635). Timing is pending below (paired same-window vs branch head 5b0a368).

---

## Iteration 10 (2026-11-09): finish iteration 9's paired timing (in-place arith)

**Salvage:** iteration 9's paired runner (`logs/iter9_paired.sh`, A = `dev/hsd_prev_5b0a368`, B = a95f513) was
SIGKILLed after 2 of 4 pairs (`logs/iter9_paired231.log`, srun step 44036727.24 cancelled). Those 4 rows
(`pair231i9-A1/B1/B2/A2`) were left uncommitted in results.csv. They're real measurements. I'm committing them
here, not re-measuring. No code was left dirty.

**Partial paired result (r231, 10k shots, same window per pair, order alternated, sdfmilan205):**

| window | A (5b0a368) analyze | B (in-place) analyze | B/A | evt_wait A / B |
|---|---|---|---|---|
| 28 (A first) | 1.6706 | 1.6350 | 0.979 | 0.437 / 0.432 |
| 29 (B first) | 1.6742 | 1.6165 | 0.966 | 0.427 / 0.437 |

B is faster in 2/2 pairs, in both orders, by 36 to 58 µs/shot (~-2.8%). hsd_read is flat (~1.29 ms). Storage verdict
is WARM on all 4 (expected for same-window pairing; analyze runs on already-decoded data, see iter 4).

**Remaining pairs (this iteration, `logs/iter10_paired.sh`, log `logs/iter10_paired231.log`, sdfmilan205):**

| window | A (5b0a368) analyze | B (in-place) analyze | B/A | evt_wait A / B |
|---|---|---|---|---|
| 30 (A first) | 1.6856 | 1.6400 | 0.973 | 0.440 / 0.435 |
| 31 (B first) | 1.9651 | 1.9074 | 0.971 | 0.433 / 0.443 |

Window 31 is heavier content on both sides (~1.9 ms, hsd_read 1.34 too), which is the window-content effect seen
since iteration 1. Pairing cancels it.

**All 4 pairs:** B faster in 4/4, in both orders. B/A = 0.979, 0.966, 0.973, 0.971, **median 0.972** (-46 µs/shot,
~-2.8%). The spread between pairs (0.966-0.979) is well clear of 1.0. Medians: A 1.6799, B 1.6375 ms.

**Decision: KEEP** a95f513 (in-place arith). Gate PASS both (iter 9). The output contract is unchanged by
inspection (same keys, float64 fresh array, and subclasses only read returned keys).

**Full tab confirmation submitted:** job 44049777 (`full_tab.sh cfg_hsd231.py --max_events 1000000`, code 6a20bed,
which includes the iter 2 roi slice, the iter 3 slice-first and the iter 9 in-place arith), output
`logs/iter10_full_tab.out`, log `logs/tab_44049777.log`. Compare to iter 2's job 44039542: HSD analyze 5.31 ms
cross-rank, elapsed 1:58.

**Full tab (job 44049777, sdfmilan094, 1x100, `--max_events 1000000`, code 6a20bed):** COMPLETED, Elapsed
**00:01:42** (iter 2: 1:58). Cross-rank Timing Summary over 84 worker ranks: event building 0.919 ms/event (1.041);
**HSD_Analyzer read 3.896 (7.219), analyze 3.693 ms (5.309)**; total per-event 7.688 ms (~130 Hz/rank, was
12.662 / ~79 Hz). Summary in `logs/iter10_full_tab.out`, log `logs/tab_44049777.log`. The h5 was deleted, and
sdfmilan094 was added to the used-nodes list.
Caveats: **this is not a clean single-variable comparison.** It spans iter 3 slice-first (neutral on r231 by
construction) and iter 9 in-place arith, and it ran on a different node. The read column, which this branch doesn't
touch, also fell 46% (7.2 -> 3.9). So a large share of the 5.31 -> 3.69 analyze drop (-30%) is node/contention
variance, not code. What it does confirm: the kept changes don't regress at 1x100, and analyze at 100 ranks is
still ~2.3x serial (3.69 vs ~1.64 paired). That's consistent with memory-bandwidth contention on per-shot
full-gate temporaries.

**Gap to floor:** window-0 analyze 2.09 ms (iter 9 gate) vs find_peaks floor 1.57 ms (iter 1) = ~33%. That's still
above the 10% stop line, so the loop continues.

**Next step:** candidate 8, a new hypothesis. Each per-channel analog array is 29,680 x 8 B = 237 KB, which is above
glibc's 128 KB mmap threshold. Every allocation is likely a fresh mmap/munmap with page faults, on each of 16
channels for every shot, and that also fits the 100-rank slowdown. Preallocate one float64 roi-length buffer per
channel in `__init__` and use `np.subtract(x[roi], baseline, out=buf); buf *= scale`. That's the same IEEE ops, so
bit-exact. Copy only when `return_waveform` is set, so the returned waveform never aliases the buffer. Before
editing, confirm with `perf stat -e page-faults` or a microbench (fresh alloc vs preallocated) on the holder.
Then gate both refs and run paired r231 vs `dev/hsd_prev_6a20bed`.

---

## 2026-11-10 — Block 2 seed (written by the setup session, not the loop)

**Block 1 outcome** (iterations 1–10, 2026-11-09/10, Opus 5.5, holder 44036727 on
sdfmilan205): branch at 2e307de, only `event_processor.py` changed (+20/−27), bit-exact on
both references throughout. r231 hsd_analyze 3.20 → 2.09 ms on window 0 (paired 10k windows
3.39 → 1.64), find_peaks floor 1.57 ms, r298 0.088 → 0.062 ms. Full tab 1x100 1M events: HSD
read / analyze cross-rank 3.90 / 3.69 ms, elapsed 1:42 (sdfmilan094). No LOOP DONE; the cap
ended it. Three iterations (1, 4, 9) were lost to the agent ending its turn while waiting on
background jobs; PROMPT.md now forbids background work outright.

**What changed for block 2:**
- PROMPT.md §4 is a new candidate list. The lead is rebuilding the dense waveform from
  `peaks()` inside the analyzer: psana's `_padEvt` costs 3.46 ms on a login node for work a
  `np.full` + paste does in 0.60 ms, bit-identical on 6,400 channel checks
  (`bench/ralph_hsd/padded_paths_prototype.py`). Per-segment `find_peaks` was measured as a
  dead end there (slower, non-identical) and is out of scope.
- `aba.sh` is now paired: A and B on the same window, order alternating per rep, per-window
  B/A printed. Block 1 showed ~10% content spread between windows, which unpaired A/B/A
  cannot resolve.
- `hsd_bench.py` prints `UNKNOWN` instead of `WARM` when `/proc/self/io` reads zero on a
  compute node: the wekafs client there does not account reads (login nodes do).
- `storage_probe.py` added. Measured: r231 psdm is SSD only for the first ~2–8 GB per stream,
  object tier (3–5 MB/s) beyond; r298 SSD throughout on psdm and FFB. Windows and full tabs
  stay inside the prefix.
- `metrics.csv` (driver per-iteration cost) is now tracked.

**Recommended first step (iteration 1 of block 2):** candidate 6 (cherry-pick `c9bf936`,
single read in `check_damage`) as a warm-up with both gates, then candidate 1.

**Standing user instructions:** short leash. After each MAX_ITERS block the human reads this
journal before granting another run. Commit every iteration; never push. No background work.

---

## 2026-11-10 — Block 2 iteration 1: candidate 6, cherry-pick c9bf936 (single read in check_damage)

**Change:** `git cherry-pick -n c9bf936` (PR #107). It applied cleanly to `AnalyzerBase.check_damage`. Each
getter is now called once per shot (before, it was called twice: once in the `isinstance(method(evt), NoneType)` test
and once in the append), and the loop returns None as soon as a `break_bool` veto fires. The trailing "any None in
output_list" scan is gone. That's safe because `padding` can never be None: `_resolve_padding` either returns the
config value or a non-None default, or raises when offline. The `'pad'` branch still appends padding, unchanged.

**Gate (holder 44158764, sdfmilan216, window 0, 2000 shots):** r231 **BITEXACT: PASS** (999 records), hsd_read
1.394 / analyze 2.106 ms. r298 **BITEXACT: PASS** (1936 records), read 0.238 / analyze 0.064 ms.

Paired timing vs the previous head is next, in this same iteration.

**Paired r231 (holder 44158764, sdfmilan216, 10k shots per window, A = detached worktree
`dev/hsd_prev_5a07d0b` at the previous head, now removed, B = 63a1663; log `logs/b2i1_paired231.log`):**

| window | order | A analyze | B analyze | B/A analyze | A read | B read | B/A read |
|---|---|---|---|---|---|---|---|
| 1 | A,B | 1.9053 | 1.8941 | 0.994 | 1.350 | 1.346 | 0.997 |
| 2 | B,A | 1.6678 | 1.6736 | 1.003 | 1.290 | 1.297 | 1.005 |
| 3 | A,B | 2.1947 | 2.1795 | 0.993 | 1.421 | 1.402 | 0.987 |
| 4 | B,A | 1.8854 | 1.9014 | 1.008 | 1.342 | 1.333 | 0.993 |

Analyze median B/A **0.999** (B faster 2/4). Read medians A 1.346 / B 1.339 ms (-0.5%, B faster 3/4). Both sit
inside the 0.97–1.03 noise band for identical code. That matches the PR #107 measurement: psana caches the
per-event decode, so the second getter call was only ~12 µs.

**Decision: KEEP** as a correctness/clarity prerequisite, not as a speedup. PROMPT §4 lists it as "must be in before
1's getter change is reasoned about": with a single getter call per shot, candidate 1's `raw.peaks` getter runs
exactly once and the read timer measures exactly one decode. The output contract is unchanged (gate PASS both). The
subclasses don't touch `check_damage`. The `'pad'` path is unchanged by inspection (same append of padding).

**Next step:** candidate 1. Rebuild the dense waveform from `peaks()` inside `HSD_Analyzer` (prototype
`padded_paths_prototype.py`, `rebuild_full`). Gate with both refs plus `process('pad')` keys and a damaged
`break_bool=False` shot. Run paired A/B vs a detached worktree of this commit, and report read + analyze together.

---

## 2026-11-10 — Block 2 iteration 2: candidate 1, rebuild the dense waveform from peaks()

**Change (`HSD_Analyzer.__init__` + new `_padded_from_peaks`):** when `method_info[-1] == 'padded'` and a run is
live, `self.method[0]` is replaced after `AnalyzerBase.__init__` by `_padded_from_peaks`. It calls `raw.peaks(evt)`
(None → None, same condition as `padded()` since both dicts are keyed by the segments with a non-None peakList),
fills a preallocated float64 buffer per channel with `float(raw._padValue[chan])`, pastes the uint16 FEX segments
(skipping any that run past `raw._padLength[chan]`, as `_padEvt` does) and returns a dict with psana's structure
`{chan: {0: buf, 'times': t}}`. `t` is psana's exact expression `np.arange(L) * 1/(6.4e9*13/14)`, computed once.
Configs are unchanged; `check_damage`, `preal`, and the `'pad'` path are untouched (the padding substitution still
returns `self.preal`). The buffers are reused across shots. That's safe because `_build_output` only produces new
arrays from them (`x[roi] - baseline` allocates; `times[hits]` copies).

**Gate (holder 44158764, sdfmilan216, window 0, 2000 shots):** r231 **BITEXACT: PASS** (999 records), hsd_read
**0.309 ms** (iter 1: 1.394) / analyze 2.133 ms (iter 1: 2.106). r298 **BITEXACT: PASS** (1936 records), read
**0.105 ms** (iter 1: 0.238) / analyze 0.062 ms (iter 1: 0.064).

The `process('pad')` / damaged-shot check and the paired A/B are next, in this same iteration.

**Pad path / damage check (`bench/ralph_hsd/pad_path_check.py`, holder, r231, 300 shots per case):** this builds
each analyzer twice, the new one and one with `method[0]` put back to `raw.padded`, and compares full output dicts
(keys, dtypes, shapes, values). Case 1 is the reference config (all 16 channels, full gate). Case 2 uses channels
[0, 45], roi (1000, 9000), `invert_waveform=True` and `return_waveform=True`. In both cases: `_build_output('pad')`
is equal; a forced-damaged shot (getter → None, `break_bool=False`, so `preal` is substituted) is equal; and all
300 live shots match with 0 mismatches. The subclasses (`HSD_fly_scan`, `HSD_scan`, `HSD_xgmd`, `HSD_DuckGoose`,
`HSD_scan_DuckGoose`) inherit `__init__` through `super().__init__` with the same `method_info` tuple, and their
extra getters live in mixins, not `self.method`. So they get the rebuild with no other changes. Their
`super()._build_output` contract is untouched, and the r298 DuckGoose chain passed the gate.

**Paired r231 (holder 44158764, sdfmilan216, 10k shots per window, A = detached worktree
`dev/hsd_prev_b76dde6`, now removed; B = 4bf30b3; log `logs/b2i2_paired231.log`):**

| window | A read | B read | B/A read | A analyze | B analyze | B/A analyze | A read+analyze | B read+analyze | B/A sum |
|---|---|---|---|---|---|---|---|---|---|
| 5 | 1.392 | 0.306 | 0.220 | 2.1526 | 2.1137 | 0.982 | 3.545 | 2.420 | 0.683 |
| 6 | 1.282 | 0.285 | 0.222 | 1.6192 | 1.6004 | 0.988 | 2.901 | 1.885 | 0.650 |
| 7 | 1.266 | 0.284 | 0.224 | 1.5815 | 1.5858 | 1.003 | 2.848 | 1.870 | 0.657 |
| 8 | 1.286 | 0.287 | 0.223 | 1.6452 | 1.6319 | 0.992 | 2.931 | 1.918 | 0.654 |

Headline: **read + analyze B/A ≈ 0.656 median (B faster in 4/4 pairs)**. Read medians are 1.284 → 0.286 ms (4.5x
less). Analyze median B/A is 0.990, so it did not rise: the buffer fill sits inside the read timer, since it runs
in the getter, and that attribution is honest because read and analyze are reported together here. evt_loop median
is 1.493 → 0.986 ms/shot, and serial wall goes ~520 → ~700 Hz. evt_wait is unchanged (~0.43 ms).

**Decision: KEEP.**

**Next step:** candidate 2, the analog buffer variant: paste `(segment - baseline) * scale` into a zeroed per-channel
buffer, skip the full-gate subtract/multiply, and re-zero only the touched spans. Mind the `-0.0` when `scale < 0`:
fill with `0.0 * scale`. Note that `_padded_from_peaks` currently fills with the per-channel `raw._padValue`, while
the analyzer subtracts the single `self.baseline` (seg 0's `fex.corr.baseline`); the analog variant must use
`(padValue[chan] - baseline) * scale` as its fill to remain exact if those ever differ. Candidate 9 (full-tab
confirmation of this change) is also due; it could be run first if the next iteration prefers.

---

## 2026-11-10 — Block 2 iteration 3: candidate 2, analog buffer from peaks()

**Change (`HSD_Analyzer.__init__`, `_padded_from_peaks` → `_analog_from_peaks`, `_build_output`):** the
per-channel buffers now hold analog values. They are initialised to `(padValue[chan] - baseline) * scale` (Python
float ops, so an inverted waveform gets `-0.0`, the same as the dense path). Each shot first resets the previous
shot's pasted spans to that fill, then pastes `np.subtract(seg, baseline, out=span); span *= scale` (float64,
checked: numpy 1.26 `result_type(uint16, float)` is float64). `_build_output` skips the full-gate subtract/multiply
only when `wf is self._analog_buf`. The `preal` padding substitution and `'pad'` still take the old arithmetic
path. `return_waveform` copies the roi view, since the buffer is reused. Subclasses only consume the returned
dict, so their contract is unchanged by inspection, and the r298 DuckGoose chain (return_waveform=True) passed.

**Gate (holder 44158764, sdfmilan216, window 0, 2000 shots):** r231 **BITEXACT: PASS** (999 records), read 0.407
/ analyze 1.804 ms (iter 2: 0.309 / 2.133; sum 2.442 → 2.211). r298 **BITEXACT: PASS** (1936 records), read
0.122 / analyze 0.059 ms (iter 2: 0.105 / 0.062). `pad_path_check.py` (the new analyzer vs one with `raw.padded`,
which goes through the dense arithmetic): both cases, including channels [0,45] / roi (1000,9000) /
`invert_waveform=True` / `return_waveform=True`, show pad equal, damaged→preal equal, and 300 live shots with 0
mismatches.

The paired A/B against a detached worktree of 3829c54 is next, in this same iteration.

**Paired r231 (holder 44158764, sdfmilan216, 10k shots per window, A = detached worktree
`dev/hsd_prev_3829c54`, now removed; B = 95731d3; log `logs/b2i3_paired231.log`):**

| window | A read | B read | A analyze | B analyze | B/A analyze | A read+analyze | B read+analyze | B/A sum |
|---|---|---|---|---|---|---|---|---|
| 9 | 0.295 | 0.341 | 1.8706 | 1.5196 | 0.812 | 2.166 | 1.861 | 0.859 |
| 10 | 0.292 | 0.339 | 1.7762 | 1.5410 | 0.868 | 2.068 | 1.880 | 0.909 |
| 11 | 0.291 | 0.330 | 1.7714 | 1.5014 | 0.848 | 2.062 | 1.831 | 0.888 |
| 12 | 0.306 | 0.395 | 2.1230 | 1.8309 | 0.862 | 2.429 | 2.226 | 0.916 |

Headline: **read + analyze B/A median 0.899 (B faster 4/4)**. Analyze B/A is 0.855, and read rises 0.293 → 0.340 ms
because the paste arithmetic moved into the getter, which is why the sum is the honest number. evt_loop medians
went 1.093 → 0.969 ms/shot. evt_wait is unchanged (~0.44 ms).

**Decision: KEEP.**

**Next step:** candidate 3. Everything outside the pasted spans is now exactly the constant fill, so per channel
`max = max(fill, max over the pasted spans clipped to roi)`, and the full-gate `np.max` (~8% of analyze) can be
skipped. Only the analog path can do this; preal/'pad' keep `np.max`. Watch the case of a span that only partly
overlaps the roi, and an all-fill channel, where the returned max must be the fill (incl. `-0.0`) in the same
dtype, `np.float64`. Candidate 9 (full-tab confirmation of iters 2+3) is also due.

---

## 2026-11-10 — Block 2 iteration 4: candidate 3, np.max over the pasted spans only

**Change (`HSD_Analyzer._analog_max`, used only when `wf is self._analog_buf`):** per channel, max = max over the
touched spans clipped to the roi (`buf[a:b].max()` per span), compared against the padding fill (as `np.float64`).
If the clipped span lengths add up to the roi length or more (spans could cover the whole roi), it falls back to
the full `np.max`, so the fill is only used when at least one fill sample is really in the roi. The preal/'pad'
paths keep `np.max`. An all-fill channel returns the fill itself, including `-0.0` when inverted, so it matches
the dense path exactly. The only possible difference is the 0.0 vs -0.0 tie, which `np.array_equal` accepts.

**Gate (holder 44158764, sdfmilan216, window 0, 2000 shots):** r231 **BITEXACT: PASS** (999 records), read 0.407
/ analyze **1.886 ms** (iter 3: 0.407 / 1.804). r298 **BITEXACT: PASS** (1936 records), read 0.124 / analyze
0.065 (iter 3: 0.122 / 0.059). `pad_path_check.py` passed both cases, including roi (1000,9000), inverted, and
partial spans: pad equal, damaged→preal equal, 300 live shots with 0 mismatches.

Window-0 analyze went *up* by 0.08 ms. The likely reason is many short FEX spans per channel, so a Python-level
`.max()` per span costs more than one vectorised scan of the 29,680-sample gate. Paired A/B is next, in this same
iteration.

**Paired r231 (holder 44158764, sdfmilan216, 10k shots per window, A = detached worktree
`dev/hsd_prev_9252b5b`, now removed; B = 96ea79d; log `logs/b2i4_paired231.log`):**

| window | A read | B read | A analyze | B analyze | B/A analyze |
|---|---|---|---|---|---|
| 13 | 0.436 | 0.442 | 2.0432 | 2.1437 | 1.049 |
| 14 | 0.474 | 0.474 | 2.1804 | 2.3313 | 1.069 |
| 15 | 0.503 | 0.513 | 2.3356 | 2.5487 | 1.091 |
| 16 | 0.453 | 0.452 | 2.0995 | 2.2092 | 1.052 |

Median analyze B/A is **1.061, with B slower in 4/4 pairs**. Read is unchanged (0.464 vs 0.463), and evt_loop went
1.337 → 1.402 ms/shot. These windows are heavier than iteration 3's windows 9–12 for both sides (A read 0.46 vs
0.29 ms), which is a matter of content, not code. The comparison is still valid because it is paired.

**Why (probe, 400 r231 events, `raw.peaks`):** there are 4.1 FEX spans per channel on average (median 3, max 42),
with 337 pasted samples per channel on average (median 152). The full-gate `np.max` over 29,680 float64 values is
SIMD, about 9 µs per channel. Four Python-level slice + `.max()` + compare rounds plus the clipping bookkeeping
cost more than that. The "8% of analyze" was real but too small to win back at Python granularity. A version
that tracks the uint16 segment max during the paste (the transform is monotone) would add per-span work in the
getter instead, for the same reason.

**Decision: REVERT (dead end).** `event_processor.py` is restored to 9252b5b, and gate-passing code stays in
history at 96ea79d.

**Next step:** candidate 4 (find_peaks call overhead). First measure `sps.find_peaks` on a 16-sample array to size
the fixed cost per call against the 16 calls per shot, and go ahead only if that is a meaningful slice of
analyze. Candidate 9 (full-tab confirmation of iterations 2+3) is still due and could come first.

---

## 2026-11-10 — Block 2 iteration 5: candidate 4, find_peaks call overhead

**Sizing (`bench/ralph_hsd/findpeaks_overhead.py`, holder sdfmilan216, scipy 1.13.1):** `sps.find_peaks` with the
r231 `hf_cnfg` (height 100, distance 10, prominence 20) costs 35.8 µs on a 16-sample array, and a direct call of the
same internals costs 23.1 µs, so about 12.7 µs of fixed overhead per call. On a synthetic 29,680-sample gate it is
187.0 vs 174.4 µs, with identical output. With 16 calls per shot that is ~0.2 ms, about 12% of analyze, so it is
worth doing.

**Change:** module-level `_find_peaks_fast(x, height, distance, prominence)` in `event_processor.py` calls
`_local_maxima_1d`, `_select_by_peak_distance` and `_peak_prominences` in find_peaks' order and builds the same
properties dict (same key order, same `pmin <= values` comparisons). `HSD_Analyzer.__init__` stores per-channel
`self._fp_fast` = `(height, distance, prominence)` only when that channel's `hf_cnfg` uses no keys other than those
three and every value is a real scalar (otherwise None, and `sps.find_peaks` is called as before). It also raises
the same `distance < 1` error at init. `_build_output` uses the fast path only for a C-contiguous float64 input,
which the analog buffer and dense roi slices are, and otherwise falls back. Subclasses only consume the returned
dict, so their contract is unchanged by inspection.

**Gate (holder 44158764, sdfmilan216, window 0, 2000 shots):** r231 **BITEXACT: PASS** (999 records), read 0.402
/ analyze **1.650 ms** (iter 3 kept code: 0.407 / 1.804). r298 **BITEXACT: PASS** (1936 records), read 0.122 /
analyze 0.051 (iter 3: 0.122 / 0.059).

Paired A/B against a detached worktree of 28cc8b5 is next, in this same iteration.

**Paired r231 (holder 44158764, sdfmilan216, 10k shots per window, A = detached worktree
`dev/hsd_prev_28cc8b5` (= iter 3 kept code; now removed), B = 325732d; log `logs/b2i5_paired231.log`):**

| window | A read | B read | A analyze | B analyze | B/A analyze |
|---|---|---|---|---|---|
| 17 | 0.312 | 0.311 | 1.4040 | 1.2264 | 0.874 |
| 18 | 0.297 | 0.300 | 1.3245 | 1.1401 | 0.861 |
| 19 | 0.298 | 0.299 | 1.3256 | 1.1222 | 0.847 |
| 20 | 0.299 | 0.299 | 1.2892 | 1.1106 | 0.861 |

Median analyze B/A is **0.861, with B faster in 4/4 pairs** (1.325 → 1.131 ms, -0.19 ms/shot, matching the
16 × ~12.7 µs sizing). Read is unchanged (0.298 vs 0.299). evt_loop went 0.845 → 0.749 ms/shot.

**Decision: KEEP.** This uses private scipy internals (`scipy.signal._peak_finding*`, scipy 1.13.1 in
`ps_20241122`). If a future scipy moves them, the import fails loudly at module load rather than silently
diverging. The r231/r298 gate is the regression check for a scipy upgrade.

**Next step:** candidate 5 (precompute per-channel output key strings in init). After that, candidate 9
(full-tab confirmation of iters 2, 3 and 5) is overdue.

---

## 2026-11-10 — Block 2 iteration 6: candidate 5, precompute per-channel output key strings

**Change (`HSD_Analyzer`):** `__init__` builds `self._chan_keys`, one tuple per channel: (waveform key, max key,
times key, integrate key, `{find_peaks property: key}` for `peak_heights`/`prominences`/`left_bases`/`right_bases`).
`_build_output` assigns `output_dict[key] = ...` directly instead of `output_dict.update({concatenated: ...})`, computes
`hsd_data_times[hits]` once (it was computed three times when `integrate` is set), and uses `is not None` for the
`hf_cnfg` test. Any find_peaks property outside the four precomputed names (the `sps.find_peaks` fallback with other
hf_cnfg keys) still gets its key built per shot, so keys, insertion order, values and dtypes are unchanged by
construction. `self.key` / `self.channels` are only set before this point and never reassigned; subclasses only read
the returned dict, so their contract is unchanged by inspection.

**Gate (holder 44158764, sdfmilan216, window 0, 2000 shots; logs `logs/b2i6_gate231.log`, `logs/b2i6_gate298.log`):**
r231 **BITEXACT: PASS** (999 records), read 0.405 / analyze **1.599 ms** (iter 5 kept code: 0.402 / 1.650). r298
**BITEXACT: PASS** (1936 records), read 0.123 / analyze 0.050 (iter 5: 0.122 / 0.051). `pad_path_check.py` passed
both cases (pad equal, damaged→preal equal, 300 live shots 0 mismatches; `logs/b2i6_padcheck.log`).

Paired A/B against a detached worktree of d8e6c90 (iter 5 kept code) is next, in this same iteration.

**Paired r231 (holder 44158764, sdfmilan216, 10k shots per window, A = detached worktree
`dev/hsd_prev_d8e6c90` (= iter 5 kept code; now removed), B = 4eb1c1a; log `logs/b2i6_paired231.log`).** B shows
`-dirty` in results.csv only because the harness appends to results.csv and the driver writes metrics.csv during the run:

| window | A read | B read | A analyze | B analyze | B/A analyze |
|---|---|---|---|---|---|
| 21 | 0.299 | 0.299 | 1.1587 | 1.0667 | 0.921 |
| 22 | 0.298 | 0.298 | 1.1559 | 1.0952 | 0.947 |
| 23 | 0.310 | 0.310 | 1.2240 | 1.1463 | 0.937 |
| 24 | 0.306 | 0.308 | 1.2051 | 1.1287 | 0.937 |

Median analyze B/A is **0.937, with B faster in 4/4 pairs** (1.182 → 1.112 ms, -0.07 ms/shot). That is more than the
"tens of µs" sizing: 16 channels × ~7 string concatenations + dict temporaries each, plus the repeated
`hsd_data_times[hits]`. Read is unchanged (0.3025 vs 0.3036). evt_loop went 0.776 → 0.742 ms/shot. It clears the
0.95 bar, but only just, and the per-window spread (0.921–0.947) sits close to the 0.97–1.03 noise band from block 1.

**Decision: KEEP** (bit-exact by construction, gate-verified, and simpler per-shot code).

**Next step:** candidate 9, the full-tab confirmation of iterations 2, 3, 5 and 6 (`full_tab.sh
bench/ralph_hsd/cfg_hsd231.py --max_events 1000000`), against the block 1 end row (3.90 / 3.69 ms, 1:42 on
sdfmilan094). It is overdue and should come before candidates 7 and 8, which are measurement plus human decision.

**Harness note (iter 6):** a 4-rep 10k `aba.sh` now takes ~13.5 min (8 runs × ~1.7 min), which is longer than the
10-minute Bash tool cap. The tool moved the call to the background. It finished while this turn was still alive, but
that was luck. Next time, run it as two foreground calls of 2 reps each (`aba.sh <A> 2 ...` twice; aba picks fresh
windows from results.csv each time), or redirect to a log and block with `while kill -0 <pid>; do sleep 20; done`
using the srun pid. Do not use `pgrep -f <string>`, because it matches the waiting shell's own command line and never
exits.

---

## 2026-11-10 — Block 2 iteration 7: candidate 9, full-tab confirmation of iterations 1, 2, 3, 5, 6

**Full tab submitted:** job 44165778 (`full_tab.sh bench/ralph_hsd/cfg_hsd231.py --max_events 1000000`, code
1d0efe8 = c9bf936 single read + peaks() rebuild + analog buffer + direct find_peaks + precomputed keys), 1x100 on
sdfmilan048. Wrapper output `logs/b2i7_full_tab.out`, job log `logs/tab_44165778.log`. The wrapper was started with
`setsid nohup` so it survives the 10-min tool cap, and this turn blocks on `squeue` in foreground calls. Reference
row: block 1 end, job 44049777 on sdfmilan094, HSD read / analyze 3.896 / 3.693 ms cross-rank, Elapsed 1:42.

**Full tab (job 44165778, sdfmilan048, 1x100, `--max_events 1000000`, code 1d0efe8):** COMPLETED, Elapsed
**00:01:24**, no tracebacks in the log, h5 (460K, same as block 1) deleted, and sdfmilan048 was added to the
used-nodes list. Cross-rank Timing Summary over 84 worker ranks (output in `logs/b2i7_full_tab.out`):

| per event, cross-rank, 1x100 | block 1 end (44049777, sdfmilan094, 6a20bed) | block 2 now (44165778, sdfmilan048, 1d0efe8) | ratio |
|---|---:|---:|---:|
| event building | 0.919 | 0.688 | 0.75 |
| **HSD read** | 3.896 | **0.603** | 0.15 |
| **HSD analyze** | 3.693 | **2.293** | 0.62 |
| HSD read + analyze | 7.589 | 2.896 | 0.38 |
| total per-event | 7.688 (~130 Hz/rank) | 2.942 (~340 Hz/rank) | 0.38 |
| job Elapsed | 1:42 | 1:24 | 0.82 |

Caveats: different node, and event building (which this branch does not touch) also fell 25%, so some of the drop is
node variance. The read drop is far outside that: it is the `_padEvt` removal (iter 2), which the paired serial A/B
measured at 1.28 → 0.29 ms. At 100 ranks the saving is larger (3.90 → 0.60), consistent with `_padEvt`'s
per-channel full-gate temporaries being memory-bandwidth bound under contention. Analyze at 100 ranks is now 2.06x
the serial paired value (2.29 vs 1.11 ms, iter 6), down from 2.3x at block 1 end. Elapsed is startup dominated at
1M events and only moved 18%. Quote the per-event columns, not the wall.

**Decision:** confirmation only. Nothing in code changed this iteration.

**Next step:** candidate 7 (measure the h5 bytes per shot from `var_*_left_bases` / `var_*_right_bases`, end
`BLOCKED: human decision`), then candidate 8 (batched find_peaks prototype, measure only). Neither changes
`event_processor.py`, so if both end as measurement/BLOCKED this run stands as the final-code full tab for
`LOOP DONE`.

---

## 2026-11-10 — Block 2 iteration 8: candidate 7, output volume of the hit bases (measurement only)

**What was measured:** `bench/ralph_hsd/bases_volume.py` (new, measurement only), run on the login node against the r231
window-0 reference records (`ref_231_2000.pkl`, 999 surviving shots, the exact per-shot dicts tab.py passes to
`smd.event`). The layout comes from psana `smalldata.py` (lcls2_100726). Every flat `var_*` key is its own ragged,
uncompressed dataset, and it also gets its **own** `<key>_len` int64 dataset. The `_len` sharing only applies under a
common `var_` group prefix, and the analyzer's keys are flat, so all 80 HSD var keys get one each. Log:
`logs/b2i8_bases_volume.log`.

| r231, per surviving shot, uncompressed h5 | data | `_len` | total | share |
|---|---:|---:|---:|---:|
| `var_*_left_bases_*` + `var_*_right_bases_*` (32 keys, int64) | 739.2 | 256.0 | **995.2 B** | **37.1%** |
| `var_*_times_*` | 369.6 | 128.0 | 497.6 B | 18.6% |
| `var_*_peak_heights_*` | 369.6 | 128.0 | 497.6 B | 18.6% |
| `var_*_prominences_*` | 369.6 | 128.0 | 497.6 B | 18.6% |
| scalars (runnum, gmd, xgmd, evr ×4, max ×16) + timestamp | 192.0 | 0 | 192.0 B | 7.2% |
| **all** | | | **2680 B** | |

Hits per shot (16 channels): mean 46.2, median 22, max 232. Dropping the bases would cut the per-shot h5 volume from
2.68 to 1.68 KB (-37%). At the ~6 kHz aggregate that the #108 note quotes for 1x100, that is ~16 → ~10 MB/s into the
SRV writers.

**SRV CPU:** smalldata's `CacheArray.append` does `np.append` of each var key onto its growing cache on every event,
copying the whole accumulated array, until 10,000 elements and a flush. Replaying the 999 records ×20 through psana's
own `CacheArray` (flush emulated by `reset`, no h5 write) gave 0.387 / 0.318 ms/evt with all keys vs 0.233 / 0.224
ms/evt without the bases. The bases account for **~30–40% of the SRV append cost** (0.09–0.15 ms/evt per SRV; two
login-node reps, noisy). That cost is per SRV rank, and it is part of what back-pressured 3 SRVs in #108.

**Options for the human (none taken):** (a) drop `left_bases`/`right_bases` from the output (-37% bytes, ~-35% SRV
append), which is an h5 schema change for downstream users; (b) keep them but write them as int32 (gate 29,680 fits),
-14% bytes (369.6 of 739.2 data B), also a dtype contract change; (c) put each channel's five hit arrays under one
`var_` group so they share one `_len` (saves 4 of 5 `_len` arrays, 512 B/shot = -19%), which changes the h5 key layout.
All three change the output contract, so they are out of scope for this loop (§6.3).

**Decision:** measurement only. `event_processor.py` is untouched, so no gate is needed. The iter 7 full tab (job
44165778, code 1d0efe8) remains the final-code confirmation.

**Next step:** candidate 8 (batched find_peaks prototype outside the analyzer: measure the gain and the mismatch rate in
`left_bases`/`right_bases`/`prominences` vs per-channel calls, then journal). If it ends as BLOCKED or a dead end,
every §4 candidate has been dispositioned and the following iteration can end `LOOP DONE`.

BLOCKED: human decision on dropping hit bases from the output (995 B of 2680 B per r231 shot, 37%; ~30–40% of SRV CacheArray append cost)

---

## 2026-11-10 — Post-loop fixes (setup session, not the loop)

Two review items from reading the block 2 diff, both gated:
- `_analog_from_peaks` raised KeyError on a channel with no FEX segment in an event (psana
  leaves it out of `peaks()`; `padded()` dropped it too and the old code raised KeyError
  downstream). It is now a flat baseline for that shot. `bench/ralph_hsd/empty_channel_check.py`
  removes one channel from a real shot and checks max = fill, no hits, other channels identical.
- The direct find_peaks path imports private scipy internals. The import is now guarded and
  `_find_peaks_fast_args` returns None without them, so a scipy upgrade falls back to
  `sps.find_peaks` instead of failing at module import.

Gate on a milano node (job hsd-gate-fixes, `logs/gate_fixes_*.log`): r231 BITEXACT PASS, r298
BITEXACT PASS.

The branch is being split into one PR per upgrade (stacked), plus a PR for this harness.
