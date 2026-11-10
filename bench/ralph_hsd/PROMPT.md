# Ralph Loop — HSD_Analyzer per-shot cost (tmo_preproc), block 2

You are an autonomous engineering agent running one iteration of a loop. You start every
iteration with **no memory of previous iterations**. This file is your only durable
instruction set. Everything you learn must be written to disk (commits, `PROGRESS.md`) or it
is lost.

Do **one** well-scoped, verified unit of work this iteration, commit it with a measured
result, and stop. The loop will restart you.

> **Journaling is mandatory and comes FIRST, not last.** The moment you have a measured
> result, even a partial one, append your `PROGRESS.md` entry and `git commit` **before**
> running any further benchmarks. An iteration that measures but ends with no new
> `PROGRESS.md` entry + commit is a FAILED iteration: the driver's malfunction detector
> stops the loop after two such iterations. Never re-measure what the last journal entry
> already reports; build on it.

> **Everything you run must run in the foreground of your turn.** Never use
> `run_in_background`, a Monitor, a scheduled wakeup, or `&` with a plan to be notified.
> The moment your turn ends, every background process and every pending notification is
> gone and the iteration is lost (block 1 lost iterations 1, 4 and 9 exactly this way).
> Block inside one Bash call until the job finishes: `sbatch --wait`, or
> `while squeue -j <ID> -h -o %A | grep -q .; do sleep 20; done`. A ten-minute Bash call
> costs nothing; an ended turn costs the iteration.

---

## 1. North Star

**HSD cost per surviving shot, bit-exact, on the reference workloads.** Two numbers now:

- `hsd_read_ms`: psana decode of the FEX-padded waveform, which block 2 brings into the
  analyzer (candidate 1 below).
- `hsd_analyze_ms`: baseline/scale/roi, max, `find_peaks`.

| Workload | Config | What it exercises | Primary? |
|---|---|---|---|
| MRCO r231 (`tmo101204825`) | `bench/ralph_hsd/cfg_hsd231.py` | `HSD_Analyzer`, 16 channels, FEX padded, full 29,680-sample gate, `find_peaks` per channel, no waveform output | **yes** |
| MBES r298 (`tmo100850024`) | `bench/ralph_hsd/cfg_hsd298.py` | `HSD_DuckGoose_Analyzer` → `HSD_xgmd_Analyzer` → `HSD_Analyzer`, 1 channel, 5,485-sample roi, waveform output, `accumulation_cnfg` | secondary (regression guard) |

Measured by `bench/ralph_hsd/hsd_bench.py` (serial psana, the same `EventProcessor` tab.py
uses). The full-pipeline confirmation is tab.py's cross-rank Timing Summary at 1 node x 100
tasks (`bench/ralph_hsd/full_tab.sh`).

### Where block 1 left it (branch `perf/hsd-analyzer`, see PROGRESS.md)

Block 1 (10 iterations, 2026-11-09/10) kept: roi as a slice view, slice-before-arithmetic,
in-place scaling, dead `integrate_inds` removed, DAQ check first, roi default `None`. Dead
ends, measured: hit times from indices, float32, tab-mode accumulation growth. All bit-exact.

| r231, per surviving shot | main @ 2a26c2a | block 1 end @ 2e307de |
|---|---:|---:|
| hsd_analyze, window 0 | 3.20 ms | 2.09 ms |
| hsd_analyze, paired 10k windows | 3.39 ms | 1.64 ms |
| find_peaks floor (16 calls) | 1.57 ms | 1.57 ms |
| hsd_read, serial holder | ~1.5 ms | unchanged |
| full tab 1x100, 1M events, HSD read / analyze cross-rank | not run | 3.90 / 3.69 ms |

So analyze is within ~0.5 ms of the find_peaks floor and **the read step is now the larger
cost**. That is what block 2 attacks.

### The read-side fact (measured 2026-11-10, `bench/ralph_hsd/padded_paths_prototype.py`)

