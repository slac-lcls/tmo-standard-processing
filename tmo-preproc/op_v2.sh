#!/bin/bash
source /sdf/group/lcls/ds/ana/sw/conda2/rel/lcls2_092225/setup_env.sh

r_flag=''

print_usage() {
  printf "Usage: sbatch op.sh -r [run number]
  Other args: I WILL FILL THIS OUT LATER."
}

while getopts 'r:' flag; do
  case "${flag}" in
    r) r_flag="${OPTARG}";;
  esac
done

echo $r_flag

# Change output for experiment
sbatch --output=${PWD}/logs/log_op_${r_flag}_%A.log op_backend_v2.sh $@