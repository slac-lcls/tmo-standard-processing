# Source - https://stackoverflow.com/a/8880633
# Posted by anubhava, modified by community. See post 'Timeline' for change history
# Retrieved 2026-04-20, License - CC BY-SA 4.0
echo "Running"
if [ $# -eq 0 ]; then
    echo "Usage: $0 <experiment> [experiment ...]"
    exit 1
fi

for i in "$@"
do
   echo "making directories for $i"
   mkdir -p -m 777 /sdf/data/lcls/ds/tmo/${i}/hdf5/smalldata/op
   mkdir -p -m 777 /sdf/data/lcls/ds/tmo/${i}/hdf5/smalldata/preproc
   mkdir -p -m 777 /sdf/data/lcls/ds/tmo/${i}/results/scantab
   mkdir -p -m 777 /sdf/scratch/lcls/ds/tmo/${i}/scratch/logs/op
   mkdir -p -m 777 /sdf/scratch/lcls/ds/tmo/${i}/scratch/logs/tab
done
