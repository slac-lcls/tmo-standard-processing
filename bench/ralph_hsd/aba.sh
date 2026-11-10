#!/usr/bin/env bash
# Paired A/B timing: baseline checkout (A) and this checkout (B) on the SAME event window,
# so both sides see identical shot content (analyze time depends on hit content; distinct
# windows differ by ~10%). Each rep uses a fresh window on this node, so the first run of the
# pair is a cold read, and the order alternates per rep (A,B then B,A) so the warm second run
# is not always the same side. Prints per-window B/A and the medians.
#
#   bench/ralph_hsd/aba.sh <baseline_repo_root> <reps> [hsd_bench args...]
#   e.g. bench/ralph_hsd/aba.sh /sdf/scratch/users/a/ajshack/dev/tmo-hsd-base 4 \
#          --cfg bench/ralph_hsd/cfg_hsd231.py --events 10000
#
# Windows: FIRST_WINDOW=N forces the start; otherwise the next window after the highest one
# recorded in results.csv for this cfg ON THIS HOST is used (page cache is per node). Do NOT
# pass --ref here (references exist for window 0 only); run the bit-exact gate separately.
# Run on the holder:  srun --jobid=$HOLDER --overlap -n1 -c8 bench/ralph_hsd/aba.sh ...
# Requires `source bench/ralph_hsd/env.sh` first. The baseline root is prepended to
# PYTHONPATH for the A runs so `tmo_preproc` resolves there; the harness runs from here.
set -uo pipefail
BASE="$1"; REPS="$2"; shift 2
: "${REPO:?source bench/ralph_hsd/env.sh first}"
[ -d "$BASE/tmo_preproc" ] || { echo "no tmo_preproc under $BASE"; exit 1; }
CSV="$REPO/bench/ralph_hsd/results.csv"
CFG=$(printf '%s\n' "$@" | awk '/^--cfg$/{getline; print}')
CFGBASE=$(basename "${CFG:-cfg_hsd231.py}")
if [ -z "${FIRST_WINDOW:-}" ]; then
  FIRST_WINDOW=$(python3 - "$CSV" "$CFGBASE" <<'PYW'
import csv, sys, os
p, cfg = sys.argv[1:3]
host = os.uname().nodename
w = [int(r['window'] or 0) for r in csv.DictReader(open(p)) if r['cfg'] == cfg and r['host'] == host] if os.path.exists(p) else []
print(max(w) + 1 if w else 1)
PYW
)
fi
EV=$(printf '%s\n' "$@" | awk '/^--events$/{getline; print}')
[ "${EV:-2000}" -lt 8000 ] && echo "NOTE: --events ${EV:-2000} is below psana's ~8k-event chunk over-read; the first run of each pair will not be cold."
echo "=== paired A/B: $REPS reps, cfg $CFGBASE, windows from $FIRST_WINDOW, node $(hostname)"
echo "=== A = $BASE ($(git -C "$BASE" log --oneline -1 2>/dev/null))"
echo "=== B = $REPO ($(git -C "$REPO" log --oneline -1 2>/dev/null))"
OUT=$(mktemp); win=$FIRST_WINDOW
run_side() {  # side rep window
  local side=$1 rep=$2 w=$3
  shift 3
  if [ "$side" = A ]; then
    PYTHONPATH="$BASE:$PYTHONPATH" python "$REPO/bench/ralph_hsd/hsd_bench.py" --tag "A$rep" --window "$w" "$@" 2>&1
  else
    python "$REPO/bench/ralph_hsd/hsd_bench.py" --tag "B$rep" --window "$w" "$@" 2>&1
  fi
}
for ((i=1; i<=REPS; i++)); do
  if (( i % 2 )); then order="A B"; else order="B A"; fi
  for side in $order; do
    echo "=== rep $i window $win side $side"
    run_side "$side" "$i" "$win" "$@" | tee -a "$OUT" | grep -E '^HSD_BENCH|storage:|tmo_preproc from'
  done
  win=$((win + 1))
done
echo "=== per-window pairs and medians (ms per shot)"
python3 - "$OUT" <<'PYS'
import sys, statistics as st
rows = {}
for ln in open(sys.argv[1]):
    if not ln.startswith('HSD_BENCH'): continue
    d = dict(kv.split('=', 1) for kv in ln.split()[1:])
    rows.setdefault(d['window'], {})[d['tag'][0]] = d
ratios = []
print(f"  {'window':>6} {'A analyze':>10} {'B analyze':>10} {'B/A':>6}  {'A read':>7} {'B read':>7}  {'A wait':>7} {'B wait':>7}")
for w in sorted(rows, key=int):
    p = rows[w]
    if 'A' not in p or 'B' not in p: continue
    a, b = float(p['A']['hsd_analyze_ms']), float(p['B']['hsd_analyze_ms'])
    ratios.append(b / a)
    print(f"  {w:>6} {a:>10.4f} {b:>10.4f} {b/a:>6.3f}  {float(p['A']['hsd_read_ms']):>7.3f} {float(p['B']['hsd_read_ms']):>7.3f}  "
          f"{float(p['A']['evt_wait_ms']):>7.3f} {float(p['B']['evt_wait_ms']):>7.3f}")
if ratios:
    faster = sum(r < 1 for r in ratios)
    print(f"  median B/A analyze = {st.median(ratios):.3f}  ({100*(1-st.median(ratios)):+.1f}% = speedup); B faster in {faster}/{len(ratios)} pairs")
    allA = [d for p in rows.values() for s, d in p.items() if s == 'A']; allB = [d for p in rows.values() for s, d in p.items() if s == 'B']
    for name, grp in (('A', allA), ('B', allB)):
        if grp: print(f"  {name} medians: read {st.median(float(x['hsd_read_ms']) for x in grp):.4f}  analyze {st.median(float(x['hsd_analyze_ms']) for x in grp):.4f}  "
                      f"evt_loop {st.median(float(x['evt_loop_ms']) for x in grp):.4f}  code {grp[0]['code']}")
PYS
rm -f "$OUT"
