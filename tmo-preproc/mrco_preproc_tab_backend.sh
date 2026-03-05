#!/bin/bash
#SBATCH -t 00:30:00
#SBATCH --mail-type=END
#SBATCH --mail-type=FAIL
#SBATCH --account=lcls:tmol1045823
#SBATCH --ntasks-per-node=60
#SBATCH --nodes=5
#SBATCH --partition=milano

echo $1
echo $2

mpirun python mrco_preproc_tab.py -r $1 $2
