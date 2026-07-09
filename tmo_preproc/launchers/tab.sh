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
MODULE="tmo_preproc.launchers.tab"

echo "Script path: ${SCRIPT_PATH}"

echo "experiment: $EXPERIMENT"
echo "run number: $RUN_NUM"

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

LOG_PATH="/sdf/scratch/lcls/ds/tmo/${EXPERIMENT}/scratch"

# # Submit the job
echo "Submitting module ${MODULE} (code root: ${REPO_ROOT})"

JOBID1=$(sbatch --nodes=$NODES_NUM --ntasks-per-node=$TASKS_PER_NODE \
      --parsable \
      --output="${LOG_PATH}/preproc_${RUN_NUM}_%j.log" \
      --error="${LOG_PATH}/preproc_${RUN_NUM}_%j.err" \
      --partition=milano \
      --account=lcls:$EXPERIMENT \
        $RESERVATION_OPT \
      --wrap="source /sdf/group/lcls/ds/tools/tmo/setup_env.sh
              export PYTHONPATH=${REPO_ROOT}:\$PYTHONPATH
              mpirun /sdf/group/lcls/ds/tools/tmo/venv/bin/python -m ${MODULE} -r \"$RUN_NUM\" -e \"$EXPERIMENT\" -c \"$CONFIG\" -l \"$LIVE_MODE\"")


echo "Submitted batch job ${JOBID1}"
