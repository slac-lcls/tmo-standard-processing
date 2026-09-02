#!/bin/bash
# Cross-node transport forensics: what does OpenMPI actually negotiate?
echo "=== JobID $SLURM_JOB_ID on: $SLURM_JOB_NODELIST"
source /sdf/group/lcls/ds/tools/tmo/setup_env.sh
PY=/sdf/group/lcls/ds/tools/tmo/venv/bin/python
DIAG=/sdf/scratch/users/a/ajshack/dev/tmo-standard-processing/bench/mpi_diag.py

echo "=== ompi_info: available PML/BTL components"
ompi_info 2>/dev/null | grep -E "MCA (pml|btl)" | sort

echo "=== ucx_info -d (devices UCX sees, if ucx present)"
command -v ucx_info >/dev/null && ucx_info -d 2>&1 | grep -E "Transport|Device" | head -20 || echo "ucx_info not found"

echo "=== fabric hardware per node"
srun -N $SLURM_JOB_NUM_NODES --ntasks-per-node=1 bash -c 'echo "--- $(hostname)"; command -v ibstat >/dev/null && ibstat 2>&1 | grep -E "CA .|State|Rate|Link layer" || echo "ibstat not found"; ls /sys/class/infiniband 2>/dev/null || echo "no /sys/class/infiniband"'

echo "=== mpirun with pml/btl verbosity"
mpirun --mca pml_base_verbose 10 --mca btl_base_verbose 30 $PY $DIAG 2>&1 | grep -iE "select|component|btl:|pml:|latency|bandwidth|hosts" | head -40

echo "=== force-exclude tcp btl (fails loudly if tcp was load-bearing)"
timeout 120 mpirun --mca btl ^tcp $PY $DIAG 2>&1 | tail -6
echo "=== exit $?"
