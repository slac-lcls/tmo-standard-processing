"""Check HSD_Analyzer on a shot where one channel has no FEX segment: psana's padded() drops the
channel (KeyError downstream); the peaks() rebuild must give a flat baseline instead."""
import numpy as np, psana
from tmo_preproc import event_processor as epd
from tmo_preproc.configs.config_utils import load_job_config
import importlib.util
spec = importlib.util.spec_from_file_location('c', 'bench/ralph_hsd/cfg_hsd231.py'); cfg = importlib.util.module_from_spec(spec); spec.loader.exec_module(cfg)
ds = psana.DataSource(exp=cfg.EXPERIMENT, run=cfg.RUN, max_events=60)
run = next(ds.runs())
d = dict(cfg.dets['mrco_padded']); d.pop('analyzer')
ana = epd.HSD_Analyzer(run, 'mrco_padded', **d)
real_peaks = ana._peaks
drop = ana.channels[3]
n = 0
for evt in run.events():
    pk = real_peaks(evt)
    if pk is None: continue
    full = ana.process(evt)
    ana._peaks = lambda e, pk=pk: {k: v for k, v in pk.items() if k != drop}
    out = ana.process(evt)
    ana._peaks = real_peaks
    assert out is not None, 'process returned None with one channel missing'
    assert out[f'mrco_padded_max_{drop}'] == ana._analog_fill[drop], out[f'mrco_padded_max_{drop}']
    assert len(out[f'var_mrco_padded_times_{drop}']) == 0
    for c in ana.channels:
        if c == drop: continue
        for k in (f'mrco_padded_max_{c}', f'var_mrco_padded_times_{c}', f'var_mrco_padded_peak_heights_{c}'):
            assert np.array_equal(np.asarray(full[k]), np.asarray(out[k])), k
    n += 1
    if n == 5: break
print(f'empty-channel check PASS on {n} shots: dropped channel {drop} -> flat baseline, other channels identical')
