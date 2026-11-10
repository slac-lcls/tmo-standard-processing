#!/usr/bin/env bash
# (Re)generate the bit-exact reference pickles on a milano node from a given code root.
#   bench/ralph_hsd/make_refs.sh [code_root]      default: the baseline worktree, else this checkout
# Blocks until the job finishes (~10-20 min incl. queue). References live on the data filesystem:
#   /sdf/data/lcls/ds/tmo/tmo101204825/scratch/bench/ralph_hsd/ref_231_2000.pkl
#   /sdf/data/lcls/ds/tmo/tmo100850024/scratch/bench/ralph_hsd/ref_298_2000.pkl
# The pickle meta records the code version that produced it. Only regenerate from UNMODIFIED
# baseline code (main); a reference made from changed code would make the gate meaningless.
set -uo pipefail
: "${REPO:?source bench/ralph_hsd/env.sh first}"
BASE_DEFAULT=/sdf/scratch/users/a/ajshack/dev/tmo-hsd-base
CODE_ROOT="${1:-$([ -d $BASE_DEFAULT/tmo_preproc ] && echo $BASE_DEFAULT || echo $REPO)}"
EVENTS="${EVENTS:-2000}"
mkdir -p "$RALPH_HSD_DIR/logs"
echo "code root for references: $CODE_ROOT ($(git -C $CODE_ROOT describe --tags --always --dirty))"
sbatch --wait --parsable --job-name=ralph-hsd-refs \
  --partition=milano --account=lcls:data --constraint='OS_VER:9.6' \
  --nodes=1 --ntasks=1 --cpus-per-task=8 --mem=32G --time=00:45:00 \
  --output="$RALPH_HSD_DIR/logs/refs_%j.log" \
  --wrap="source $RALPH_HSD_DIR/env.sh && export PYTHONPATH=$CODE_ROOT:\$PYTHONPATH && \
    mkdir -p /sdf/data/lcls/ds/tmo/tmo101204825/scratch/bench/ralph_hsd /sdf/data/lcls/ds/tmo/tmo100850024/scratch/bench/ralph_hsd && \
    python bench/ralph_hsd/hsd_bench.py --cfg bench/ralph_hsd/cfg_hsd231.py --events $EVENTS --tag ref231 --out /sdf/data/lcls/ds/tmo/tmo101204825/scratch/bench/ralph_hsd/ref_231_${EVENTS}.pkl && \
    python bench/ralph_hsd/hsd_bench.py --cfg bench/ralph_hsd/cfg_hsd298.py --events $EVENTS --tag ref298 --out /sdf/data/lcls/ds/tmo/tmo100850024/scratch/bench/ralph_hsd/ref_298_${EVENTS}.pkl"
echo "refs job finished; see $RALPH_HSD_DIR/logs/refs_*.log"
