#!/bin/bash
#SBATCH -t 47:59:59
#SBATCH --mail-type=END
#SBATCH --mail-type=FAIL
#SBATCH --account=lcls:tmo101347725
#SBATCH --ntasks-per-node=60
#SBATCH --nodes=3
#SBATCH --output=/sdf/home/k/kborne/dev/tmo-preproc/logs/log_{$r_flag}_bkend_%A.log
#SBATCH --reservation=lcls:earlyscience
#SBATCH --partition=milano

echo $1
echo $2

mpirun python dream_preproc_tab.py -r $1 $2
