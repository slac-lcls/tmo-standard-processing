#!/bin/bash

# Load conda environment
source /sdf/group/lcls/ds/ana/sw/conda2/manage/bin/psconda.sh

# Define parameters
ABS_PATH="/sdf/data/lcls/ds/tmo/tmo101234325/results/tmo-preproc"


# Submit the job
sbatch --output="${ABS_PATH}/hexanode_health_${RUN_NUM}_%j.log" \
       --wrap="python hexanode_health_elog.py -r \"$RUN_NUM\" -c \"$@\""
