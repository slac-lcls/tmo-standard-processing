#!/bin/bash

#SBATCH -t 14:49:59
#SBATCH --account=lcls:tmo101235825
##SBATCH --reservation=lcls:earlyscience
#SBATCH --ntasks-per-node=8
## If encounter the following error, change to --ntasks-per-node=8
### "Primary job  terminated normally, but 1 process returned
### a non-zero exit code. Per user-direction, the job has been aborted."
#SBATCH --nodes=5
#SBATCH --mem 0
#SBATCH --partition=milano
# Configure psana2 parallelization
# Uncomment following line to enable running SMD0 on dedicated node
# source setup_hosts_openmpi.sh

# source /sdf/group/lcls/ds/ana/sw/conda2/rel/lcls2_092225/setup_env.sh

python3 op_memory_check.py $@
return_code=$?

if [ $return_code = 0 ]; then
    mpirun python op_v2.py $@
    # python3 op_elog.py $@

else
    exit $return_code
    
fi
