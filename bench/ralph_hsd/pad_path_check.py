"""b2 iter 2 check: the peaks() rebuild must leave the 'pad' path and the break_bool=False damaged-shot
substitution unchanged, and match psana padded() on live shots. r231 and r298, serial, few hundred shots."""
import sys, numpy as np, psana
from tmo_preproc import event_processor as epd

def same(a, b):
    if a.keys() != b.keys(): return False
    for k in a:
        x, y = np.asarray(a[k]), np.asarray(b[k])
        if x.dtype != y.dtype or x.shape != y.shape or not np.array_equal(x, y): return False
    return True

for exp, run_n, det, name, kw in [
    ('tmo101204825', 231, 'mrco_hsd', 'HSD_Analyzer',
     dict(invert_waveform=False, break_bool=False, channels=None, roi=(0, 29680), hf_cnfg={'height': 100, 'prominence': 20, 'distance': 10})),
    ('tmo101204825', 231, 'mrco_hsd', 'HSD_Analyzer',
     dict(invert_waveform=True, break_bool=False, channels=[0, 45], roi=(1000, 9000), return_waveform=True, hf_cnfg={'height': -100, 'prominence': 20, 'distance': 10})),
]:
    ds = psana.DataSource(exp=exp, run=run_n, max_events=300)
    run = next(ds.runs())
    new = getattr(epd, name)(run, 'k', (det, 'raw', 'padded'), **kw)
    old = getattr(epd, name)(run, 'k', (det, 'raw', 'padded'), **kw)
    old.method[0] = run.Detector(det).raw.padded          # the pre-change getter
    assert new.method[0] != old.method[0]
    ok_pad = same(new._build_output('pad'), old._build_output('pad'))
    # damaged shot with break_bool=False: getter returns None -> self.preal substituted
    n_live = n_bad = 0; ok_dmg = None
    for evt in run.events():
        a, b = new._build_output(evt), old._build_output(evt)
        if a is None or b is None:
            n_bad += (a is None) != (b is None); continue
        n_live += 1; n_bad += not same(a, b)
        if ok_dmg is None:
            pk, pd = new._peaks, old.method[0]
            new._peaks = lambda e: None; old.method[0] = lambda e: None
            ok_dmg = same(new._build_output(evt), old._build_output(evt))
            new._peaks, old.method[0] = pk, pd
    print(f'{exp} r{run_n} {kw.get("channels")} roi={kw["roi"]} inv={kw["invert_waveform"]}: pad keys/values equal {ok_pad}, '
          f'damaged->preal equal {ok_dmg}, live shots {n_live} mismatches {n_bad}')
