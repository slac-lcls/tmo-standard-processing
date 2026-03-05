#!/bin/bash
#SBATCH -t 00:59:59
#SBATCH --mail-type=END
#SBATCH --mail-type=FAIL
#SBATCH --account=lcls:tmol1034324
#SBATCH --ntasks-per-node=32
#SBATCH --nodes=2
##SBATCH --reservation=lcls:earlyscience
#SBATCH --partition=milano

echo $1
echo $2

mpirun python preproc_tab.py -r $1 $2
