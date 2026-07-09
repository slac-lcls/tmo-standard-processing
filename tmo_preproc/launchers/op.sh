#!/bin/bash

while getopts e:r:c:R:l:n:t: flag
do
        case "${flag}" in
                e) EXPERIMENT=${OPTARG};;
                r) RUN_NUM=${OPTARG};;
                c) CONFIG=${OPTARG};;
                R) ON_RESERVATION=${OPTARG};;
                l) LIVE_MODE=${OPTARG};;
                n) NODES_NUM=${OPTARG};;
                t) TASKS_PER_NODE=${OPTARG};;
        esac
done

NODES_NUM=${NODES_NUM:-5}
TASKS_PER_NODE=${TASKS_PER_NODE:-50}

# Define parameters

SCRIPT_PATH=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
REPO_ROOT=$( cd -- "${SCRIPT_PATH}/../.." &> /dev/null && pwd )
MODULE="tmo_preproc.launchers.op"

echo "Script path: ${SCRIPT_PATH}"

echo "experiment: $EXPERIMENT"
echo "run number: $RUN_NUM"
echo "configuration: $CONFIG"

if [ "$ON_RESERVATION" = "True" ]; then
    echo "Running on reservation"
    RESERVATION_OPT="--reservation=lcls:onshift"
else
    echo "Running on regular queue"
    RESERVATION_OPT=""
fi

if [ "$LIVE_MODE" = "True" ]; then
    echo "Running in live mode"
    export SIT_PSDM_DATA=/sdf/data/lcls/drpsrcf/ffb
else
    echo "Running in non-live mode"
fi

echo "Number of nodes: $NODES_NUM"
echo "Tasks per node: $TASKS_PER_NODE"

LOG_PATH="/sdf/data/lcls/ds/tmo/${EXPERIMENT}/scratch/op/logs"

if [ ! -d "$LOG_PATH" ]; then

    echo "$LOG_PATH does not exist. Creating it."
    mkdir -p -m 777 "$LOG_PATH"
else
    echo "Saving log files to $LOG_PATH "
fi

# # Submit the job
echo "Submitting module ${MODULE} (code root: ${REPO_ROOT}) with configuration $CONFIG"
 
JOBID1=$(sbatch --nodes=$NODES_NUM --ntasks-per-node=$TASKS_PER_NODE \
         --parsable \
         --output="${LOG_PATH}/op_${RUN_NUM}_${CONFIG}_%j.log" \
         --error="${LOG_PATH}/op_${RUN_NUM}_${CONFIG}_%j.err" \
         --partition=milano \
         --account=lcls:$EXPERIMENT \
            $RESERVATION_OPT \
                 --wrap="source /sdf/group/lcls/ds/tools/tmo/setup_env.sh &&
                        export PYTHONPATH=${REPO_ROOT}:\$PYTHONPATH &&
                        mpirun /sdf/group/lcls/ds/tools/tmo/venv/bin/python -m ${MODULE} -r \"$RUN_NUM\" -e \"$EXPERIMENT\" -c \"$CONFIG\" -l \"$LIVE_MODE\"")

echo "Submitted batch job ${JOBID1}"
