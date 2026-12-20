"""Second pass: onset vs total MinD, autocorrelation period, dwell, detail of failing cells."""
import sys, json, glob, numpy as np
R = sys.argv[1]; FR = 0.2; BURN = 300
M = np.concatenate([np.load(f) for f in sorted(glob.glob(R + "/s*/membrane_mind_frames.npy"))], 0).astype(float)
rows = json.load(open(R + "/readout_rows.json"))
B, F, N = M.shape; h = N // 2
asym = M[:, :, :h].sum(2) - M[:, :, N - h:].sum(2); tot = M.sum(2)
Dtot_est = 1000 * 4.0
out = {"membrane_fraction_of_MinD_median_t>=60": float(np.median(tot[:, BURN:]) / Dtot_est)}
per_ac = []; onset = []; dwell = []
for i in range(B):
    a = asym[i] / Dtot_est
    # onset: first time 40 s rolling max of |asym|/D_total >= 0.2
    w = int(40 / FR); rm = np.array([np.abs(a[max(0, k - w):k + 1]).max() for k in range(F)])
    onset.append(float(np.argmax(rm >= 0.2) * FR) if (rm >= 0.2).any() else np.nan)
    x = a[F // 3:] - a[F // 3:].mean(); ac = np.correlate(x, x, "full")[x.size - 1:]; ac /= ac[0]
    lo = int(15 / FR); hi = int(120 / FR); k = lo + int(np.argmax(ac[lo:hi])); per_ac.append(float(k * FR) if ac[k] > 0.2 else np.nan)
    s = np.sign(a[BURN:]); runs = np.diff(np.where(np.diff(s) != 0)[0]) * FR if (np.diff(s) != 0).sum() > 1 else np.array([160.0])
    dwell.append(float(runs.max()) if runs.size else 160.0)
P = np.array([r["period"] for r in rows]); short = P < 30
on = np.array(onset); pa = np.array(per_ac); dw = np.array(dwell)
dev = np.abs(2 * np.array([r["cur_quad"] for r in rows]) - 1)
def st(v, m): v = v[m]; v = v[np.isfinite(v)]; return {"n": int(v.size), "median": float(np.median(v)) if v.size else None, "min": float(v.min()) if v.size else None, "max": float(v.max()) if v.size else None}
out["onset_s(|asym|>=0.2*D_total)"] = {"period_lt30": st(on, short), "period_ge30": st(on, ~short), "n_never": int(np.isnan(on).sum()), "n_after_60s": int(np.nansum(on > 60))}
out["autocorr_period_s"] = {"period_lt30": st(pa, short), "period_ge30": st(pa, ~short), "n_no_peak": int(np.isnan(pa).sum()), "n_no_peak_among_lt30": int(np.isnan(pa[short]).sum())}
out["longest_same_sign_dwell_after_60s_s"] = {"period_lt30": st(dw, short), "period_ge30": st(dw, ~short)}
out["failing_cells_cur_quad_dev_gt_0.10"] = [dict(idx=int(i), dev=float(dev[i]), zc_period=float(P[i]), ac_period=float(pa[i]) if np.isfinite(pa[i]) else None, onset=float(on[i]) if np.isfinite(on[i]) else None, dwell=float(dw[i]), **{k: rows[i][k] for k in ("cur_quad", "A_env_quad", "B_sync_quad", "halfperiod_cv", "amp95_after_burn", "full_periods_used")}) for i in np.where(dev > 0.1)[0]]
out["top5_dev_cells"] = [dict(idx=int(i), dev=float(dev[i]), zc_period=float(P[i]), ac_period=float(pa[i]) if np.isfinite(pa[i]) else None, dwell=float(dw[i]), cur=rows[i]["cur_quad"], A=rows[i]["A_env_quad"], B=rows[i]["B_sync_quad"]) for i in np.argsort(-dev)[:5]]
# time-resolved: for failing cell, the asym trace every 10 s
for c in out["failing_cells_cur_quad_dev_gt_0.10"]:
    i = c["idx"]; c["asym_over_Dtot_every_10s"] = [round(float(asym[i, k] / Dtot_est), 3) for k in range(0, F, 50)]
    c["mean_profile_t>=60_per_voxel"] = [round(float(v), 1) for v in M[i, BURN:].mean(0)]
print(json.dumps(out, indent=1)); json.dump(out, open(R + "/readout_summary_pass2.json", "w"), indent=1)
