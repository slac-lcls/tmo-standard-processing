#!/bin/bash
#SBATCH -t 47:59:59
#SBATCH --mail-type=END
#SBATCH --mail-type=FAIL
#SBATCH --account=lcls:tmol1043723
#SBATCH --ntasks-per-node=32
#SBATCH --nodes=2
#SBATCH --mem 0
#SBATCH --partition=milano


mpirun python test_fzpproc.py
