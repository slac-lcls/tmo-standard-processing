#!/bin/bash

r_flag=''
w_flag=''
verbose='false'

print_usage() {
  printf "Usage: sbatch dream_preproc_tab.sh -r [run number]
  Optional args: -w [save waveform flag]
      Default 0, to save waveforms, set to 0."
}

while getopts 'r:wv' flag; do
  case "${flag}" in
    r) r_flag="${OPTARG}";;   
    w) w_flag="-w" ;;
    v) verbose='true' ;;
    *) print_usage
       exit 1 ;;
  esac
done

# echo $@
echo $r_flag
echo $w_flag

# Change output for experiment
sbatch --output=/sdf/scratch/lcls/ds/tmo/tmo101347825/scratch/preproc/logs/log_${r_flag}_%A.log dream_preproc_tab_backend.sh ${r_flag} ${w_flag}
