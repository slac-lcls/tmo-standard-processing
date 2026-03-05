# inadventently changed this for LV41 data on 20211207, tried to change it all back and think I caught everything but if anything is strange in here that's probably the root!
import subprocess
import requests
import time
import os

print("Start!")

dir_path = os.path.dirname(os.path.realpath(__file__))

sh_file = "preproc_tab.sh"

def is_run_saved(run, exp):
    try:
        location = "SLAC"
        url = f"https://pswww.slac.stanford.edu/ws/lgbk/lgbk/{exp}/ws/{run}/files_for_live_mode_at_location?location=S3DF"
        r = requests.get(url, params={"location": location})
        data = r.json()
        if data['success']:
            return True
        else:
            return False
    except: #if it doesn't exist it throws an error
        return False
    
def submit_bjob(run, sh_file=sh_file, sh_folder=dir_path):
    
    cmd = [sh_folder+'/'+sh_file,'-r',str(run)] # removed the 'sbatch' here because it weirdly started submitting to 
    print(cmd)
    # psanagpuq on 20210510
    call = subprocess.run(cmd, stdout=subprocess.PIPE, text=True, cwd=sh_folder)
    print(call.stdout)
    

def submit_opLXTTTCjob(run, exp, suffix='v0'):
    cmd = ["sbatch", 
          # f"--account=lcls:{exp}",
           f"--output={OPLOG_DIR}/r{run}_{suffix}_%A.log",
           f"--job-name=op_{run}",
           "ops_mbesFZP.sh", 
           "-r", str(run), "-n", "-1",
           f"--suffix={suffix}"] # -n -1 for reading scantab.h5
    call =subprocess.run(cmd, stdout=subprocess.PIPE, text=True)
    print(call.stdout)
    return

EXPNAME='tmo100850024' #changeme
run = 351#changeme
run_stop = 355 #changeme

RUN_MBESxFZP = True
OPLOG_DIR = f"/sdf/data/lcls/ds/tmo/{EXPNAME}/scratch/op/log"
os.makedirs(OPLOG_DIR, exist_ok=True)

print("Now looking for run %d" % run, end='')
while run <= run_stop:
    if is_run_saved(run, EXPNAME):
        print('\n run %i good!\n'%run, flush=True)
        #submit_bjob(run)
        if RUN_MBESxFZP:
            submit_opLXTTTCjob(run, EXPNAME,suffix='')
        run += 1
        print("Now looking for run %d" % run, end='', flush=True)
    else:
        print(".", end='', flush=True)
        time.sleep(10)
