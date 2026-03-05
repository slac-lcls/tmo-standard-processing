#!/bin/bash

# Load conda environment
source /sdf/group/lcls/ds/ana/sw/conda2/manage/bin/psconda.sh

# Define parameters
ABS_PATH=${PWD}

# Submit the job
sbatch --nodes=2 --ntasks-per-node=40 \
       --output="${ABS_PATH}/arp_example_${RUN_NUM}_%j.log" \
       --account=lcls:tmo101347625 \
       --reservation=lcls:earlyscience \
       --partition=milano \
       --wrap="mpirun python ${ABS_PATH}/paddle_timing_preproc_tab.py -r \"$RUN_NUM\" -c \"$@\""
