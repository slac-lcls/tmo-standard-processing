#!/bin/bash
#SBATCH -t 47:59:59
#SBATCH --mail-type=END
#SBATCH --mail-type=FAIL
#SBATCH --mail-user=jwang9@slac.stanford.edu
#SBATCH --account=lcls:tmol1030922
#SBATCH --ntasks-per-node=16

base_path=/sdf/data/lcls/ds/tmo/tmol1030922/scratch/op/log

mpirun python ops_mbesFZP.py --preview -r $1 -d 1 -s 0 -g 0 --goose-code=273 > $base_path/preview$1.log