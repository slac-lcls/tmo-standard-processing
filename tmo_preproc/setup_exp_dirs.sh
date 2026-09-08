# Source - https://stackoverflow.com/a/8880633
# Posted by anubhava, modified by community. See post 'Timeline' for change history
# Retrieved 2026-04-20, License - CC BY-SA 4.0

## declare an array variable
declare -a arr=("tmo101584326" "tmo101637126" "tmo101630126" "tmo101633126" "tmo101633026" "tmo101628526" "tmo101582226")

## loop through above array (quotes are important if your elements may contain spaces)
for i in "${arr[@]}"
do
   echo "making directories for $i"

   mkdir -p -m 777 /sdf/data/lcls/ds/tmo/${i}/hdf5/smalldata/op

   mkdir -p -m 777 /sdf/data/lcls/ds/tmo/${i}/hdf5/smalldata/preproc

   mkdir -p -m 777 /sdf/data/lcls/ds/tmo/${i}/results/scantab
done

# You can access them using echo "${arr[0]}", "${arr[1]}" also