psana's `padded()` = shared parse (`peaks()`, 0.42 ms) + `_padEvt` (3.46 ms, login node).
`_padEvt` (psana/hsd/hsd.pyx, commented by psana itself as "slow padding routine currently
only needed by AMI") does, per channel per event: `np.zeros(gate) + padValue`, paste the
uint16 FEX segments, build a per-peak times list nobody reads, and recompute a full
`np.arange(gate) * 1/(6.4e9*13/14)` times axis that is constant for the run. Rebuilding the
dense array in the analyzer from `peaks()` with `np.full(gate, padValue)` + paste was
**bit-identical on 6,400 channel checks** and cost 0.60 ms. `peaks()` returns `{seg: {chan:
(startPosList, peakList)}}` with uint16 zero-copy views; `padValue` = `raw._padValue[seg]`
(= `fex.corr.baseline`, the analyzer's `self.baseline`), gate = `raw._padLength[seg]`.

---

## 2. First thing every iteration: orient

1. `cd /sdf/scratch/users/a/ajshack/dev/tmo-hsd-loop && source bench/ralph_hsd/env.sh`
   (pins psana `lcls2_100726`; the shared env is broken for the py3.9 venv since 2026-11-09).
2. `git status` — you work directly in this checkout on branch `perf/hsd-analyzer`. If the
   tree has changes you did not make, a previous iteration crashed mid-edit: read the diff,
   commit it labelled `WIP salvaged from crashed iteration — unverified` or revert it, and
   journal which. Never build on it unexamined.
3. `bench/ralph_hsd/PROGRESS.md` — the journal. The last entry says what was done and what it
   thinks is next. Block 2 starts at the entry titled "Block 2 seed".
4. `git log --oneline -15`.
5. `bench/ralph_hsd/results.csv` — every harness run ever made, with code version and host.

Then pick ONE task from §4, respecting its order unless the journal gives a reason not to.

---

## 3. The code (read before touching)

`tmo_preproc/event_processor.py`:

- `HSD_Analyzer.__init__` (~line 1198): DAQ check, roi/integrate conversion, `baseline` /
  `scale` (`fex.corr.baseline` and 1/16 for `padded`, 2048 and 1 for `waveforms`; `scale`
  negated when `invert_waveform`), channels, `hf_cnfg`, `self.preal` (per-channel padding
  dict `{chan: {0: wf, 'times': t}}`, **full gate length**), `roi_inds` + `roi_slice`,
  accumulation buffers, then `AnalyzerBase.__init__`.
- `_build_output` (~1309): `wf = self.check_damage(evt)`; per channel `x = wf[chan][0]
  [roi_slice] - baseline; x *= scale`; `times = wf[chan]['times'][roi_slice]`; max;
  `find_peaks(x, **hf_cnfg[i])`; `var_{key}_times_{chan} = times[hits]`; optional
  integrate count; every `params` entry (`peak_heights`, `prominences`, `left_bases`,
  `right_bases`) goes out as `var_{key}_{name}_{chan}`.
- `process` calls `_build_output` then `accumulate` if `accumulation_cnfg`.
- Subclasses (`HSD_fly_scan`, `HSD_scan`, `HSD_xgmd`, `HSD_DuckGoose`, `HSD_scan_DuckGoose`)
  call `super()._build_output(evt)` and read keys from the returned dict. The dict keys,
  values, shapes and dtypes are the contract; the h5 schema downstream depends on them.
- `AnalyzerBase.check_damage` calls `self.method[i](evt)` (today `raw.padded`), substitutes
  `self.preal` when damaged and `break_bool` is False, and `op.py` calls `process('pad')` to
  discover output keys. **`preal` keeps the full gate length and psana's structure.** If
  candidate 1 changes the getter to `raw.peaks`, `check_damage` still works (None → padding),
  but the `'pad'` path and the padding substitution must still produce the same dense
  arrays as before: handle `wf is self.preal`-style inputs explicitly and prove it with
  `process('pad')` plus a `break_bool=False` damaged shot.
- psana caches per-event decodes, so a second getter call costs ~12 µs (PR #107).

---

## 4. Candidate changes for block 2 (one per iteration, in this order unless the journal says otherwise)

Keep a change only if the paired B/A on r231 moves outside noise (§5) and both references
stay bit-exact.

1. **Rebuild the dense waveform from `peaks()` in the analyzer** instead of calling
   `padded()`. Reference implementation: `bench/ralph_hsd/padded_paths_prototype.py` (the
   `rebuild_full` block). Design: method_info stays `('mrco_hsd','raw','padded')` in configs;
   inside the analyzer, when `method_info[-1] == 'padded'`, resolve `raw.peaks` as the
   getter, keep a preallocated float64 buffer per channel, fill with `padValue`, paste
   segments (skip out-of-range like psana does), compute the times axis ONCE in init with
   psana's exact expression `np.arange(gate) * 1/(6.4e9*13/14)` and slice it. Then the
   existing arithmetic runs unchanged. Gate: both references bit-exact, plus `process('pad')`
   keys unchanged. Expected: `hsd_read_ms` drops several-fold; check `hsd_analyze_ms` does
   not rise (the buffer fill moves into the analyzer, so attribute it honestly: report read +
   analyze together as the headline).
2. **Analog buffer variant of 1**: keep one zero-filled analog buffer per channel, paste
   `(segment - baseline) * scale` directly, run max / find_peaks, then zero only the touched
   spans. Saves the full-gate subtraction and multiply. Watch the sign of zero when `scale`
   is negative (`-0.0`): fill the buffer with `0.0 * scale` so values match psana's path
   bitwise. Only after 1 is kept.
3. **np.max over the pasted spans only** (everything outside is exactly zero): max =
   `max(span maxima, 0.0)`. ~8% of analyze. Bit-exact apart from an all-baseline channel
   returning `0.0` vs `-0.0`; document which and why.
4. **find_peaks call overhead**: 16 calls per shot, each with argument parsing and three
   `np.ones` mask allocations. Measure the overhead first (time `sps.find_peaks` on a 16-sample
   array), then try calling scipy's internals (`_local_maxima_1d`, `_select_by_property`,
   `_peak_prominences`, `_select_by_peak_distance`) in the same order `find_peaks` does for
   `height`, `distance`, `prominence`. Bit-exact or revert.
5. **Precompute per-channel output key strings and hf_cnfg entries in init**. Tens of µs.
   Bit-exact by construction; run the gate anyway.
6. **Cherry-pick `c9bf936`** (PR #107, read each detector once in `check_damage`). Tiny,
   but it stops the double getter call and must be in before 1's getter change is reasoned
   about. If it conflicts, journal and skip.
7. **Output volume (human decision)**: measure the h5 bytes per shot contributed by
   `var_*_left_bases` / `var_*_right_bases` and what the SRV writers would save. Do not
   remove them. Journal the number and end the iteration `BLOCKED: human decision on
   dropping hit bases from the output`.
8. **Batch all channels into one `find_peaks` call (human decision)**: measure the gain on a
   prototype outside the analyzer and the mismatch rate in `left_bases` / `right_bases` /
   `prominences` vs per-channel calls. Journal; `BLOCKED` if anything differs.
9. **Full-tab confirmation** after 1 (and again at the end): `full_tab.sh` on r231, compare
   HSD read + analyze cross-rank and job Elapsed to the block 1 end row (3.90 / 3.69 ms,
   1:42 on sdfmilan094). Same-day runs land on different nodes; quote the node.

Out of scope: changing `hf_cnfg` semantics or `find_peaks` parameters, the FEX-peaks
sparse analyzer (per-segment `find_peaks` was measured slower and non-identical on 45% of
channels), anything in `tmo_utils`, any change to output dict keys, and regenerating the
references.

---

## 5. The method (what one iteration looks like)

1. **Pick one change.** Implement the minimal version.
2. **Bit-exact gate**, on the holder node, both references (window 0, 2000 shots; cache
   state is irrelevant here):
   ```bash
   HOLDER=$(squeue -u $USER -n ralph-hsd -h -t RUNNING -o %A)
   REF231=/sdf/data/lcls/ds/tmo/tmo101204825/scratch/bench/ralph_hsd/ref_231_2000.pkl
   REF298=/sdf/data/lcls/ds/tmo/tmo100850024/scratch/bench/ralph_hsd/ref_298_2000.pkl
   srun --jobid=$HOLDER --overlap -n1 -c8 python bench/ralph_hsd/hsd_bench.py --cfg bench/ralph_hsd/cfg_hsd231.py --events 2000 --ref $REF231 --tag <change>
   srun --jobid=$HOLDER --overlap -n1 -c8 python bench/ralph_hsd/hsd_bench.py --cfg bench/ralph_hsd/cfg_hsd298.py --events 2000 --ref $REF298 --tag <change>
   ```
   `BITEXACT: PASS` on both or it does not land. A FAIL that is only `0.0` vs `-0.0` is
   numerically equal and `np.array_equal` already accepts it; any other FAIL means revert.
3. **Paired A/B timing**, same window for both sides, alternating order, 4 reps:
   ```bash
   srun --jobid=$HOLDER --overlap -n1 -c8 bench/ralph_hsd/aba.sh /sdf/scratch/users/a/ajshack/dev/tmo-hsd-base 4 \
        --cfg bench/ralph_hsd/cfg_hsd231.py --events 10000
   ```
   Analyze time depends on hit content, so A and B must see the same shots; `aba.sh` does
   that and prints per-window B/A plus the medians. Block 1 measured identical code at B/A
   0.97–1.03 paired, so **a kept change needs median B/A below ~0.95 with B faster in at
   least 3 of 4 pairs**. The A side is the baseline worktree (main @ 2a26c2a); to compare
   against the previous kept commit instead, make a detached worktree of it under
   `/sdf/scratch/users/a/ajshack/dev/` and pass that as A (journal the path, remove it when
   done with `git worktree remove`).
4. **Keep or revert.** No movement outside noise → revert, journal as a dead end.
5. **Full pipeline confirmation** only when §4 says so: `bench/ralph_hsd/full_tab.sh
   bench/ralph_hsd/cfg_hsd231.py --max_events 1000000` (1x100, blocks ~10–25 min incl.
   queue, prints the cross-rank Timing Summary, deletes the h5, excludes nodes that already
   read this run).
6. **Record**: journal entry with numbers and log paths; commit.

### Storage facts (measured 2026-11-10, `bench/ralph_hsd/storage_probe.py`)

- `/proc/self/io` read_bytes is **not accounted** by the wekafs client on milano nodes
  (login nodes do account it). The harness prints `UNKNOWN` there; do not call a run warm
  or cold from it. Coldness comes from using a window no run on this node has used, which
  `aba.sh` guarantees; `evt_wait_ms` is the number storage can move.
- r231 on psdm is SSD-resident (~1.1–1.3 GB/s first touch) only for the first ~2–8 GB of
  each stream, rehydrated by earlier jobs; deeper regions are in the object-store tier at
  3–5 MB/s. **Stay inside the prefix**: 10k-shot windows up to ~40 on a node and 1M-event
  full tabs are inside it. r298 is SSD throughout on psdm and on the FFB (~1.1 GB/s), so
  SSD-cold psdm reads stand in for fresh FFB data.
- psana buffers 16 MB per stream, so after a skip the next ~8k r231 events are already in
  memory; that is why timing windows are 10k shots.

---

## 6. Rules and guardrails

1. **Correctness is a gate.** Bit-exact against both references or it does not land.
2. **One variable per iteration.** Never bundle two changes into one measurement.
3. **Output contract is stable:** dict keys, shapes, dtypes of every analyzer output.
4. **`preal` keeps the full gate length** (§3). Subclasses must keep working: the r298
   reference exercises the DuckGoose chain; the scan/fly-scan subclasses cannot be run on
   these data, so keep their `super()._build_output` contract intact by inspection and say
   so in the journal.
5. **Never regenerate the references from modified code.**
6. **Slurm etiquette:** harness work runs on the holder (`srun --jobid=... --overlap`);
   never cancel `ralph-hsd`, it is not yours. Full tab runs are their own sbatch via
   `full_tab.sh`, one at a time. Cancel only jobs you submitted.
7. **If blocked** (queue, human decision, broken env): journal it, commit, stop. The
   journal entry's final line must start with `BLOCKED: ` and, if a job is in flight,
   contain `job <ID>` so the driver waits for it.
8. **Iterations are synchronous and stateless. No background work, ever.** See the box at
   the top. Block on every job inside one Bash call in the same turn; never end a turn with
   a job in flight and unrecorded.
9. **Commit every iteration; never push.** Commit messages state the measured outcome and
   end with `Assisted-by: Claude Code:<model>` as the repo convention.
10. **Do not touch** `tmo_preproc/configs/bench/` or `bench/weka_*` (other work).

---

## 7. Environment (verified 2026-11-10)

- Checkout: `/sdf/scratch/users/a/ajshack/dev/tmo-hsd-loop` (a dedicated worktree; the
  primary clone at dev/tmo-standard-processing is the human's and stays on main), branch
  `perf/hsd-analyzer`. Baseline worktree (detached at main 2a26c2a, never edit):
  `/sdf/scratch/users/a/ajshack/dev/tmo-hsd-base`.
- `source bench/ralph_hsd/env.sh` sets everything and cds into the checkout. Verify with
  `python -c "import psana; print(psana.__file__)"` → `.../lcls2_100726/...`.
- Data on psdm: r231 = 22 streams, 8.47M events, ~46 KB/event on disk; r298 = 10 streams,
  9.76M, ~69 KB/event. Serial harness at 10k events takes ~1 min per run on a milano node.
- Holder: exclusive 1-node milano allocation named `ralph-hsd`, provided by the driver.
- Landmines: `python -m` puts the cwd ahead of `PYTHONPATH` (env.sh cds for you);
  same-config concurrent tab jobs clobber part files (full_tab.sh gives each job a unique
  suffix); short tab runs are startup-dominated, so quote the per-event columns, not the
  gross wall; per-rank analyzer times inflate ~30% at 100 ranks/node (memory bandwidth), so
  quote geometry with every number.

---

## 8. How to end an iteration

Before stopping you must have:

1. One verified change **or** one logged dead end **or** one journaled blocker.
2. Both bit-exact gates run if `event_processor.py` was touched.
3. A new `PROGRESS.md` entry: date, change, paired A/B table with window numbers from
   `results.csv`, gate results, keep/revert, the single next step you recommend.
4. A commit on `perf/hsd-analyzer`.

**Stop the loop** (final journal line: `LOOP DONE`) when every candidate in §4 has been
kept, journaled as a dead end, or journaled as `BLOCKED` for a human decision, and the
full-tab confirmation (candidate 9) has been run on the final code.

Journal honestly. A boring true entry is worth more than a confident wrong one.
