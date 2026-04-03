#!/bin/bash

source /sdf/group/lcls/ds/ana/sw/conda2/manage/bin/psconda.sh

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
py_file="${SCRIPT_PATH}/op.py"
py_file_scan="${SCRIPT_PATH}/op_arp_elog.py"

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
echo "Submitting python file ${py_file} with configuration $CONFIG"

JOBID1=$(sbatch --nodes=$NODES_NUM --ntasks-per-node=$TASKS_PER_NODE \
         --parsable \
         --output="${LOG_PATH}/op_${RUN_NUM}_${CONFIG}_%j.log" \
         --error="${LOG_PATH}/op_${RUN_NUM}_${CONFIG}_%j.err" \
         --partition=milano \
 		 --account=lcls:$EXPERIMENT \
            $RESERVATION_OPT \
 		 --wrap="mpirun python ${py_file} -r \"$RUN_NUM\" -e \"$EXPERIMENT\" -c \"$CONFIG\" -l \"$LIVE_MODE\"")

JOBID2=$( sbatch --output="${LOG_PATH}/op_${RUN_NUM}_${CONFIG}_%j.log" \
         --parsable \
         --error="${LOG_PATH}/op_${RUN_NUM}_${CONFIG}_%j.err" \
         --account=lcls:$EXPERIMENT \
         --partition=milano \
         --dependency=afterok:${JOBID1} \
         --kill-on-invalid-dep=yes \
            $RESERVATION_OPT \
         --wrap="python ${py_file_scan} -r \"$RUN_NUM\" -e \"$EXPERIMENT\" -c \"$CONFIG\"")


echo "Submitted batch job ${JOBID1}"
