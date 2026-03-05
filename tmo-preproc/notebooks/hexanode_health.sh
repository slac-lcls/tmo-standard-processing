#!/bin/bash

# Load conda environment
source /sdf/group/lcls/ds/ana/sw/conda2/manage/bin/psconda.sh

# Define parameters
ABS_PATH="/sdf/data/lcls/ds/tmo/tmo101347625/results/tmo-preproc"

# Submit the job
sbatch --nodes=5 --ntasks-per-node=50 \
       --output="${ABS_PATH}/arp_example_${RUN_NUM}_%j.log" \
       --account=lcls:tmo101347625 \
       --reservation=lcls:earlyscience \
       --partition=milano \
       --wrap="mpirun python ${ABS_PATH}/mrco_preproc_tab.py -r \"$RUN_NUM\" -c \"$@\""
