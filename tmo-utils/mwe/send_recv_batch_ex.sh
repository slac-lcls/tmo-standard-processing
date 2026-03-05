#!/bin/bash
source /sdf/group/lcls/ds/ana/sw/conda2/manage/bin/psconda.sh
base_path=/cds/home/i/isele/ex_scripts # changeme - where is the preproc.py file
script=$base_path/send_recv_batch_ex.py # changeme
log=$base_path/logs/output0.log # 

if [ -z "$2" ]
then
    n_nodes=2
else
    n_nodes=$2
fi

if [ -z "$3" ]
then
    tasks_per_node=16 #I think there are 16 procs per node for the feh queues, 64 for the ffb and 12 for the 'old' psana qs
else
    tasks_per_node=$3
fi

echo $log
echo $script

sbatch -p milano -N $n_nodes --ntasks-per-node $tasks_per_node --output $log --wrap="mpirun python $script"