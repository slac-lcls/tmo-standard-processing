"""Size find_peaks' fixed per-call cost vs a direct-internals version (block 2 candidate 4)."""
import time, numpy as np, scipy.signal as sps
from scipy.signal._peak_finding import _unpack_condition_args, _select_by_property, _select_by_peak_distance, _arg_wlen_as_expected
from scipy.signal._peak_finding_utils import _local_maxima_1d, _peak_prominences

cfg = {'height': 100, 'prominence': 20, 'distance': 10}

def fp_direct(x, height, distance, prominence):
    peaks, _, _ = _local_maxima_1d(x)
    ph = x[peaks]
    keep = ph >= height
    peaks = peaks[keep]; ph = ph[keep]
    keep = _select_by_peak_distance(peaks, ph, distance)
    peaks = peaks[keep]; ph = ph[keep]
    prom, lb, rb = _peak_prominences(x, peaks, -1)
    keep = prom >= prominence
    return peaks[keep], {'peak_heights': ph[keep], 'prominences': prom[keep], 'left_bases': lb[keep], 'right_bases': rb[keep]}

def t(f, *a, n=20000, **k):
    for _ in range(200): f(*a, **k)
    t0 = time.perf_counter()
    for _ in range(n): f(*a, **k)
    return (time.perf_counter() - t0) / n * 1e6

rng = np.random.default_rng(0)
small = rng.normal(0, 50, 16) + np.r_[0, 300, 0, 0, 0, 0, 0, 0, 500, 0, 0, 0, 0, 0, 0, 0]
gate = np.zeros(29680)
for s in rng.integers(0, 29000, 4):
    gate[s:s+150] = np.abs(rng.normal(0, 80, 150))
print(f"find_peaks 16 samples: {t(sps.find_peaks, small, **cfg):.1f} us")
print(f"direct     16 samples: {t(fp_direct, small, 100, 10, 20):.1f} us")
print(f"find_peaks gate 29680: {t(sps.find_peaks, gate, n=3000, **cfg):.1f} us")
print(f"direct     gate 29680: {t(fp_direct, gate, 100, 10, 20, n=3000):.1f} us")
print(f"_local_maxima_1d gate: {t(_local_maxima_1d, gate, n=3000):.1f} us")
a, b = sps.find_peaks(gate, **cfg), fp_direct(gate, 100, 10, 20)
print("equal:", np.array_equal(a[0], b[0]) and list(a[1]) == list(b[1]) and all(np.array_equal(a[1][k], b[1][k]) and a[1][k].dtype == b[1][k].dtype for k in a[1]))
