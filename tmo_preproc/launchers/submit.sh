#!/bin/bash
# Unified launcher for TMO preprocessing jobs.
# Usage:
#   ./submit.sh -m <mode>  -e <exp> -r <run> -c <config> [-R True] [-l True] [-n nodes] [-t tasks] [-M mem-per-node] [launcher args]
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

while getopts m:e:r:c:R:l:n:t:M: flag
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

VENV_PY="${VENV_PY:-/sdf/group/lcls/ds/tools/tmo/venv/bin/python}"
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

echo "Number of nodes: ${NODES_NUM}"
echo "Tasks per node:  ${TASKS_PER_NODE}"

# ---- MPI layout check ------------------------------------------------------
# psana's parallel layout is 1 smd0 + PS_EB_NODES EventBuilders + PS_SRV_NODES
# smalldata servers, and every EventBuilder needs at least one BigData worker.
# All configs set PS_EB_NODES=3 and PS_SRV_NODES=3, so a job needs
# 1 + 3 + 3 + 3 = 10 ranks. psana >= 4.3.5 rejects smaller layouts at
# DataSource creation (older releases hung silently). Fail here instead of
# burning a Slurm allocation. Override MIN_RANKS if a config changes the split.
MIN_RANKS=${MIN_RANKS:-10}
TOTAL_RANKS=$(( NODES_NUM * TASKS_PER_NODE ))
if [ "$TOTAL_RANKS" -lt "$MIN_RANKS" ]; then
    echo "ERROR: ${NODES_NUM} node(s) x ${TASKS_PER_NODE} task(s) = ${TOTAL_RANKS} MPI ranks," \
         "but the psana layout (1 smd0 + 3 EB + 3 SRV + >=3 BigData) needs at least ${MIN_RANKS}."
    echo "       Raise -t/-n, or set MIN_RANKS if the config uses different PS_EB_NODES/PS_SRV_NODES."
    exit 1
fi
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
         --account=lcls:$EXPERIMENT \
         --constraint='OS_VER:9.6' \
         $RESERVATION_OPT \
         $MEM_OPT \
         --wrap="source ${ENV_SETUP} && export PYTHONPATH=${REPO_ROOT}:\$PYTHONPATH && ${LIVE_ENV}mpirun ${VENV_PY} -m ${MODULE} -r \"$RUN_NUM\" -e \"$EXPERIMENT\" -c \"$CONFIG\" -l \"$LIVE_MODE\" ${EXTRA_ARGS}")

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
