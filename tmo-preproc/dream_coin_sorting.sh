#!/bin/bash

# Load conda environment
source /sdf/group/lcls/ds/ana/sw/conda2/manage/bin/psconda.sh

# Define parameters
ABS_PATH="/sdf/data/lcls/ds/tmo/tmo101347825/results/tmo-preproc"


# Submit the job
sbatch --nodes=5 --ntasks-per-node=120 \
       --output="${ABS_PATH}/arp_example_${RUN_NUM}_%j.log" \
       --account=lcls:tmo101347725 \
       --reservation=lcls:earlyscience \
       --partition=milano \
       --wrap="mpirun python dream_coin_sorting_scan.py -r \"$RUN_NUM\" -c \"$@\""
