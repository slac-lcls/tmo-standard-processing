import numpy as np
import scipy.fft as fft
from scipy.signal import find_peaks
from scipy.ndimage.filters import gaussian_filter1d as gf1d

def fix_wf_baseline(hsd_in, bgfrom=500*64):
    """
    Correct the known background errors in the HSD waveform
    
    Parameter:rm_period_pattern
    ------------
    hsd_in: float, HSD trace to be corrected
    bgfrom: int, optional
        Range to start finding background
    """
    hsd_out = np.copy(hsd_in)
    for i in range(4):
        hsd_out[i::4] -= hsd_out[bgfrom+i::4].mean()
    for i in range(64):
        hsd_out[i::64] -= hsd_out[bgfrom+i::64].mean()
    return hsd_out


def rm_period_pattern(sig, bsln, period, inplace=False):
    """
    Correct the systematic periodic corrugation pattern in a signal, given a reference baseline

    Parameters:
    -------
    sig: 1D array, signal
    bsln: 1D array, baseline = where no signal is expected. Make sure the indices of bsln[0] and sig[0] are equal modulo period.
    period: int
    inplace: bool, whether to modify the `sig` array in-place or to make a copy.

    Example:
    -------
    rm_period_pattern(spec[1024:], spec[1848:], 8, inplace=True)
    This removes the corrugation in spec[1024:] in-place, based on the averages calculated in the baseline segement spec[1848:]. Here 1848 is good because (1848-1024) % 8 =0 .
    """
    l = period
    out = sig
    if not inplace:
        out = sig.copy()
    for i in range(l):
        out[i::l] -= bsln[i::l].mean()
    return out


# def fzp_rmpattern(spec, marg=200, period=8, midpoint=1024, inplace=True):
#     # marg = (margin // period) * period
#     half1 = rm_pattern(spec[:midpoint], spec[:marg], period, inplace=inplace)
#     half2 = rm_pattern(spec[midpoint:], spec[midpoint*2-marg:], period, inplace=inplace)
#     return spec


def fzp_analyze_v2(vls_in, thresh=1.6, filt_sum_com=False, hwhm=200):
    """
    Analysis function for x-ray photon spectrometer
    Contributors: Jordan O'Neal, Greg McCracken, and Erik Isele
    For preprocessed fzp data (v5+ of preprocessing)
    
    Parameters
    ----------
    vls_in
    thresh
    filt_sum_com
    hwhm

    Returns
    ----------
    vls_zoom
    vls_sum
    vls_t
    vls_com
    filt

    Procedures
    #     '''
    #     1) Zoom in on VLS around spectrum
    #       a) find maximum pixel. selects +- 300 pixels around this as ROI
    #       b) rejects shot if max pixel is within 100 pixels of fzp edges (com = 0)
    #     2) sum vls
    #     3) threshold as thresh * (amax of smoothed pixels within vls_bR)
    #       a) background ROI is 500 lowest amplitude pixels
    #     4) find COM of thresholded VLS spectrum

    ### need to update to make vls_zoom and vls_sum the same length as vls_com
    """
    vls_com = np.zeros(vls_in.shape[0])
    vls_zoom = np.zeros((vls_in.shape[0],2*hwhm))
    vls_t = np.zeros((vls_in.shape[0],2*hwhm))
    vls_sum = np.zeros(vls_in.shape[0])
    
    vls_filt = gf1d(vls_in,12)

    center = np.argmax(vls_filt,axis=1)

    filt = (center > hwhm) & (center < vls_in.shape[1]-hwhm) # Changed upper val from 874
    #print(center)
    #print(filt)
    if sum(filt)==0:
        return vls_zoom, vls_sum, vls_t, vls_com, filt
    low_idx = center[filt]-hwhm
    high_idx = center[filt]+hwhm

    shot_idx = np.array([[idx] for idx in range(vls_in[filt].shape[0])],dtype=np.intp)
    ROI = np.array([np.arange(idx1,idx2) for idx1,idx2 in zip(low_idx,high_idx)],dtype=np.intp)

    if filt_sum_com:
        vls_zoom[filt] = vls_filt[filt][shot_idx,ROI]
    else:
        vls_zoom[filt] = vls_in[filt][shot_idx,ROI]
        
    vls_sum[filt]  = np.sum(vls_zoom[filt],1)
    
    num = np.sum(ROI * np.abs(vls_zoom[filt]),1)
    denom = np.sum(np.abs(vls_zoom[filt]),1)
    vls_com[filt] = np.divide(num, denom, out=np.zeros_like(num).astype(float), where=denom!=0)
    
    vls_t[filt] = ROI

    return vls_zoom, vls_sum, vls_t, vls_com, filt
    
