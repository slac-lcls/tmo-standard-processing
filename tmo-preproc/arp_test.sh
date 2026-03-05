#!/bin/bash

# Load conda environment
source /sdf/group/lcls/ds/ana/sw/conda2/manage/bin/psconda.sh

# Define parameters
ABS_PATH="/sdf/data/lcls/ds/tmo/${EXPERIMENT}"

echo "Starting offline pre-processing for run ${RUN_NUM} in experiment ${EXPERIMENT}..."

# Submit the job



sbatch --nodes=5 --ntasks-per-node=80 \
       --job-name="${RUN_NUM}_${EXPERIMENT}_arp_test_offline" \
       --output="${ABS_PATH}/scratch/preproc/logs/preproc_${RUN_NUM}_%j.log" \
       --account=lcls:${EXPERIMENT} \
       --partition=milano \
       --reservation=lcls:earlyscience \
       --wrap="mpirun python ${ABS_PATH}/results/tmo-preproc/dream_preproc_tab.py -r \"$RUN_NUM\" -c \"$@\""

echo "Job submitted for run ${RUN_NUM}. Check logs for progress."