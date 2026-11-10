#!/usr/bin/env bash
# Full pipeline headline run: tab.py at 1 node x 100 tasks on milano through the pinned env,
# blocking until the job finishes, then printing the Timing Summary and deleting the h5.
#
#   bench/ralph_hsd/full_tab.sh <cfg.py> [tab args, e.g. --max_events 1000000]
#
# Log lands in bench/ralph_hsd/logs/tab_<jobid>.log. The h5 is written under
# /sdf/data/lcls/ds/tmo/<exp>/hdf5/smalldata/preproc/run<run>_ralph_<jobid>.h5 and removed
# after the summary is extracted (pass KEEP_H5=1 to keep it). One run at a time per config.
# Cold-read discipline: tab.py always starts at event 0, so a node that already ran this
# run would serve part of it from page cache (480 GB RAM vs ~175 GB per 1M r231 events).
# Nodes that ran a full tab are recorded in logs/full_tab_nodes_<exp>.txt and excluded.
set -uo pipefail
: "${REPO:?source bench/ralph_hsd/env.sh first}"
CFG="$1"; shift
read -r EXP RUN < <(python - "$CFG" <<'PY'
import importlib.util, sys
s = importlib.util.spec_from_file_location('c', sys.argv[1]); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
print(m.EXPERIMENT, m.RUN)
PY
)
NODES="${NODES:-1}"; TASKS="${TASKS:-100}"; WALL="${WALL:-01:30:00}"
mkdir -p "$RALPH_HSD_DIR/logs"
USED="$RALPH_HSD_DIR/logs/full_tab_nodes_${EXP}.txt"; touch "$USED"
EXCL=$(sort -u "$USED" | paste -sd, -); EXCL_OPT=""; [ -n "$EXCL" ] && EXCL_OPT="--exclude=$EXCL"
echo "excluding nodes that already read $EXP r$RUN: ${EXCL:-none}"
JID=$(sbatch --parsable --job-name=ralph-hsd-tab $EXCL_OPT \
      --partition=milano --account=lcls:data --constraint='OS_VER:9.6' \
      --nodes="$NODES" --ntasks-per-node="$TASKS" --exclusive --mem=0 --time="$WALL" \
      --output="$RALPH_HSD_DIR/logs/tab_%j.log" \
      --wrap="source $RALPH_HSD_DIR/env.sh && export TAB_SUFFIX=ralph_\$SLURM_JOB_ID && mpirun python -m tmo_preproc.launchers.tab -r $RUN -e $EXP -c $CFG $*")
echo "submitted job $JID ($EXP r$RUN, ${NODES}x${TASKS}) -> $RALPH_HSD_DIR/logs/tab_$JID.log"
while squeue -j "$JID" -h -o %A 2>/dev/null | grep -q .; do sleep 20; done
LOG="$RALPH_HSD_DIR/logs/tab_$JID.log"
sacct -j "$JID" -X -n -o JobID,State,Elapsed,NNodes,NTasks,NodeList | sed 's/^/  /'
sacct -j "$JID" -X -n -o NodeList | tr -d ' ' | grep . >> "$USED"
echo "--- Timing Summary (cross rank) from $LOG"
awk '/Timing Summary/{p=1} p{print} /^=+$/ && p && ++n>=3{exit}' "$LOG" | head -40
H5="/sdf/data/lcls/ds/tmo/$EXP/hdf5/smalldata/preproc/run${RUN}_ralph_${JID}.h5"
if [ -f "$H5" ]; then
  du -sh "$H5" | sed 's/^/  h5: /'
  [ "${KEEP_H5:-0}" = 1 ] || rm -f "$H5" "${H5%.h5}"_part*.h5 2>/dev/null
fi
