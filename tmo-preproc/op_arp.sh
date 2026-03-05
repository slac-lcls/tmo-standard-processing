#!/bin/bash

# Load conda environment
source /sdf/group/lcls/ds/ana/sw/conda2/manage/bin/psconda.sh

while getopts e:r:c: flag
do
	case "${flag}" in
		e) EXPERIMENT=${OPTARG};;
		r) RUN_NUM=${OPTARG};;
		c) CONFIG=${OPTARG};;
	esac
done

# Define parameters
ABS_PATH="/sdf/data/lcls/ds/tmo/${EXPERIMENT}"

if [[ ${PWD} == "${ABS_PATH}/results/tmo-preproc/" ]]; then
    echo "You are in the experimental preprocessing directory."
    py_file="${ABS_PATH}/results/tmo-preproc/op.py"
	py_file_scan="${ABS_PATH}/results/tmo-preproc/${CONFIG}.py"

else
    echo "You are in the directory ${PWD}"
    py_file="${PWD}/op.py"
    py_file_scan="${PWD}/${CONFIG}.py"
fi

echo "experiment = $EXPERIMENT"
echo "run number = $RUN_NUM"
echo "configuration = $CONFIG"

# # Submit the job
echo "Submitting python file ${py_file} with configuration $CONFIG"
 
 JOBID1=$(sbatch --nodes=5 --ntasks-per-node=50 \
         --parsable \
         --output="${ABS_PATH}/scratch/preproc/logs/op_${RUN_NUM}_${CONFIG}_%j.log" \
         --error="${ABS_PATH}/scratch/preproc/logs/op_${RUN_NUM}_${CONFIG}_%j.err" \
         --partition=milano \
 		 --account=lcls:$EXPERIMENT \
 		 --wrap="mpirun python ${py_file} -r \"$RUN_NUM\" -e \"$EXPERIMENT\" -c \"$CONFIG\"")
 
 sbatch --output="${ABS_PATH}/scratch/preproc/logs/${RUN_NUM}_${CONFIG}_%j.log" \
         --error="${ABS_PATH}/scratch/preproc/logs/${RUN_NUM}_${CONFIG}_%j.err" \
         --account=lcls:$EXPERIMENT \
         --partition=milano \
         --dependency=afterok:${JOBID1} \
         --kill-on-invalid-dep=yes \
         --wrap="python ${py_file_scan} -r \"$RUN_NUM\" -e \"$EXPERIMENT\" -c \"$CONFIG\""
 

echo "Submitted batch job ${JOBID1}"
