#!/bin/bash
#SBATCH -t 00:59:59
#SBATCH --mail-type=END
#SBATCH --mail-type=FAIL
#SBATCH --account=lcls:tmo101347625
#SBATCH --ntasks-per-node=40
#SBATCH --nodes=4
#SBATCH --reservation=lcls:earlyscience
#SBATCH --partition=milano

echo $1
echo $2

mpirun python paddle_timing_preproc_tab.py -r $1 $2
