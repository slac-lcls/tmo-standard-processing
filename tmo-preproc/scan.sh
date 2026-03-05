#!/bin/bash

base_path=/sdf/data/lcls/ds/tmo/tmol1030922/scratch/op/log
r=$1
#Erik was here

# nd=$2

for s in {7..16}
do
    # scancel $i
    # touch $base_path/run${r}s${s}.log
    log=$base_path/run${r}s${s}.log
    sbatch --job-name=r${r}s${s} --output=$log ops_mbesFZP.sh -r $r -d 1 -s $s -g 0 --goose-code=273
done