def find_edge(trace, filter_width=0, min_slope=1E-1, slope_width=30, sub_pixel=False):
    """
    Find the location of the step in an ATM trace using the derivative of the trace. 
    The edge location is given by the position of the peak in (d/dx trace). 
    The derivative is found using the fft. 
    
    Parameters:
    -------------
    trace: float, ATM trace to be analyzed
    fliter_width: float, optional(default=0), 
    min_slope: float, optional(default=1E-3),
    slope_width: float, optional(default=30), 
    sub_pixel: boolean, optional(default=False), Use sub-pixel resolution in peak finding.  
    """
    d1 = -dydx(trace,order=1, filter_width=filter_width) #first derivative to find edge
    d0 = dydx(trace, order=0, filter_width=filter_width) #smoothed trace, used for peak height
    f = d1#*(d0-1) # function used for edge finding
    # for d1 used min_slope=1E-1, for d1*(d0-1) use 1E-3.
    peaks, properties = find_peaks(f,height=min_slope, width=slope_width) # find peaks in f
    
    if (len(peaks)>0): #if there were peaks in f
        inds = properties['peak_heights'].argsort() #sort the peaks by height
        peaks_sorted = peaks[np.flip(inds)]
        edge_position = peaks_sorted[0] #The edge position is the tallest peak in f

        if ( (d0[edge_position]-1) > 0 ):
            #d0 = dydx(trace, order=0, filter_width=filter_width) #smoothed trace, used for peak height
            d2 = -dydx(trace,order=2, filter_width=filter_width) #second derivative, used for peak height
            start=np.max([(edge_position-220),0])    
            peaks2, properties = find_peaks(d2[start:edge_position], height=1, width=40)
            if len(peaks2)>0:
                edge_height = d0[(start)+peaks2[0]]
            else:
                edge_height = 1
            
            if sub_pixel:
                x = edge_position + np.arange(-5,5)
                d = -dydx(f, order=1, filter_width=80)
                p = np.polyfit(x, d[x],1)
                r = np.roots(p)
                edge_position = r[0]
                #plt.plot(f*100)
                #plt.plot(d)
                #plt.plot(x,d[x])
            
        else:
            edge_position = 0
            edge_height = 0    
    else:
        edge_position = 0
        edge_height = 0
       
    return edge_position, edge_height    

