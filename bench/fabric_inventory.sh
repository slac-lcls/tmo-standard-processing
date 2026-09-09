#!/bin/bash
# Hardware level fabric inventory: what does the node actually have,
# independent of what the psana conda env's MPI/UCX can see.
echo "=== JobID $SLURM_JOB_ID on: $SLURM_JOB_NODELIST"
run_on_all() {
  srun -N $SLURM_JOB_NUM_NODES --ntasks-per-node=1 bash -c "$1" 2>&1
}

echo "=== RDMA device nodes and sysfs"
run_on_all 'echo "--- $(hostname)"; ls /sys/class/infiniband 2>&1; ls /dev/infiniband 2>&1'

echo "=== network interfaces"
run_on_all 'echo "--- $(hostname)"; ip -br link | grep -v "lo\|virbr\|docker"'

echo "=== NIC hardware (lspci)"
run_on_all 'echo "--- $(hostname)"; lspci 2>/dev/null | grep -iE "ethernet|infiniband|mellanox|network" '

echo "=== link speed of the data interface"
run_on_all 'echo "--- $(hostname)"; for i in $(ls /sys/class/net | grep -vE "lo|virbr|docker"); do echo "$i: speed=$(cat /sys/class/net/$i/speed 2>/dev/null) Mb/s carrier=$(cat /sys/class/net/$i/carrier 2>/dev/null) driver=$(readlink /sys/class/net/$i/device/driver 2>/dev/null | xargs basename 2>/dev/null)"; done'

echo "=== system UCX or verbs tools outside the conda env"
run_on_all 'echo "--- $(hostname)"; for t in ucx_info ibv_devinfo ibstat ib_write_bw; do command -v $t || echo "$t: not found"; done; ls /usr/lib64/libibverbs* 2>&1 | head -2'

echo "=== conda env UCX build configuration"
source /sdf/group/lcls/ds/tools/tmo/setup_env.sh >/dev/null 2>&1
command -v ucx_info && ucx_info -v 2>&1 | head -12

echo "=== modules available (MPI stacks outside conda)"
bash -lc 'module avail 2>&1 | grep -iE "mpi|ucx" | head -10' 2>/dev/null || echo "no module system"
