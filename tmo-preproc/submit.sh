#!/bin/bash
# Unified launcher for TMO preprocessing jobs.
# Usage:
#   ./submit.sh -m op  -e <exp> -r <run> -c <config> [-R True] [-l True] [-n nodes] [-t tasks]
#   ./submit.sh -m tab -e <exp> -r <run> -c <config> [-R True] [-l True] [-n nodes] [-t tasks]

MODE="op"   # default

while getopts m:e:r:c:R:l:n:t: flag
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
    esac
done

NODES_NUM=${NODES_NUM:-1}
TASKS_PER_NODE=${TASKS_PER_NODE:-10}

SCRIPT_PATH=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )

# ---- mode-specific settings ------------------------------------------------
case "${MODE}" in
    op)
        py_file="${SCRIPT_PATH}/op.py"
        LOG_PREFIX="op_${RUN_NUM}_${CONFIG}"
        ;;
    tab)
        py_file="${SCRIPT_PATH}/tab.py"
        LOG_PREFIX="preproc_${RUN_NUM}_${CONFIG}"
        ;;
    *)
        echo "ERROR: unknown mode '${MODE}' (expected 'op' or 'tab')"
        exit 1
        ;;
esac

VENV_PY="/sdf/group/lcls/ds/tools/tmo/venv/bin/python"
ENV_SETUP="/sdf/group/lcls/ds/tools/tmo/setup_env.sh"
LOG_PATH="/sdf/data/lcls/ds/tmo/${EXPERIMENT}/scratch/${MODE}/logs"

echo "Mode:          ${MODE}"
echo "Script path:   ${SCRIPT_PATH}"
echo "Python file:   ${py_file}"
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

# ---- log directory ---------------------------------------------------------
if [ ! -d "$LOG_PATH" ]; then
    echo "$LOG_PATH does not exist. Creating it."
    mkdir -p -m 777 "$LOG_PATH"
else
    echo "Saving log files to $LOG_PATH"
fi

# ---- submit ----------------------------------------------------------------
echo "Submitting ${py_file} with configuration ${CONFIG}"

JOBID1=$(sbatch --nodes=$NODES_NUM --ntasks-per-node=$TASKS_PER_NODE \
         --parsable \
         --output="${LOG_PATH}/${LOG_PREFIX}_%j.log" \
         --error="${LOG_PATH}/${LOG_PREFIX}_%j.err" \
         --partition=milano \
         --account=lcls:$EXPERIMENT \
         $RESERVATION_OPT \
         --wrap="source ${ENV_SETUP} && ${LIVE_ENV}mpirun ${VENV_PY} ${py_file} -r \"$RUN_NUM\" -e \"$EXPERIMENT\" -c \"$CONFIG\" -l \"$LIVE_MODE\"")