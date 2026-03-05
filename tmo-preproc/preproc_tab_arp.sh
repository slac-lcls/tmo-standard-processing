#!/bin/bash

# Load conda environment
source /sdf/group/lcls/ds/ana/sw/conda2/manage/bin/psconda.sh

# Define parameters
ABS_PATH="/sdf/data/lcls/ds/tmo/${EXPERIMENT}"

if [[ ${PWD} == "/sdf/home/k/kborne/dev/tmo-preproc" ]]; then
    echo "launching from :  ${PWD}"
    py_file="${PWD}/mrco_preproc_tab.py"
    py_file_scan="${PWD}/data_1d_scan_summary.py"

else
    echo "launching from :  ${PWD}"
	EXECUTE_PATH="/sdf/group/lcls/ds/tools/conda_envs/tmo-preproc"
	py_file="${EXECUTE_PATH}/mrco_preproc_tab.py"
    py_file_scan="${EXECUTE_PATH}/data_1d_scan_summary.py"

fi

echo "experiment = \"$EXPERIMENT\""
echo "run number =  \"$RUN_NUM\""

# # Submit the job
echo "Submitting python file ${py_file}"
echo "Submitting python file for scan ${py_file_scan}"

JOBID1=$(sbatch --nodes=5 --ntasks-per-node=100 \
       --parsable \
       --output="${ABS_PATH}/scratch/preproc/logs/${RUN_NUM}_%j.log" \
       --account=lcls:$EXPERIMENT \
	   --partition=milano \
       --wrap="mpirun python ${py_file}  -r \"$RUN_NUM\" -c \"$@\"")

echo "Submitted batch job ${JOBID1}"

#sbatch --dependency=afterok${JOBID1} \
#       --output="${ABS_PATH}/scratch/preproc/logs/${RUN_NUM}_scan_tab_%j.log" \
#       --account=lcls:$EXPERIMENT \
#	   --partition=milano \
#       --dependency=afterok:${JOBID1} \
#       --kill-on-invalid-dep=yes \ 
#       --wrap="python ${py_file_scan} -r \"$RUN_NUM\" -c \"$@\""

