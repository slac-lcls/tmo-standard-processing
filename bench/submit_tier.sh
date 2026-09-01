#!/bin/bash
# Submit one tier-baseline measurement.
# Usage: submit_tier.sh -T <tier> -e <exp> -r <run> [-n nodes] [-t tasks] [-w window] [-x extra-args]
set -e

NODES=1; TASKS=10; WINDOW=0; EXTRA=""; DEP=""; ENVS=""
while getopts T:e:r:n:t:w:x:d:E: flag; do
    case "${flag}" in
        T) TIER=${OPTARG};;
        e) EXP=${OPTARG};;
        r) RUN=${OPTARG};;
        n) NODES=${OPTARG};;
        t) TASKS=${OPTARG};;
        w) WINDOW=${OPTARG};;
        x) EXTRA=${OPTARG};;
        d) DEP="--dependency=afterany:${OPTARG}";;
        E) ENVS="export ${OPTARG} && ";;
    esac
done
[ -z "$TIER" ] || [ -z "$EXP" ] || [ -z "$RUN" ] && { echo "need -T -e -r"; exit 1; }

SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
BENCH_DIR="/sdf/data/lcls/ds/tmo/${EXP}/scratch/bench"
CSV="${BENCH_DIR}/baseline_results.csv"
ENV_SETUP="/sdf/group/lcls/ds/tools/tmo/setup_env.sh"
VENV_PY="/sdf/group/lcls/ds/tools/tmo/venv/bin/python"
TAG="tier${TIER}_${RUN}_n${NODES}_t${TASKS}_w${WINDOW}"
mkdir -p "${BENCH_DIR}/logs"

sbatch --nodes=$NODES --ntasks-per-node=$TASKS \
       --parsable $DEP \
       --exclusive \
       --output="${BENCH_DIR}/logs/${TAG}_%j.log" \
       --error="${BENCH_DIR}/logs/${TAG}_%j.err" \
       --partition=milano \
       --account=lcls:data \
       --time=01:00:00 \
       --wrap="source ${ENV_SETUP} && ${ENVS}mpirun ${VENV_PY} ${SCRIPT_DIR}/tier_baseline.py --tier ${TIER} --exp ${EXP} --run ${RUN} --window ${WINDOW} --csv ${CSV} ${EXTRA}"
