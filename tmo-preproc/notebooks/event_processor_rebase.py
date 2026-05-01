import psana as ps

det_slct = [('fzp')]

ds =  ps.DataSource(exp = 'tmo101628526',run=74,max_events =10)

run = next(ds.runs())

for nevt,evt in enumerate(run.events()):
    print(nevt)