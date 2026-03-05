#!/bin/bash

r_flag=''
w_flag=''
verbose='false'

print_usage() {
  printf "Usage: sbatch preproc_tab.sh -r [run number]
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
sbatch --output=${PWD}/logs/log_${r_flag}_%A.log paddle_timing_preproc_tab_backend.sh ${r_flag} ${w_flag}