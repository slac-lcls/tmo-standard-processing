import psana as ps
import time
EXPERIMENT='tmo101907427'
RUN_NUM = 436
ds = ps.DataSource(exp=EXPERIMENT, run=RUN_NUM,max_events = 5000)

for run in ds.runs():

    peaks, peaks_time = run.Detector('mbes_hsd').raw.peaks, 0 
    padded, padded_time = run.Detector('mbes_hsd').raw.padded, 0 

    for nevt,evt in enumerate(run.events()):

        peak_tic = time.time()
        peaks(evt)
        peaks_time += (time.time() - peak_tic)

        padded_tic = time.time()
        padded(evt)
        padded_time += (time.time() - padded_tic)

    print('peak times averaged (ms): '  , peaks_time/nevt* 1000)
    print('padded times averaged (ms): ', padded_time/nevt* 1000)
