"""Prototype: (A) rebuild the dense waveform from peaks() in the analyzer, bit-compared to psana padded();
(B) find_peaks over FEX segments + margin vs over the full dense array. r231 window 0, serial."""
import time, numpy as np, psana, scipy.signal as sps
N = 400
hf = {'height': 100, 'prominence': 20, 'distance': 10}
ds = psana.DataSource(exp='tmo101204825', run=231, max_events=N)
run = next(ds.runs()); det = run.Detector('mrco_hsd'); gmd = run.Detector('gmd')
segs = sorted(det.raw._seg_configs().keys())
padV = {s: float(det.raw._padValue[s]) for s in segs}; padL = {s: int(det.raw._padLength[s]) for s in segs}
scale = 1/16
t = {k: 0.0 for k in ['parse', 'padEvt', 'rebuild_full', 'rebuild_zero', 'fp_full', 'fp_sparse', 'max_full', 'max_sparse']}
n = 0; bad_rebuild = 0; bad_hits = 0; bad_bases = 0; npk = 0; nseg = 0
bufz = {s: np.zeros(padL[s]) for s in segs}
for evt in run.events():
    if gmd.raw.milliJoulesPerPulse(evt) is None: continue
    tic = time.time(); pk = det.raw.peaks(evt); t['parse'] += time.time() - tic
    if pk is None: continue
    tic = time.time(); pad = det.raw.padded(evt); t['padEvt'] += time.time() - tic
    n += 1
    for s in segs:
        sp, pl = pk[s][0]
        dense = pad[s][0]
        # A1: rebuild psana's dense array exactly
        tic = time.time(); buf = np.full(padL[s], padV[s])
        for st, p in zip(sp, pl):
            if st + len(p) <= padL[s]: buf[st:st+len(p)] = p
        t['rebuild_full'] += time.time() - tic
        if not (buf.dtype == dense.dtype and np.array_equal(buf, dense)): bad_rebuild += 1
        # A2: analog buffer, zero outside segments, scaled segments pasted; reset touched regions after
        tic = time.time(); z = bufz[s]; spans = []
        for st, p in zip(sp, pl):
            e = min(st + len(p), padL[s]); z[st:e] = (p[:e-st] - padV[s]) * scale; spans.append((st, e))
        t['rebuild_zero'] += time.time() - tic
        analog = (dense - padV[s]) * scale
        if not np.array_equal(z, analog): bad_rebuild += 1
        tic = time.time(); mf = np.max(analog); t['max_full'] += time.time() - tic
        tic = time.time(); ms = max([np.max(z[a:b]) for a, b in spans] + [0.0]) if spans else 0.0; t['max_sparse'] += time.time() - tic
        tic = time.time(); hf_full = sps.find_peaks(analog, **hf); t['fp_full'] += time.time() - tic
        tic = time.time(); hits = []; props = {k: [] for k in ('peak_heights', 'prominences', 'left_bases', 'right_bases')}
        M = 32
        for a, b in spans:
            a2, b2 = max(a - M, 0), min(b + M, padL[s])
            h, pr = sps.find_peaks(z[a2:b2], **hf)
            hits.append(h + a2)
            for k in props: props[k].append(pr[k] + (a2 if 'bases' in k else 0))
        hits = np.concatenate(hits) if hits else np.array([], int)
        t['fp_sparse'] += time.time() - tic
        npk += len(hf_full[0]); nseg += len(spans)
        if not (np.array_equal(hits, hf_full[0]) and all(np.array_equal(np.concatenate(props[k]) if props[k] else np.array([]), hf_full[1][k]) for k in ('peak_heights', 'prominences'))): bad_hits += 1
        elif not all(np.array_equal(np.concatenate(props[k]) if props[k] else np.array([]), hf_full[1][k]) for k in ('left_bases', 'right_bases')): bad_bases += 1
        for a, b in spans: z[a:b] = 0.0
print(f'{n} shots, {len(segs)} ch, {nseg/n:.1f} segments/shot, {npk/n:.1f} hits/shot')
for k, v in t.items(): print(f'  {k:<14} {1e3*v/n:7.3f} ms/shot')
print(f'rebuild mismatches {bad_rebuild} of {n*len(segs)*2} channel checks; sparse find_peaks: hits/heights/prominences differ on {bad_hits} ch, bases only differ on {bad_bases} ch, of {n*len(segs)}')