def dydx(y, order=1, filter_width=0):
    """
    Calculate nth order derivative of y using the fft. A filter is used to remove high frequency noise
    
    Parameters:
    --------------
    y: float, 
    order: int, optional (default=1)  
    filter_width: float, optional (default=0)
    """
    pi = np.pi
    N = len(y)
    k = np.zeros_like(y)

    if ((N%2)==0): #even number of points
        for i in range(1,N//2):
            k[i] = i 
            k[N-i] = (-i)
    else: #odd number of points
        for i in range(1,(N-1)//2):
            k[i] = i 
            k[N-i] = (-i)

    if (filter_width > 0):
        w=filter_width;
        fdw=(k/w) #f/w
        fdw[0]=1
        fdw[N//2]=1
        F=(np.sin(fdw) / fdw)**2; #filter function
        F[0] = 1
        F[N//2] = 1
        F[-1]=1 #fix NaN
        F=F*( np.abs(k) <= w*pi ); #set filter to zero after first minimum.

    else:
        F = np.ones(N)  
    
    dydx = np.real(fft.ifft( ((2*pi*1j*k)**order) * F * fft.fft(y)))
    return dydx

def mrco_peaks2hits(peak, angle, height=10, prominence=130, baseline=0, ret_heights=False):

    """
    Extracts the locations of MCP peaks from MRCO FEX data.
    
    Parameters
    ----------
    peak : dict
        A dictionary containing waveform data, where `peak[angle]` holds the
        FEX data for corresponding angle.
    angle : int
        The angle key for ToF angle to be analalyzed
    height : float, optional
        The minimum height of peaks to be detected (default is 10).
    prominence : float, optional
        The prominence threshold for peak detection (default is 130).
    baseline : float, optional
        The baseline value to subtract from the waveform data before peak
        detection (default is 0).
    
    Returns
    -------
    np.ndarray
        An array of the adjusted peak locations and corresponding peak heights detected in the waveform data.
    """

    peak_ang = peak[angle]
    hits_list = []
    heights_list = []

    for i, loc in enumerate(peak_ang[0][0]):
        peak_wvfm = (peak_ang[0][1][i].astype(np.float32) - baseline)

        hits, properties = find_peaks(peak_wvfm, height=height, prominence=prominence)
        for h, pk_height in zip(hits, properties["peak_heights"]):
            hits_list.append(h+loc)
            heights_list.append(pk_height)
    if ret_heights:
        return hits_list, heights_list
    return hits_list

def FEX_peaks2hits(FEX_peaks, tof_idx, height=0, prominence=0, baseline=2048<<1, ret_heights=False,flip_polarity = False,fex_scale=16):

    """
    Extracts the locations of MCP peaks from MRCO FEX data.
    
    Parameters
    ----------
    FEX_peak : dict
        Single HSD entry from the FEX dictionary containing extracted waveform waveform features.
    height : float, optional
        The minimum height of peaks to be detected (default is 10).
    prominence : float, optional
        The prominence threshold for peak detection (default is 130).
    baseline : float, optional
        The baseline value to subtract from the waveform data before peak
        detection (default is ).
    
    Returns
    -------
    np.ndarray
        An array of the adjusted peak locations and corresponding peak heights detected in the waveform data.
    """

    hits_list = []
    heights_list = []

    for i, loc in enumerate(FEX_peaks[tof_idx][0][0]):
        peak_wvfm = (FEX_peaks[tof_idx][0][1][i].astype(np.float32) - baseline)/fex_scale

        if flip_polarity:
            peak_wvfm = -peak_wvfm

        hits, properties = find_peaks(peak_wvfm, height=height, prominence=prominence)
        for h, pk_height in zip(hits, properties["peak_heights"]):
            hits_list.append(h+loc)

            if ret_heights:
                if flip_polarity:
                    pk_height = -pk_height

                pk_height = fex_scale*pk_height+baseline

    if ret_heights:
        return hits_list, heights_list
    else:
        return hits_list


def FEX_WF_peaks2hits(waveform,FEX_peaks, tof_idx,
                wf_height=0, wf_prominence = 0,
                fex_height = 0, fex_prominence=0,
                wf_baseline=2048.0, fex_baseline=2048<<1,
                fex_scale = 16,
                flip_polarity = False):
    
    waveform = waveform-wf_baseline
    if flip_polarity:
        waveform = -waveform
    tpk_wf = find_peaks(waveform, height=wf_height, prominence=wf_prominence)[0]
    tpk_fex = FEX_peaks2hits(FEX_peaks, tof_idx, height=fex_height, prominence=fex_prominence, baseline=fex_baseline, ret_heights=False,flip_polarity = flip_polarity,fex_scale=fex_scale)

    return np.array(tpk_fex)




def FEXpad_peaks2hits(FEX_padded,find_peaks_kwargs, baseline,flip_polarity ,fex_scale=16,return_ToF = True,return_processed_waveform = True):

    """
    Extracts the locations of MCP peaks from waveforms.FEX.peaks data.
    Give the data from the HSD channel
    Loops through all the values in the single-shot FEX data.
    Perform hit finding with SciPy hit finder, and use the same keyword arguments.
    
    Parameters
    ----------
    FEX_peak : numpy.ndarray
        Single HSD FEX padded numpy array entry entry.
    find_peaks_kwargs:
        keyword agruments for the scipy.find_peaks algorithm:

     {height=None, threshold:None, distance:wlen:None, rel_height:0.5, plateau_size:None}
        
    baseline : 
        baseline of the FEX data.

    fex_scale :
        scale of the fex data, always 16

    return_ToF:
        true or false statement on whether to return the hit-found values as the time-of-flights rather than the HSD bins
    
    Returns
    -------
    np.ndarray
        An array of the adjusted peak locations and corresponding peak heights detected in the waveform data.
    """
    FEX_peaks = FEX_padded[0]
    vls = (FEX_peaks-baseline)/fex_scale
    if flip_polarity:
        vls *= -1    
        
    hits, params = find_peaks(vls, **find_peaks_kwargs)
    if return_ToF:
        FEX_times = FEX_padded['times']
        hits = FEX_times[hits]
    
    if return_processed_waveform:
        return hits,params,vls
    else:
        return hits,params

def hit_list_slicer_H5(h5_file, det_name, index_list):
    """
    Function to slice through a ragged hit list array directly in the h5

    Parameters
    ----------
    h5_file : h5py.File
        Run table file.
    det_name : str
        Name of detector in the h5 file
    index_list : list of int
        Indicies to slice.

    Returns
    -------
    hit_list : list of float
        list of hits after slicing.
    """

    index_list= np.sort(index_list)
    hit_len = h5_file['var_%s_len' % det_name]
    strt_indx = np.append([0],np.cumsum(hit_len))
    tot_hit_list = h5_file['var_%s' % det_name]

    hit_list = np.array([]) 
    for j in index_list:
        hit_list = np.append(hit_list,tot_hit_list[strt_indx[j]:strt_indx[j]+hit_len[j]])
        
    return hit_list

def hit_list_slicer(tot_hit_list,hit_len,strt_indx, index_list):
    tot_hit_list_sl = np.sum(hit_len[index_list],dtype=int)
    hit_list = np.nan*np.ones(tot_hit_list_sl)
    pt = 0
    for j in index_list:
        hit_list[pt:pt+hit_len[j]] = tot_hit_list[strt_indx[j]:strt_indx[j]+hit_len[j]]
        pt+=hit_len[j]

    return hit_list

def calc_pump_probe(gmd_e, xgmd_e, m_pu=6.13134872, m_pr=1.39135542, gmd_e_offset = 46.58432049):  #m_pu=6.13134872, m_pr=1.39135542 runs 18 and 20.
    '''Takes vector of gmd_e and xgmd_e values and converts
    these to values proportional to the pump and probe values.
    Calibration values come form tmox1009422 runs 18 and 20.'''


    gmd_e = gmd_e -gmd_e_offset # found form an earlier beamtime.
    
    mat = np.array([[1, 1], [m_pu, m_pr]])
    gmd_xgmd = np.stack([gmd_e, xgmd_e])
    #np.concatenate((gmd_e[None, :], xgmd_e[None, :]))
    pump_probe = np.linalg.inv(mat) @ gmd_xgmd
    
    return pump_probe[0], pump_probe[1]

def cfd_calc(sig, delay=5, att=0.3):
    '''
    Performs a constant fraction discrimination to find zero crossing.

    Inputs
        sig: signal array
        delay: amount to roll
        att: scaling factor for inverted pulse

    Returns
        zc: zero crossing
    '''
    cfd = sig + -1 * att * np.roll(sig, -1*delay)
    slope_max = np.argmax(np.diff(cfd))
    zc = slope_max + -1*cfd[slope_max]/(cfd[slope_max+1]-cfd[slope_max])
    return zc

class PyCFD:

    def __init__(self, params):
        self.sample_interval = params['sample_interval']
        self.delay = int(params['delay']/self.sample_interval)
        self.fraction = params['fraction']
        self.threshold = params['threshold']
        self.walk = params['walk']
        self.polarity = 1 if params['polarity']=='Positive' else -1
        self.timerange_low = params['timerange_low']
        self.timerange_high = params['timerange_high']
        self.offset = params['offset']
        self.xtol = 0.1*self.sample_interval


    def __call__(self, *args, **kwargs):
        return self.find_peaks(*args, **kwargs)


    def NewtonPolynomial3(self,x,x_arr,y_arr):

        d_0_1 = (y_arr[1] - y_arr[0])/(x_arr[1] - x_arr[0])
        d_1_2 = (y_arr[2] - y_arr[1])/(x_arr[2] - x_arr[1])
        d_2_3 = (y_arr[3] - y_arr[2])/(x_arr[3] - x_arr[2])

        d_0_1_2 = (d_1_2 - d_0_1)/(x_arr[2] - x_arr[0])
        d_1_2_3 = (d_2_3 - d_1_2)/(x_arr[3] - x_arr[1])
        d_0_1_2_3 = (d_1_2_3 - d_0_1_2)/(x_arr[3] - x_arr[0])

        c0 = y_arr[0]
        c1 = d_0_1
        c2 = d_0_1_2
        c3 = d_0_1_2_3

        return c0 + c1*(x-x_arr[0]) + c2*(x-x_arr[0])*(x-x_arr[1]) + c3*(x-x_arr[0])*(x-x_arr[1])*(x-x_arr[2])


    def find_peaks(self,wf, wt):
        wt_inds = (wt>self.timerange_low)&(wt<self.timerange_high)
        wf = wf[wt_inds]
        wt = wt[wt_inds] #choose the time window of interest

        wf_1 = wf[:-self.delay] #original waveform
        wf_2 = wf[self.delay:] #delayed waveform

        wf_cal = wf_1 - self.fraction*wf_2 #bipolar waveform
        wf_cal_m_walk = self.polarity*wf_cal-self.walk+self.polarity*(self.fraction*self.offset-self.offset) #bipolar signal minus the walk level
        wf_cal_m_walk_sign = np.sign(wf_cal_m_walk)

        wf_cal_ind = np.where((wf_cal_m_walk_sign[:-1] < wf_cal_m_walk_sign[1:]) &
        (wf_cal_m_walk_sign[1:] != 0) & ((wf_cal_m_walk[1:] - wf_cal_m_walk[:-1]) >= 1e-8))[0] #find the sign change locations of wf_cal_m_walk

        #check if the orignal signal is above the threhold at sign change locations of wf_cal_m_walk
        wf_cal_ind_ind = np.where(self.polarity*wf_1[wf_cal_ind] > (self.threshold+self.polarity*self.offset))[0]


        t_cfd_arr = np.empty([0,])


        #The arrival time t_cfd is obtained from the Newton Polynomial fitted to the 4 data points around the location found from above.
        try:
            for ind in wf_cal_ind_ind:

                t_arr = wt[(wf_cal_ind[ind]-1):(wf_cal_ind[ind]+3)]

                wf_cal_m_walk_arr = wf_cal_m_walk[(wf_cal_ind[ind]-1):(wf_cal_ind[ind]+3)]

                if len(t_arr) != 4 or len(wf_cal_m_walk_arr) != 4:
                    continue

                if (t_arr[1] - t_arr[0])==0 or (t_arr[2] - t_arr[1])==0 or (t_arr[3] - t_arr[2])==0:
                    continue

                if (t_arr[2] - t_arr[0])==0 or (t_arr[3] - t_arr[1])==0 or (t_arr[3] - t_arr[0])==0:
                    continue

                t_cfd = bisect(self.NewtonPolynomial3,t_arr[1],t_arr[2],args=(t_arr, wf_cal_m_walk_arr),xtol=self.xtol)

                t_cfd_arr = np.append(t_cfd_arr,t_cfd)
        except:
            t_cfd_arr = np.append(t_cfd_arr,wt[wf_cal_ind[ind]])

        return t_cfd_arr


    def get_heights(self, wf, wt, t_arr):

        k = len(t_arr)
        if k == 0:
            return np.array([], dtype=float)

        wt_inds = (wt>self.timerange_low)&(wt<self.timerange_high)
        #print('wf max 0 :', np.max(wf), 'wf min 0 :', np.min(wf), 'self.offset:', self.offset, 'self.polarity:', self.polarity)
        wf = (wf[wt_inds] - self.offset)*self.polarity
        wt = wt[wt_inds] #choose the time window of interest

        max_values = np.empty(k, dtype=float)

        # indices right after each boundary (right-closed)
        starts = np.searchsorted(wt, t_arr, side='right')

        for s in range(k):
            right_boundary = t_arr[s + 1] if s + 1 < k else wt[-1]
            end = np.searchsorted(wt, right_boundary, side='right')

            start = starts[s]
            if start < end:
                max_values[s] = np.max(wf[start:end])
            else:
                max_values[s] = np.nan
        # print('wf max:', np.max(wf))
        # print('max_values:',max_values)
        return max_values