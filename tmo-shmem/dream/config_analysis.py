import numpy as np

"""scan variable setup"""
scan_run = False


"""port selection"""

hsd_slct = [0]
port_compare_slct = hsd_slct[0:1]

hsd_sum_slct = [0, 180]


"""arguments to be passed into event_processor"""
tt_gdlim = 0.00
wf_threshold_q = False
wf_threshold = -3  # threshold for the waveforms
hf_hist_bin_len = 1000  # bin number for the hsd -hit finding histogram spectrum
tof_roi = (0.0, 10.0)  # edges for hit-found histograms and truncation of waveforms

height_fex_pk_fnd = 10  # height for scipy peak finder on the FEX data
prominence_fex_pk_fnd = 130 * 16  # '' '' prominence


t0_list = {
    0: 0.0,
    # 1: 0.2,
}
# list of t0 points for each port in us units

t0_list = {key: 0 for key in hsd_slct}

tof_int_roi = (
    4.65,
    4.85,
)  # tof region to integrate the electron yield for polar plots and rolling average plots

"""arguments to be passed into event_handler"""
gdlim = 0  # gmd limit necessary for the rolling average plots.
tt_gdlim = 0  # gmd-limit for doing the time-tool operations.
avg_nums = 200  # amount to average for the rolling average plots

perform_tt = True


det_fail_readback = True#whether to print when those detectors are failing

# calculate the hsd-bin length after truncation that will be done in the event_processor
HSD_BIN = 1.6826923076923078e-10
times = np.arange(0, 59_400*2)*HSD_BIN*10**6

callback_rate = 100

hsd_bin_len_dict = {}
hsd_bin_times_dict = {}
for key in hsd_slct:

    pt0 = np.searchsorted((times - t0_list[key]), tof_roi[0], side="left")
    pt1 = np.searchsorted((times - t0_list[key]), tof_roi[1], side="right")

    hsd_bin_times_dict[key] = times[pt0:pt1] - t0_list[key]
    hsd_bin_len_dict[key] = len(times[pt0:pt1])

hist_times = np.linspace(tof_roi[0], tof_roi[1], hf_hist_bin_len + 1)
