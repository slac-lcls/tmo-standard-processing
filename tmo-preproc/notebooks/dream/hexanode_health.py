import sys
import psana as ps
import numpy as np

from scipy.signal import find_peaks

import matplotlib.pyplot as plt 
from matplotlib import colors
plt.style.use('dark_background')

from psana.hexanode.PyCFD import PyCFD

sys.path.append('/sdf/group/lcls/ds/tools/smalldata_tools/pedplot/summaries/')
import panel as pn
from summary_utils import prepareHtmlReport

def peak_properties(spec_i):
    # pks,_ = find_peaks(spec_i,**hf_configs)
    pts_t = CFD.CFD(spec_i,time_axis)
    pks = [np.searchsorted(times,q) for q in pts_t]

    # pks,_ = find_peaks(spec_i,**hf_configs)
    phs = spec_i[pks]
    pks_90 = np.zeros(len(pks),dtype=int)
    pks_10 = np.zeros(len(pks),dtype=int)
    for p,pk in enumerate(pks):
        val = spec_i[pk]
        i = 0
        while val>0.9*spec_i[pk]:
            val = spec_i[pk-i]
            i+=1
        pks_90[p]=pk-i
        i = 0
        while val>0.1*spec_i[pk]:
            val = spec_i[pk-i]
            i+=1
        pks_10[p]=pk-i
    rts = pks_90-pks_10
    return pts_t,phs,rts

CFD_params = {'sample_interval': 0.16826923,
              'polarity' : "Positive",
              'delay' : 4,
              'fraction': 1,
              'threshold': 500/16,
              'walk': 0,
              'timerange_low': 600,
              'timerange_high': 15_000.0,
              'offset': 0}


CFD = PyCFD(CFD_params)


run = 83
max_events = 1_000
ds = ps.DataSource(exp='tmo101234325', run=run,max_events=max_events)#,live=True,dir=f"/sdf/data/lcls/drpsrcf/ffb/tmo/tmo100827624/xtc")
myrun = next(ds.runs())

det_name = {'u':1,'v':1,'w':1,'mcp':0}


det_methods = {n : myrun.Detector('dream_hsd_l'+n) for n in det_name.keys()}
det_datas = {n : {i: np.nan*np.ones((max_events,89120)) for i in range(c+1)} for n,c in det_name.items()}

baselines = {n : 
             {i: float(myrun.Detector('dream_hsd_l'+n).raw._seg_configs()[c].config.user.fex.corr.baseline) 
              for i in range(c+1)} 
             for n,c in det_name.items()}



for nevt,evt in enumerate(myrun.events()):
    # print(nevt)

    for name,chans in det_name.items():
        # print('\t',name)

        if det_methods[name].raw._segments(evt) is None:
            continue
            
        x_n = det_methods[name].raw.padded(evt)

        if x_n is not None:

            for c in range(chans+1):
                # print('\t \t',c)
    
                det_datas[name][c][nevt] = -(x_n[c][0]-baselines[name][c])/16
                # det_datas[name][c][nevt] = x_n[c][0]

print('deleting nan')

for name,chans in det_name.items():
    print('\t',name)
    for c in range(chans+1):
        nan_indx= np.where(np.isnan(det_datas[name][c][:,0]))[0]
        det_datas[name][c] = np.delete(det_datas[name][c],nan_indx,axis=0)



##############################


p1 = plt.figure()
for n,cn in det_name.items():
    for c in range(cn+1):
        plt.hist(800/4096*np.max(det_datas[n][c][:,10_000:],axis=1),
                 np.arange(0,800,2),
                 histtype ='step',
                 label = f'{n}:{c}');
plt.xlabel('FEX maximum / mV')
plt.legend()
plt.yscale('log')

tabs = pn.Tabs('FEX maximum distribution',p1)

pageTitleFormat = f"HEX-andode diagnostics/{run}"
prepareHtmlReport(tabs,'tmo101234325',run,pageTitleFormat)


################################





time_axis = np.arange(89120)*10_000/59400

for n,cn in det_name.items():

    for c in range(cn+1):
        p1 = plt.figure()
        
        for i in range(4):
            
            plt.subplot(2,2,i+1)
            
            spec_i = det_datas[n][c][i]
            # pts_t = CFD.CFD(spec_i,time_axis)
            pts_t,phs,rts = peak_properties(spec_i)
            pks = [np.searchsorted(times,q) for q in pts_t]
            len(pks)
            plt.plot(time_axis,spec_i*800/4096)
            
            if len(pks)>0:
                plt.plot(time_axis[pks],spec_i[pks]*800/4096,'v')

            # plt.xlim([(pks[0]-500)*0.000168,(pks[0]+500)*0.000168])
            # plt.ylim([-100*800/4096,1000*800/4096])
        plt.suptitle(f'{n}:{c}')
        plt.tight_layout()

                
        tabs = pn.Tabs(f'Hits ~ {cn}',p1)
        
        pageTitleFormat = f"HEX-andode diagnostics/{run}"
        prepareHtmlReport(tabs,'tmo101234325',run,pageTitleFormat)




#######################################