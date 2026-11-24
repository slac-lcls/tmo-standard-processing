#!/bin/bash
# Unified launcher for TMO preprocessing jobs.
# Usage:
#   ./submit.sh -m <mode>  -e <exp> -r <run> -c <config> [-R True] [-l True] [-n nodes] [-t tasks] [-M mem-per-node]
#               [-A account] [-x exclude-nodes] [launcher args]
#
# -A charges another Slurm account (benchmarks use lcls:data, see bench/README.md);
# -x is passed to sbatch --exclude, for repeating a measurement on nodes that
# have not read the run yet. The job log starts and ends with a JOB line
# (job id, layout, node list, epoch seconds) so a rate can be tied to where
# and when it was measured.
#
# Any long option (e.g. --max_events 50000) and everything after it is passed
# through to the python launcher unchanged. Put short flags first.
#
# The job runs the launcher as a package module (python -m tmo_preproc.launchers.<mode>)
# with the repo root on PYTHONPATH, so tmo_preproc and tmo_utils both resolve regardless
# of the submitting shell's working directory.

MODE="op"   # default

# Long options (e.g. --max_events 50000), and anything after a bare --, are
# passed through to the python launcher verbatim. They must be split off
# before getopts runs: getopts mangles --max_events into -m ax_events.
PASS=()
SHORT=()
while [ $# -gt 0 ]; do
    if [ "$1" = "--" ]; then
        shift; PASS=("$@"); break
    elif [[ "$1" == --* ]]; then
        PASS=("$@"); break
    else
        SHORT+=("$1"); shift
    fi
done
set -- "${SHORT[@]}"
EXTRA_ARGS="${PASS[*]}"

while getopts m:e:r:c:R:l:n:t:M:A:x: flag
do
    case "${flag}" in
        m) MODE=${OPTARG};;
        e) EXPERIMENT=${OPTARG};;
        r) RUN_NUM=${OPTARG};;
        c) CONFIG=${OPTARG};;
        R) ON_RESERVATION=${OPTARG};;
        l) LIVE_MODE=${OPTARG};;
        n) NODES_NUM=${OPTARG};;
        t) TASKS_PER_NODE=${OPTARG};;
        M) MEM_PER_NODE=${OPTARG};;
        A) ACCOUNT=${OPTARG};;
        x) EXCLUDE_NODES=${OPTARG};;
    esac
done

# Normalize -l so the SIT_PSDM_DATA switch below and the -l the launcher
# receives always agree. Truthy spellings must stay in sync with the
# live_mode parser in configs/config_utils.py; anything else means off.
case "$(printf '%s' "${LIVE_MODE:-}" | tr '[:upper:]' '[:lower:]')" in
    true|1|yes) LIVE_MODE="True" ;;
    *)          LIVE_MODE="" ;;
esac

NODES_NUM=${NODES_NUM:-1}
# 100 tasks per node is the measured cross instrument sweet spot on milano
# (MBES peaks near 40 and degrades slowly past it, MRCO keeps gaining to 100).
# Prefer one node: multi node MPI jobs cap around 12 kHz total on this fabric.
TASKS_PER_NODE=${TASKS_PER_NODE:-100}

# Without -M, Slurm grants the partition default (4 GB per CPU on milano, so
# ~40 GB/node at 10 tasks). Heavily binned/folded op jobs hold the accumulator
# on every rank and get OOM-killed with nothing in the .log/.err -- pass e.g.
# -M 200G if op.py's preflight estimate warns.
MEM_OPT=""
if [ -n "$MEM_PER_NODE" ]; then
    echo "Requesting memory per node: ${MEM_PER_NODE}"
    MEM_OPT="--mem=${MEM_PER_NODE}"
fi

SCRIPT_PATH=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
REPO_ROOT=$( cd -- "${SCRIPT_PATH}/../.." &> /dev/null && pwd )

# ---- mode-specific settings ------------------------------------------------
case "${MODE}" in
    op)
        MODULE="tmo_preproc.launchers.op"
        LOG_PREFIX="op_${RUN_NUM}"
        ;;
    tab)
        MODULE="tmo_preproc.launchers.tab"
        LOG_PREFIX="preproc_${RUN_NUM}"
        ;;
    *)
        echo "ERROR: unknown mode '${MODE}' (expected 'op' or 'tab')"
        exit 1
        ;;
esac

# The shared env activates venv313 (python 3.13, matching the current psana release);
# the old py3.9 venv can no longer import psana. Override with VENV_PY=... if needed.
VENV_PY="${VENV_PY:-/sdf/group/lcls/ds/tools/tmo/venv313/bin/python}"
ENV_SETUP="${ENV_SETUP:-/sdf/group/lcls/ds/tools/tmo/setup_env.sh}"

