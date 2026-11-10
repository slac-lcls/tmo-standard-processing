# Pinned TMO analysis environment for the ralph HSD loop. Source it; do not run it.
#   source bench/ralph_hsd/env.sh
# Exports REPO (this checkout), RALPH_HSD_DIR, a working psana, and cds into REPO
# (python -m resolves the cwd ahead of PYTHONPATH, so the cwd must be the intended checkout).
export RALPH_HSD_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export REPO="$(cd "$RALPH_HSD_DIR/../.." && pwd)"

# conda hooks reference unset variables; relax nounset while sourcing
case $- in *u*) _ralph_had_u=1;; *) _ralph_had_u=0;; esac
set +u
source /sdf/group/lcls/ds/tools/tmo/setup_env.sh
[ "$_ralph_had_u" = 1 ] && set -u

# 2026-11-09: the shared psconda release moved to lcls2_102826 (python 3.13) while the TMO
# venv is python 3.9, so `import psana` fails out of the box. Pin the last compatible release
# ahead of it. Override with PSANA_REL=... before sourcing.
export PSANA_REL="${PSANA_REL:-lcls2_100726}"
export PYTHONPATH="$REPO:/sdf/group/lcls/ds/ana/sw/conda2/rel/ana/${PSANA_REL}/install/lib/python3.9/site-packages:${PYTHONPATH:-}"
export SIT_PSDM_DATA="${SIT_PSDM_DATA:-/sdf/data/lcls/ds}"
export OMP_NUM_THREADS=1
cd "$REPO"
