"""Read-only probe (2026-11-29, Grok Bot ALife Project - Andreeva): why do cells fail after continuations?
Reproduces gen 0 of runs/cell_sim/20261129_0941 Min (same lengths, seed 4000) and prints failure reasons per attempt."""
import json, sys, time, numpy as np
sys.path.insert(0, '.')
from cell.params import load_params
from cell.min_system import MinParams, MinBatchGPU, EstablishCriteria, min_needs_retry
p = load_params(); mp = MinParams.from_params(p); crit = EstablishCriteria.from_params(p)
L = np.array([json.loads(l)['length_um'] for l in open('runs/cell_sim/20261129_0941/m4_divisions.jsonl') if json.loads(l)['gen'] == 0])
def reasons(r, tag):
    bad = min_needs_retry(r); on = r['onset_s']; per = r['period_s']; amp = r['amp95']; sp = r['avg_span_s']
    d = {'n_bad': int(bad.sum()), 'no_onset': int(np.isnan(on)[bad].sum()), 'per_nan': int((np.isfinite(on) & np.isnan(per))[bad].sum()),
         'per_out': int((np.isfinite(per) & ((per < crit.period_lo_s) | (per > crit.period_hi_s)))[bad].sum()),
         'amp_low': int((np.isfinite(amp) & (amp < crit.amp_frac))[bad].sum()),
         'span_short': int((np.isfinite(per) & (sp < crit.min_avg_periods * per))[bad].sum()),
         'fallback': int(r['readout_fallback'][bad].sum())}
    ok = ~bad
    d['ok_periods_in_span_p50_p10'] = [round(float(np.nanpercentile((sp / per)[ok], q)), 2) for q in (50, 10)] if ok.any() else None
    print(tag, json.dumps(d), flush=True)
    i = np.where(bad)[0][:8]
    for k in i: print('   ', k, round(float(on[k]), 1), round(float(per[k]), 1), round(float(amp[k]), 3), round(float(sp[k]), 1), round(float(r['ac_peak'][k]), 3))
t = time.time(); mb = MinBatchGPU(mp, L, dx=0.1, dt=1e-3, seed=4000, crit=crit); mb.run(220.0, 60.0); r = mb.results(); print('base wall', round(time.time() - t, 1)); reasons(r, 'A0')
cur, idx = mb, np.arange(L.size)
for a in range(3):
    bad = np.where(min_needs_retry(r))[0]
    if bad.size == 0: break
    t = time.time(); sub = cur.take(np.searchsorted(idx, bad), seed=4000 + 7919 * (a + 1)); sub.run(220.0, 60.0); r2 = sub.results()
    print('C%d wall' % (a + 1), round(time.time() - t, 1), 'n', bad.size)
    for k in r:
        if k != 'length_um': r[k][bad] = r2[k]
    reasons(r, 'A%d' % (a + 1)); cur, idx = sub, bad
