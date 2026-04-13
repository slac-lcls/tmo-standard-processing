import argparse
import h5py
import importlib
import os
import sys
import time


import holoviews as hv
import numpy as np
import panel as pn

from scipy.optimize import curve_fit

from scipy import ndimage


sys.path.append('/sdf/group/lcls/ds/tools/smalldata_tools/pedplot/summaries/')
from summary_utils import prepareHtmlReport

hv.extension('bokeh')



# Define model function to be used to fit to the data above:
def gauss(x, *p):
    A, mu, sigma,y0 = p
    return A*np.exp(-(x-mu)**2/(2.*sigma**2))+y0

gen_cnfg = importlib.import_module('configs.general_config')

parser = argparse.ArgumentParser(description='Preprocessing Tabulation Application')
parser.add_argument('-r', '--run', type=int, required=True, help='Run number')
parser.add_argument('-e', '--experiment', type=str, help=f'Experiment for local variables (usually with the ARP, will bypass any experiment name in the config files = {gen_cnfg.EXPNAME}', default='')
ARGS = parser.parse_args()

if len(ARGS.experiment)>0:
    EXPERIMENT = ARGS.experiment
    print(f'Getting {EXPERIMENT} from the command line argument, bypassing the config file')
else:
    EXPERIMENT = gen_cnfg.EXPNAME
    print(f'Getting {EXPERIMENT} from the command line argument, bypassing the config file')

RUN_NUM = ARGS.run

out_folder = f'/sdf/data/lcls/ds/tmo/{EXPERIMENT}/scratch/sp1k4_images/'
filename = out_folder+f'run{RUN_NUM}.h5'
with h5py.File(filename) as fh:
    for key in fh.keys():
        print(key)
    sys.exit()
    sp1k4_ = fh['sp1k4_data']
    sp1k4_counts = fh['sp1k4_norm']
sp1k4_data = sp1k4_/sp1k4_counts 
pageTitleFormat = "SP1K4_summary/RUN{run:04d}_SP1K4_summary"
tabs = pn.Tabs([])


sp1k4_med_filt = ndimage.median_filter(sp1k4_data, size=20)

ind = np.unravel_index(np.argmax(sp1k4_data, axis=None), sp1k4_data.shape)
ind2 = np.unravel_index(np.argmax(sp1k4_med_filt, axis=None), sp1k4_data.shape)

im_sp1k4 = hv.Image((np.arange(0,2048),np.arange(0,2048),sp1k4_data.T))
im_sp1k4.opts(aspect='square',
             ylabel = 'dispersive axis',xlabel = 'non-dispersive axis',
            title = f'{EXPERIMENT} : {RUN_NUM} : SP1K4',cmap='jet',colorbar=True)

tabs.append(('sp1k4 image',im_sp1k4))

rng=1
lineout_hw_axis_init = result[slice(ind2[0]-rng,ind2[0]+rng),:].mean(0)
lineout_hw_axis_init -= lineout_hw_axis_init.min()
lineout_hw_axis_init /= lineout_hw_axis_init.max()

roi_hw = [0,0]

for i,handed in enumerate([-1,1]):
    value_point = np.argmax(lineout_hw_axis_init)
    value = lineout_hw_axis_init[value_point]
    while value>np.exp(-2) and np.logical_and(value_point>=0,value_point<2048):
        value = lineout_hw_axis_init[value_point]
        value_point+=handed
    else:
        roi_hw[i] = value_point+1

lineout_nhw_axis = result[:,slice(*roi_hw)].mean(1)
lineout_nhw_axis -= lineout_nhw_axis.min()
lineout_nhw_axis /= lineout_nhw_axis.max()

roi_nhw = [0,0]

for i,handed in enumerate([-1,1]):
    value_point = np.argmax(lineout_nhw_axis)
    value = lineout_nhw_axis[value_point]
    while value>np.exp(-2) and np.logical_and(value_point>=0,value_point<2048):
        value = lineout_nhw_axis[value_point]
        value_point+=handed
    else:
        roi_nhw[i] = value_point+1


p0 = [1., np.argmax(lineout_nhw_axis), 1.,0.]
coeff, var_matrix = curve_fit(gauss, np.arange(0,2048)[slice(*roi_nhw)],lineout_nhw_axis[slice(*roi_nhw)], p0=p0)
lineout_fit = gauss(np.arange(0,2048), *coeff)

# p0 is the initial guess for the fitting coefficients (A, mu and sigma above)
p0 = [1., np.argmax(lineout_nhw_axis), 1.,0.]
coeff, var_matrix = curve_fit(gauss, np.arange(0,2048)[slice(*roi_nhw)],lineout_nhw_axis[slice(*roi_nhw)], p0=p0)
lineout_fit = gauss(np.arange(0,2048), *coeff)


######


im_ = hv.Image((np.arange(0,2048),np.arange(0,2048),result.T)).opts(
    aspect='square',
    ylabel = 'dispersive axis',xlabel = 'non-dispersive axis',
    title = f'{EXPERIMENT} : {RUN_NUM} : SP1K4-median filtered',
    cmap='jet',colorbar=True)
points_ = hv.Points(ind2).opts(marker='+',color="k",size=10)
vlines_1 = hv.VLines([ind2[0]-rng,ind2[0]+rng]).opts(color='red', alpha=0.125,line_width=1,ylim = (0,2048))
vlines_2 = hv.VLines(roi_nhw).opts(color='red',line_width=1,ylim = (0,2048))
hlines_ = hv.HLines(roi_hw).opts(color='red',line_width=1,xlim=(0,2048))

#####

lineout_plt = hv.Curve((np.arange(0,2048),lineout_hw_axis_init)).opts(
                       ylabel = 'signal / norm',
                       xlabel = 'dispersive axis',
                       title = f'{EXPERIMENT} : {RUN_NUM} : dispersive lineout',)

vlines_lineout = hv.VLines(roi_hw).opts(color='r',ylim = (0,1))


#####


lineout_plt_2 = hv.Curve((np.arange(0,2048),lineout_nhw_axis)).opts(
                       ylabel = 'signal / norm',
                       xlabel = 'non- dispersive axis',
                       title = f'{EXPERIMENT} : {RUN_NUM} : non-dispersive',)
lineout_plt_fit = hv.Curve((np.arange(0,2048),lineout_fit))
vlines_lineout_2 = hv.VLines(roi_nhw).opts(color='r',ylim = (0,1))


im_sp1k4_mf = im_*points_*vlines_1*vlines_2*hlines_
tabs.append(('sp1k4 image roi',im_sp1k4_mf))

disp_lineout = vlines_lineout*lineout_plt
tabs.append(('sp1k4 disp linout',disp_lineout))


ndisp_fit = vlines_lineout_2*lineout_plt_2*lineout_plt_fit
tabs.append(('sp1k4 non-disp lineout fit',ndisp_fit))


prepareHtmlReport(tabs, EXPERIMENT, RUN_NUM, pageTitleFormat)
