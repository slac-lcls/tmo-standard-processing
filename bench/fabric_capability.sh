#!/bin/bash
# Can the 100GbE E810 link do better than single stream TCP for MPI?
echo "=== JobID $SLURM_JOB_ID on: $SLURM_JOB_NODELIST"
source /sdf/group/lcls/ds/tools/tmo/setup_env.sh
PY=/sdf/group/lcls/ds/tools/tmo/venv/bin/python
DIAG=/sdf/scratch/users/a/ajshack/dev/tmo-standard-processing/bench/mpi_diag.py

echo "=== irdma driver availability"
srun -N2 --ntasks-per-node=1 bash -c 'echo "--- $(hostname)"; modinfo -F description irdma 2>&1 | head -1; ls /sys/class/infiniband 2>&1; ls /dev/infiniband 2>&1'

echo "=== libfabric providers visible to the conda env"
command -v fi_info && fi_info -l 2>&1 | head -15 || echo "fi_info not found"

echo "=== single pair baseline (1 rank per node)"
mpirun -np 2 --map-by ppr:1:node $PY $DIAG 2>&1 | tail -4

for NP in 2 4 8; do
echo "=== aggregate bandwidth: $NP concurrent cross node pairs"
mpirun -np $((NP*2)) --map-by ppr:$NP:node $PY /sdf/scratch/users/a/ajshack/dev/tmo-standard-processing/bench/mpi_manypair.py 2>&1 | tail -2
done

echo "=== ofi btl attempt"
timeout 120 mpirun -np 2 --map-by ppr:1:node --mca pml ob1 --mca btl self,ofi $PY $DIAG 2>&1 | tail -6
echo "=== cm/ofi mtl attempt"
timeout 120 mpirun -np 2 --map-by ppr:1:node --mca pml cm --mca mtl ofi $PY $DIAG 2>&1 | tail -6
