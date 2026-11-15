import time
import numpy as np

N_SAMPLES = 59_400          # HSD record length used in the configs
N_SHOTS   = 300             # shots per repeat

rng = np.random.default_rng(0)
waves = rng.integers(1900, 2200, N_SAMPLES).astype(np.float64)
times = np.arange(N_SAMPLES) * 168.353e-12      # same axis for every channel


def run(select, n_shots):
    """One 'shot' = select the ROI from signal and time axis for every channel."""
    t0 = time.perf_counter()
    for _ in range(n_shots):

        a = waves[select]
        t = times[select]
    return (time.perf_counter() - t0) / n_shots * 1e6      # us per shot


print(f'{N_SAMPLES} samples, {N_SHOTS} shots \n')
print(f'{"roi":>16} {"index us/shot":>14} {"slice us/shot":>14}  equal  slice is view')

for lo, hi in [(0, N_SAMPLES), (0, 30_000), (10_000, 20_000), (0, 2_000)]:
    roi_inds  = np.arange(lo, hi)
    roi_slice = slice(roi_inds[0], roi_inds[-1] + 1)

    # correctness: identical values, and the slice shares memory with the source
    same = (np.array_equal(waves[roi_inds], waves[roi_slice])
            and np.array_equal(times[roi_inds], times[roi_slice]))
    is_view = np.shares_memory(waves, waves[roi_slice])

    t_idx = run(roi_inds,  N_SHOTS)
    t_sl =  run(roi_slice, N_SHOTS)
    print(f'{f"({lo},{hi})":>16} {t_idx:14.3f} {t_sl:14.3f}   {same!s:5}  {is_view}')