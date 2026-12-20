"""Readout comparison on saved probe frames (membrane MinD every 0.2 s, 220 s, L = 4 um)."""
import sys, json, glob, numpy as np
sys.path.insert(0, sys.argv[1])
from cell.min_system import site_quadfit, site_from_profile
R = sys.argv[2]; FR = 0.2; BURN = int(60 / FR)
M = np.concatenate([np.load(f) for f in sorted(glob.glob(R + "/s*/membrane_mind_frames.npy"))], 0)
B, F, N = M.shape; h = N // 2
asym = M[:, :, :h].sum(2) - M[:, :, N - h:].sum(2); tot = M.sum(2)
amp = np.abs(asym) / np.maximum(tot, 1)
rows = []
for i in range(B):
    a = asym[i, F // 3:]; z = np.where(np.diff(np.sign(a)) != 0)[0]
    per = 2 * np.mean(np.diff(z)) * FR if z.size > 2 else np.nan
    hp = np.diff(z) * FR; cv = float(np.std(hp) / np.mean(hp)) if hp.size > 2 else np.nan
    W = M[i, BURN:]
    cur, fb = site_quadfit(W.mean(0)); cur_arg = site_from_profile(W.mean(0))
    env = W.max(0); A_arg = site_from_profile(env); A_q, _ = site_quadfit(env)
    ab = asym[i, BURN:]; up = np.where((ab[:-1] < 0) & (ab[1:] >= 0))[0]
    if up.size >= 2:
        seg = W[up[0] + 1: up[-1] + 1]; B_q, _ = site_quadfit(seg.mean(0)); B_arg = site_from_profile(seg.mean(0)); kper = up.size - 1
    else:
        B_q = B_arg = np.nan; kper = 0
    # onset: first time the 40 s rolling max of |asym|/total reaches 0.25
    w = int(40 / FR); rm = np.array([amp[i, max(0, k - w):k + 1].max() for k in range(F)])
    on = float(np.argmax(rm >= 0.25) * FR) if (rm >= 0.25).any() else np.nan
    amp_late = float(np.percentile(amp[i, BURN:], 95))
    rows.append(dict(period=per, halfperiod_cv=cv, cur_quad=cur, cur_argmin=cur_arg, A_env_argmin=A_arg, A_env_quad=A_q,
                     B_sync_quad=B_q, B_sync_argmin=B_arg, full_periods_used=kper, onset_s=on, amp95_after_burn=amp_late))
json.dump(rows, open(R + "/readout_rows.json", "w"))
def dev(x): return np.abs(2 * np.asarray(x, float) - 1)
P = np.array([r["period"] for r in rows]); short = P < 30; ok = ~short
out = {"n_cells": B, "frames": F, "n_period_lt30": int(short.sum()), "period_median": float(np.nanmedian(P)),
       "period_p10_p90": [float(np.nanpercentile(P, 10)), float(np.nanpercentile(P, 90))]}
for k in ["cur_quad", "cur_argmin", "A_env_argmin", "A_env_quad", "B_sync_quad", "B_sync_argmin"]:
    d = dev([r[k] for r in rows])
    out[k] = {"n_dev_gt_0.10": int(np.nansum(d > 0.1)), "n_nan": int(np.isnan(d).sum()), "dev_max": float(np.nanmax(d)),
              "dev_median": float(np.nanmedian(d)), "dev_gt_0.10_among_period_lt30": int(np.nansum(d[short] > 0.1)),
              "dev_gt_0.10_among_period_ge30": int(np.nansum(d[ok] > 0.1))}
for k in ["onset_s", "amp95_after_burn", "halfperiod_cv", "full_periods_used"]:
    v = np.array([r[k] for r in rows], float)
    out[k] = {"period_lt30_median": float(np.nanmedian(v[short])) if short.any() else None,
              "period_ge30_median": float(np.nanmedian(v[ok])), "all_min_max": [float(np.nanmin(v)), float(np.nanmax(v))],
              "n_nan": int(np.isnan(v).sum())}
dc = dev([r["cur_quad"] for r in rows]); on = np.array([r["onset_s"] for r in rows])
out["corr_onset_vs_cur_dev_spearman"] = float(np.corrcoef(np.argsort(np.argsort(np.nan_to_num(on, nan=999))), np.argsort(np.argsort(dc)))[0, 1])
out["n_onset_after_60s"] = int(np.sum(np.nan_to_num(on, nan=999) > 60)); out["n_onset_never"] = int(np.isnan(on).sum())
print(json.dumps(out, indent=1)); json.dump(out, open(R + "/readout_summary.json", "w"), indent=1)
