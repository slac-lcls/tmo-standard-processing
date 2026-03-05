#!/bin/bash

# Load conda environment
source /sdf/group/lcls/ds/ana/sw/conda2/manage/bin/psconda.sh

# Define parameters
ABS_PATH="/sdf/data/lcls/ds/tmo/${EXPERIMENT}"

echo $RUN_NUM
echo $EXPERIMENT
echo $ABS_PATH

# # Submit the job
echo Submitting

sbatch --nodes=1 \
       --output="${ABS_PATH}/scratch/op/logs/op_tab_plotting_${RUN_NUM}_%j.log" \
       --account=lcls:$EXPERIMENT \
       --reservation=lcls:earlyscience \
       --partition=milano \
       --wrap="mpirun python ${ABS_PATH}/results/tmo-preproc/op_tab_plotting.py -r \"$RUN_NUM\" -e \"$EXPERIMENT\""

echo Submitted
