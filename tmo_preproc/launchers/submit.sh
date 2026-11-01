#!/bin/bash
# Unified launcher for TMO preprocessing jobs.
# Usage:
#   ./submit.sh -m <mode>  -e <exp> -r <run> -c <config> [-R True] [-l True] [-n nodes] [-t tasks]
#
# The job runs the launcher as a package module (python -m tmo_preproc.launchers.<mode>)
# with the repo root on PYTHONPATH, so tmo_preproc and tmo_utils both resolve regardless
# of the submitting shell's working directory.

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
         --wrap="source ${ENV_SETUP} && export PYTHONPATH=${REPO_ROOT}:\$PYTHONPATH && ${LIVE_ENV}mpirun ${VENV_PY} -m ${MODULE} -r \"$RUN_NUM\" -e \"$EXPERIMENT\" -c \"$CONFIG\" -l \"$LIVE_MODE\"")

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
