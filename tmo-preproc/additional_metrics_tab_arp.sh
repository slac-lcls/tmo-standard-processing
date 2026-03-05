#!/bin/bash

# Load conda environment
source /sdf/group/lcls/ds/ana/sw/conda2/manage/bin/psconda.sh

# Define parameters
ABS_PATH="/sdf/data/lcls/ds/tmo/${EXPERIMENT}"

if [[ ${PWD} == "${ABS_PATH}/results/tmo-preproc/" ]]; then
    echo "You are in the experimental preprocessing directory."
    py_file="${ABS_PATH}/results/tmo-preproc/additional_metrics_tab.py"

else
    echo "You are in the directory ${PWD}"
    py_file="${PWD}/additonal_metrics_tab.py"
fi

echo "experiment = \"$EXPERIMENT\""
echo "run number =  \"$RUN_NUM\""

# # Submit the job
echo "Submitting python file ${py_file}"

sbatch --nodes=1 --ntasks-per-node=50 \
       --output="${ABS_PATH}/scratch/preproc/logs/${RUN_NUM}_%j.log" \
       --account=lcls:$EXPERIMENT \
       --partition=milano \
       --wrap="mpirun python ${py_file} -e \"$EXPERIMENT\" -r \"$RUN_NUM\""


echo Submitted