LOG_PATH="/sdf/data/lcls/ds/tmo/${EXPERIMENT}/scratch/${MODE}"

echo "Env setup:     ${ENV_SETUP}"
echo "Python:        ${VENV_PY}"

echo "Mode:          ${MODE}"
echo "Script path:   ${SCRIPT_PATH}"
echo "Code root:     ${REPO_ROOT}"
echo "Python module: ${MODULE}"
echo "experiment:    ${EXPERIMENT}"
echo "run number:    ${RUN_NUM}"
echo "configuration: ${CONFIG}"

# ---- reservation -----------------------------------------------------------
if [ "$ON_RESERVATION" = "True" ]; then
    echo "Running on reservation"
    RESERVATION_OPT="--reservation=lcls:onshift"
else
    echo "Running on regular queue"
    RESERVATION_OPT=""
fi

# ---- live mode -------------------------------------------------------------
# Set inside the wrap (not the launcher shell) so it reaches the compute node.
if [ "$LIVE_MODE" = "True" ]; then
    echo "Running in live mode"
    LIVE_ENV="export SIT_PSDM_DATA=/sdf/data/lcls/drpsrcf/ffb && "
else
    echo "Running in non-live mode"
    LIVE_ENV=""
fi

ACCOUNT=${ACCOUNT:-lcls:$EXPERIMENT}
EXCLUDE_OPT=""
if [ -n "$EXCLUDE_NODES" ]; then
    EXCLUDE_OPT="--exclude=${EXCLUDE_NODES}"
    echo "Excluding nodes: ${EXCLUDE_NODES}"
fi

echo "Account:         ${ACCOUNT}"
echo "Number of nodes: ${NODES_NUM}"
echo "Tasks per node:  ${TASKS_PER_NODE}"
if [ -n "$EXTRA_ARGS" ]; then
    echo "Passthrough args: ${EXTRA_ARGS}"
fi

# ---- log directory ---------------------------------------------------------
if [ ! -d "$LOG_PATH" ]; then
    echo "$LOG_PATH does not exist. Creating it."
    mkdir -p -m 777 "$LOG_PATH"
else
    echo "Saving log files to $LOG_PATH"
fi

# ---- submit ----------------------------------------------------------------
echo "Submitting ${MODULE} with configuration ${CONFIG}"

JOBID1=$(sbatch --nodes=$NODES_NUM --ntasks-per-node=$TASKS_PER_NODE \
         --parsable \
         --output="${LOG_PATH}/${LOG_PREFIX}_%j.log" \
         --error="${LOG_PATH}/${LOG_PREFIX}_%j.err" \
         --partition=milano \
		 --mem=0 \
         --account=$ACCOUNT \
         --constraint='OS_VER:9.6' \
         $RESERVATION_OPT \
         $MEM_OPT \
         $EXCLUDE_OPT \
         --wrap="echo JOB \$SLURM_JOB_ID nodes=\$SLURM_JOB_NUM_NODES tasks/node=\$SLURM_NTASKS_PER_NODE nodelist=\$SLURM_JOB_NODELIST start=\$(date +%s) && source ${ENV_SETUP} && export PYTHONPATH=${REPO_ROOT}:\$PYTHONPATH && ${LIVE_ENV}mpirun ${VENV_PY} -m ${MODULE} -r \"$RUN_NUM\" -e \"$EXPERIMENT\" -c \"$CONFIG\" -l \"$LIVE_MODE\" ${EXTRA_ARGS}; rc=\$?; echo JOB \$SLURM_JOB_ID end=\$(date +%s) exit=\$rc; exit \$rc")

# if [ "$MODE" = "op" ]; then
#     sbatch --nodes=1 --ntasks-per-node=1 \
#            --parsable \
#            --output="${LOG_PATH}/${LOG_PREFIX}_plot_%j.log" \
#            --error="${LOG_PATH}/${LOG_PREFIX}_plot_%j.err" \
#            --partition=milano \
#            --account=lcls:$EXPERIMENT \
#            $RESERVATION_OPT \
#            --dependency=afterok:${JOBID1} \
#            --wrap="source ${ENV_SETUP} && export PYTHONPATH=${REPO_ROOT}:\$PYTHONPATH && ${LIVE_ENV} ${VENV_PY} -m tmo_preproc.launchers.op_elog -r \"$RUN_NUM\" -e \"$EXPERIMENT\" -c \"$CONFIG\" -l \"$LIVE_MODE\""

#     echo "Submitted elog plotting"
# fi

echo "Submitted batch job ${JOBID1}"
