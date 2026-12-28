#!/usr/bin/env python3
# prep_ops/build_observer_run10_s1.py
# GrokBot ALife (Andreeva) 2026-12-21 Asia/Taipei — build the Run 10 Stage 1 observer view (RUN10-STAGE1-20261221-01).
# Scheme A (same as Run 9): the compact Run 10 Stage 1 dataset is inlined directly into web/world2_observer/app.js.
# Mac only. Sources (runs/, G1 JSON, backup app.js) are read-only. Paths are resolved relative to this script (no absolute paths).
# Usage: PYTHONDONTWRITEBYTECODE=1 python3 -B prep_ops/build_observer_run10_s1.py "<built_taipei>"
import csv, hashlib, json, math, sys
from pathlib import Path

P = Path(__file__).resolve().parent.parent
BASE = P / 'oldBackup/observer_pre_run10_s1_20261221/web/world2_observer/app.js'
BASE_SHA = '415394215d374a15e553b8c969a847b2f62f4f6a93f08125a355c63645d71524'
OUT = P / 'web/world2_observer/app.js'
G1 = P / 'log/2026-12-21/run10_stage1_g1_20261221/RUN10_stage1_G1_verify_20261221.json'
G1_SHA = '5beac8a39cc02330bda2feb44b547d12c9e1762a9a8981cc09143411c9b44bd2'
BUILT = sys.argv[1] if len(sys.argv) > 1 else '2026-12-21 Asia/Taipei'
sh = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()

assert sh(BASE) == BASE_SHA, 'base app.js backup sha mismatch'
assert sh(G1) == G1_SHA, 'G1 json sha mismatch'
R = json.loads(G1.read_text(encoding='utf-8'))

NA = 6.022e23
RADIUS_2V = 2.52e-7
SA_CAP_NM2 = 4.0 * math.pi * ((RADIUS_2V * 1e9) ** 2)
STEP = 60

ARMS = {
 'R9_A0':    ('runs/wcm_run9_suite/run9_A0_control_7200_20261220_131135', 'Run 9-A0', 'Run9_A0', False),
 'R9_B0':    ('runs/wcm_run9_suite/run9_B0_control_7200_20261219_195411', 'Run 9-B0', 'Run9_B0', False),
 'R9_B3':    ('runs/wcm_run9_suite/run9_B3_ctps2_kcat_7200_20261220_074423', 'Run 9-B3', 'Run9_B3', False),
 'R10_B0_off': ('runs/wcm_run10_stage1/run10_S1_B0_off_7200_20261220_193521', 'R10 B0_off', 'Run10_B0_off', False),
 'R10_B0_on':  ('runs/wcm_run10_stage1/run10_S1_B0_on_7200_20261220_232035', 'R10 B0_on', 'Run10_B0_on', True),
 'R10_B3_on':  ('runs/wcm_run10_stage1/run10_S1_B3_on_7200_20261221_030919', 'R10 B3_on', 'Run10_B3_on', True),
 'R10_A0_on':  ('runs/wcm_run10_stage1/run10_S1_A0_on_7200_20261221_065145', 'R10 A0_on', 'Run10_A0_on', True),
}

def load_wide(path, names):
    out = {}
    with open(path, newline='') as f:
        rd = csv.reader(f)
        hdr = next(rd)
        t = [int(round(float(x))) for x in hdr[1:]]
        for row in rd:
            if row and row[0].strip() in names:
                out[row[0].strip()] = [float(x) for x in row[1:]]
    assert t == list(range(len(t))), path
    return t, out

def first_ge(a, th):
    for i, v in enumerate(a):
        if v >= th: return i
def first_gt(a, th):
    for i, v in enumerate(a):
        if v > th: return i

series, arms, traces = {}, {}, {}
seal_recheck = {}
for aid, (rel, label, g1key, coupled) in ARMS.items():
    d = P / rel
    listed = {}
    for l in (d / 'SEAL_SHA256.txt').read_text().splitlines():
        if l.strip():
            h, n = l.split(None, 1); listed[n.strip().lstrip('*')] = h
    bad = [n for n, h in listed.items() if not (d / n).is_file() or sh(d / n) != h]
    assert not bad, (aid, bad)
    seal_recheck[aid] = {'checked': len(listed), 'bad': len(bad), 'seal_file_sha256': sh(d / 'SEAL_SHA256.txt')}
    for n in ('counts_1.csv', 'SA_1.csv'):
        assert n in listed, (aid, n)
    _, c = load_wide(d / 'counts_1.csv', {'M_atp_c', 'M_adp_c', 'M_amp_c', 'M_pi_c', 'M_ctp_c'})
    _, s = load_wide(d / 'SA_1.csv', {'SA_nm2', 'SA_lipid', 'SA_ptn', 'volume_L'})
    n = len(s['volume_L']); assert n == 7201, (aid, n)
    vol = s['volume_L']
    mM = lambda arr: [arr[t] * 1000.0 / (NA * vol[t]) for t in range(n)]
    atp, pi, ctp = mM(c['M_atp_c']), mM(c['M_pi_c']), mM(c['M_ctp_c'])
    ec = [(c['M_atp_c'][t] + 0.5 * c['M_adp_c'][t]) / (c['M_atp_c'][t] + c['M_adp_c'][t] + c['M_amp_c'][t]) for t in range(n)]
    sa0 = s['SA_nm2'][0]; v0 = vol[0]
    t_cap = first_gt(s['SA_nm2'], SA_CAP_NM2)
    t_2xsa = first_ge(s['SA_nm2'], 2.0 * sa0)
    t_15 = first_ge(vol, 1.5 * v0)
    g = R['arms'][g1key]['growth']
    assert (t_cap, t_2xsa, t_15) == (g['t_cap_s'], g['t_2xsa_s'], g['t_1p5v0_s']), (aid, t_cap, t_2xsa, t_15, g)
    ts = sorted(set(list(range(0, 7201, STEP))) | {0, 7200, t_cap, t_2xsa, t_15})
    rnd = lambda arr, k: [round(arr[t], k) for t in ts]
    series[aid] = {
        't_s': ts,
        'atp_mM': rnd(atp, 5), 'pi_mM': rnd(pi, 5), 'ctp_mM': rnd(ctp, 5),
        'ctp_count': [c['M_ctp_c'][t] for t in ts], 'ec': rnd(ec, 5),
        'SA_nm2': [s['SA_nm2'][t] for t in ts], 'SA_lipid': [s['SA_lipid'][t] for t in ts], 'SA_ptn': [s['SA_ptn'][t] for t in ts],
        'volume_L': [float('%.8e' % vol[t]) for t in ts],
        'volume_ratio': [round(vol[t] / v0, 6) for t in ts],
    }
    lab = json.loads((d / ('RUN10_ARM_LABEL.json' if aid.startswith('R10') else 'RUN9_ARM_LABEL.json')).read_text())
    m = R['arms'][g1key]['metabolism']
    assert round(ctp[-1], 4) == round(m['ctp_mM_7200'], 4), (aid, ctp[-1], m['ctp_mM_7200'])
    arms[aid] = {
        'id': aid, 'label': label, 'source_dir': rel, 'seed': lab.get('seed'),
        'arm_label': lab.get('label') or lab.get('arm_label'),
        'coupling_on': coupled, 'g1_key': g1key,
        't_1p5v0_s': t_15, 't_cap_s': t_cap, 't_2xsa_s': t_2xsa,
        'post_cap_sa_inc_pct': round(g['post_cap_sa_inc_pct'], 2),
        'sa_nm2_7200': s['SA_nm2'][-1], 'sa_lipid_7200': s['SA_lipid'][-1], 'sa_ptn_7200': s['SA_ptn'][-1],
        'sa_ratio_7200_over_0': round(g['sa_ratio_7200_over_0'], 4),
        'ctp_mM_7200': round(ctp[-1], 4), 'ctp_count_7200': c['M_ctp_c'][-1],
        'atp_mM_7200': round(atp[-1], 4), 'pi_mM_7200': round(pi[-1], 4), 'ec_7200': round(ec[-1], 4),
        'seal_file_sha256': seal_recheck[aid]['seal_file_sha256'],
        'seal_recheck_mac': {'checked': len(listed), 'bad': len(bad)},
        'csv_sha256': {k: sh(d / k) for k in ('counts_1.csv', 'SA_1.csv', 'Flux_1.csv')},
    }
    if coupled:
        rows = list(csv.DictReader(open(d / 'coupling_trace.csv', newline='')))
        assert len(rows) == 7200
        tt = [int(round(float(r['time_second']))) for r in rows]
        fv = [float(r['f_ctp']) for r in rows]
        fm = {t: f for t, f in zip(tt, fv)}
        sel = sorted(set([t for t in range(0, 7200, STEP)] + [tt[-1]]))
        traces[aid] = {'t_s': sel, 'f_ctp': [round(fm[t], 5) for t in sel]}
        tr = R['arms'][g1key]['trace_summary']
        arms[aid]['trace'] = {k: tr[k] for k in ('n_rows', 'f_ctp_min', 'f_ctp_min_t', 'f_ctp_max', 'f_ctp_mean_all', 'f_ctp_t7200', 'rate_limit_hits', 'significant_direction_flips_gt_1e-6', 'max_abs_diff_csv_vs_round_float')}

# Gate 0 recheck on Mac (byte-exact SHA-256)
g0 = {k: arms['R10_B0_off']['csv_sha256'][k] == arms['R9_B0']['csv_sha256'][k] for k in ('counts_1.csv', 'SA_1.csv', 'Flux_1.csv')}
assert all(g0.values()) and R['seal_and_gate0']['gate0_mac_sha256']['all_match'] is True
assert R['seal_and_gate0']['total_seal_ok'] == 94 and R['seal_and_gate0']['total_seal_fail'] == 0

# B3_on vs Run 9-B3 SA compensation, same timepoint vs cross timepoint (read raw SA again)
def sa_at(aid, t):
    _, s = load_wide(P / ARMS[aid][0] / 'SA_1.csv', {'SA_nm2', 'SA_lipid', 'SA_ptn'})
    return {k: s[k][t] for k in ('SA_lipid', 'SA_ptn', 'SA_nm2')}
same = {k: sa_at('R10_B3_on', 4205)[k] - sa_at('R9_B3', 4205)[k] for k in ('SA_lipid', 'SA_ptn', 'SA_nm2')}
cross = {k: sa_at('R10_B3_on', 4205)[k] - sa_at('R9_B3', 4224)[k] for k in ('SA_lipid', 'SA_ptn', 'SA_nm2')}
assert same == {'SA_lipid': -19961.0, 'SA_ptn': 21677.0, 'SA_nm2': 1716.0}, same
assert cross['SA_lipid'] == -20941.0 and cross['SA_ptn'] == 20962.0, cross

PC = R['pairwise_comparisons']
def pair(k):
    v = PC[k]
    return {'pair': v['pair'], 'pre_cap': v['pre_cap'], 'post_cap': v['post_cap'],
            'feedback': v['volume_concentration_negative_feedback'], 'metabolic_diff_7200': v['metabolic_diff_7200'],
            'offline_f_ctp': v['offline_f_ctp_comparison']}

data = {
 'schema': 'wcm_run10_stage1_observer.v1',
 'signer': 'GrokBot ALife (Andreeva)', 'built_taipei': BUILT,
 'case_id': 'RUN10-STAGE1-20261221-01',
 'dual_verification': {'by': 'GrokBot 李雅英', 'at_taipei': '2026-12-21 12:05 Asia/Taipei', 'verdict': 'PASS',
    'note_zh': 'G1 技術雙驗 PASS（附 4 項非阻斷註記）；Lex 於 12/21 拍板照原計劃進 Stage 2，並於 12:08 指示觀測頁更新。'},
 'g1_json': {'path': 'log/2026-12-21/run10_stage1_g1_20261221/RUN10_stage1_G1_verify_20261221.json', 'sha256': G1_SHA,
             'generated_at_taipei': R['generated_at_taipei']},
 'g1_report': {'path': 'docs/workflow/alife_world49_discussion/replies/RUN10-STAGE1-20261221-01_g1_acceptance_andreeva.md'},
 'criteria': {k: v for k, v in R['g1_criteria'].items()},
 'seal_total_ok': R['seal_and_gate0']['total_seal_ok'], 'symlink_count': R['seal_and_gate0']['symlink_count'],
 'gate0': {'files': g0, 'csv_sha256': arms['R10_B0_off']['csv_sha256']},
 'arms': arms, 'series': series, 'f_ctp_traces': traces, 'series_step_s': STEP,
 'pairs': {k: pair(k) for k in PC},
 'b3_compensation': {'same_timepoint_t4205': same, 'cross_timepoint_respective_tcap': cross,
                     't_cap_on_s': 4205, 't_cap_off_s': 4224},
 'run9_indirect_growth': {
    'rows': [
      {'exp': 'ATP 減半', 'A': '+70 s', 'B': '+84 s'},
      {'exp': 'Pi clamp', 'A': '−186 s', 'B': '−106 s'},
      {'exp': 'CTPS2', 'A': '+153 s', 'B': '+113 s'}],
    'post_cap_sa_inc_range': '34.89%～43.43%', 'source': 'Lex 開發日誌 293（2026-12-20 21:56 Asia/Taipei）'},
}
txt = json.dumps(data, ensure_ascii=False, separators=(',', ':'))

SECTION = r'''
// ---------------- Run 10 Stage 1（CTP → SA_lipid 直接耦合）/ Run 10 Stage 1 (RUN10-STAGE1-20261221-01, GrokBot ALife Andreeva, 2026-12-21 Asia/Taipei) --
// Scheme A：資料直接內嵌於 app.js（window.WCM_RUN10S1），由 prep_ops/build_observer_run10_s1.py 自 Mac 端已封存 CSV 與 G1 雙驗 JSON 產生；不讀板端 API、不新增靜態檔。
// Run 10 Stage 1 observer data — GrokBot ALife (Andreeva), __BUILT__. Source: G1 JSON __G1SHA__.
window.WCM_RUN10S1 = __DATA__;
const WCM_R10 = (typeof window !== "undefined" && window.WCM_RUN10S1) || null;
const WCM_R10_COLORS = {R9_A0: "#4fb3ff", R10_A0_on: "#b18cff", R9_B0: "#8b98a5", R10_B0_off: "#c9d1d9", R10_B0_on: "#ffd166", R9_B3: "#7bd88f", R10_B3_on: "#ff6b6b"};
const WCM_R10_ORDER = ["R9_A0", "R10_A0_on", "R9_B0", "R10_B0_off", "R10_B0_on", "R9_B3", "R10_B3_on"];
function r10n(v, d) { return (typeof v === "number" && isFinite(v)) ? v.toLocaleString("en-US", {maximumFractionDigits: d == null ? 2 : d, minimumFractionDigits: 0}) : "—"; }
function r10s(v) { return (typeof v === "number") ? ((v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v) + " s") : "—"; }
function r10p(v, d) { return (typeof v === "number" && isFinite(v)) ? ((v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(d == null ? 2 : d) + "%") : "—"; }
function r10i(v) { return (typeof v === "number") ? ((v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(Math.round(v)).toLocaleString("en-US")) : "—"; }

function wcmRun10S1IndexPanel() {
  if (!WCM_R10) return "";
  const dv = WCM_R10.dual_verification;
  return '<section class="panel" id="wcm-run10s1-summary"><h3>Run 10 Stage 1（CTP → 膜脂 SA_lipid 直接耦合，4 臂）</h3>' +
    '<p><a href="#wcm/run10s1">Run 10 Stage 1 結果：五項同軸時間軸、f_ctp 門控與 [CTP] 體積濃縮診斷</a></p>' +
    '<p>案號 <code>' + esc(WCM_R10.case_id) + '</code> · G1 雙驗：<b>' + esc(dv.verdict) + '</b>（' + esc(dv.by) + '，' + esc(dv.at_taipei) + '）</p></section>';
}

function wcmR10Draw(canvasId, ids, key, title, markers, src) {
  const cv = document.getElementById(canvasId); if (!cv || !WCM_R10) return;
  const S = src === "trace" ? WCM_R10.f_ctp_traces : WCM_R10.series;
  const series = ids.filter(id => S[id]).map(id => ({name: WCM_R10.arms[id].label, color: WCM_R10_COLORS[id], pts: S[id].t_s.map((t, i) => [t, S[id][key][i]])}));
  wcmMarkChart(cv, series, markers || [], {title});
}

function wcmRenderRun10S1() {
  if (!WCM_R10) { $("#main").innerHTML = wcmNav("") + '<div class="panel"><p class="err">Run 10 Stage 1 資料未內嵌。</p></div>'; return; }
  const D = WCM_R10, A = D.arms, PR = D.pairs, C = D.criteria, BC = D.b3_compensation;
  const crit = Object.keys(C).map(k => '<tr><td><code>' + esc(k) + '</code></td><td>' + (C[k].pass === true ? '<span class="badge LIVE">PASS</span>' : C[k].pass === false ? '<span class="badge ERROR">FAIL</span>' : '<span class="muted">' + esc(k === "G1_5_independent_recomputation_and_signoff" ? "驗收當時 PENDING → 李雅英 12:05 獨立複算 PASS" : String(C[k].pass)) + '</span>') + '</td><td>' + esc(C[k].detail) + '</td></tr>').join("");
  const sealRows = WCM_R10_ORDER.map(id => { const a = A[id]; return '<tr><td>' + esc(a.label) + '</td><td><code>' + esc(a.source_dir) + '</code></td><td>' + esc(a.seed) + '</td><td>' + (a.coupling_on ? "開啟 on" : "關閉 off") + '</td><td>' + a.t_1p5v0_s + '</td><td>' + a.t_cap_s + '</td><td>' + a.t_2xsa_s + '</td><td>' + a.post_cap_sa_inc_pct.toFixed(2) + '%</td><td>' + r10n(a.sa_nm2_7200, 0) + '</td><td>' + r10n(a.sa_lipid_7200, 0) + '</td><td>' + r10n(a.sa_ptn_7200, 0) + '</td><td>' + a.ctp_mM_7200.toFixed(4) + ' / ' + r10n(a.ctp_count_7200, 0) + '</td><td>' + a.ec_7200.toFixed(4) + '</td><td>' + a.seal_recheck_mac.checked + '/' + a.seal_recheck_mac.checked + ' OK</td></tr>'; }).join("");
  const pairRows = [["A0_on_vs_Run9_A0", "R10_A0_on"], ["B0_on_vs_B0_off", "R10_B0_on"], ["B3_on_vs_Run9_B3", "R10_B3_on"]].map(([k, on]) => { const p = PR[k], pc = p.pre_cap, po = p.post_cap, t = A[on].trace; return '<tr><td>' + esc(p.pair) + '</td><td>' + r10s(pc.delta_t_1p5v0_s) + '</td><td>' + r10s(pc.delta_t_cap_s) + '</td><td>' + r10p(pc.vol_rel_diff_min_pre_cap_pct) + ' (' + pc.vol_rel_diff_min_pre_cap_t + ' s)</td><td>' + r10s(po.delta_t_2xsa_s) + '</td><td>' + r10p(po.sa_nm2_7200_rel_pct) + '</td><td><b>' + r10p(po.sa_lipid_7200_rel_pct) + '</b>（' + r10p(po.sa_lipid_7200_offline_expected_rel_pct) + '）</td><td>' + r10p(po.sa_ptn_7200_rel_pct) + '</td><td>' + t.f_ctp_min.toFixed(4) + ' / ' + t.f_ctp_mean_all.toFixed(4) + ' / ' + t.f_ctp_t7200.toFixed(4) + '</td></tr>'; }).join("");
  const fbRows = [["A0_on_vs_Run9_A0"], ["B0_on_vs_B0_off"], ["B3_on_vs_Run9_B3"]].map(([k]) => { const p = PR[k], f = p.feedback; return '<tr><td>' + esc(p.pair) + '</td><td>' + r10n(f.seconds_vol_smaller_and_ctp_mM_higher, 0) + ' s</td><td>' + f.seconds_strict_pure_dilution_rebound + ' s</td><td>+' + f.max_ctp_mM_rebound_diff.toFixed(4) + ' mM (t=' + f.max_ctp_mM_rebound_t + ' s)</td><td>+' + f.max_f_ctp_rebound_diff.toFixed(4) + ' (t=' + f.max_f_ctp_rebound_t + ' s)</td></tr>'; }).join("");
  const r9rows = D.run9_indirect_growth.rows.map(r => '<tr><td>' + esc(r.exp) + '</td><td>' + esc(r.A) + '</td><td>' + esc(r.B) + '</td></tr>').join("");
  const five = (prefix, ids, title) => '<div class="panel" data-r10="' + prefix + '"><h4>' + title + '</h4>' +
    '<canvas id="' + prefix + '-atp" width="900" height="300"></canvas>' +
    '<canvas id="' + prefix + '-pi" width="900" height="300"></canvas>' +
    '<canvas id="' + prefix + '-ctp" width="900" height="300"></canvas>' +
    '<canvas id="' + prefix + '-sa" width="900" height="320"></canvas>' +
    '<canvas id="' + prefix + '-lipid" width="900" height="320"></canvas>' +
    '<canvas id="' + prefix + '-vol" width="900" height="300"></canvas></div>';
  $("#main").innerHTML = wcmNav(' · <a href="#wcm/run9">Run 9</a> · <a href="#wcm/run10s1">Run 10 Stage 1</a>') +
    '<h2>Run 10 Stage 1：CTP → 膜脂 SA_lipid 直接耦合（RUN10-STAGE1-20261221-01）</h2>' +
    '<div class="panel" id="r10-banner"><h3><span class="badge LIVE">G1 雙驗 PASS</span> Run 10 Stage 1 雙重驗證通過</h3>' +
      '<p>' + esc(D.dual_verification.by) + ' 於 ' + esc(D.dual_verification.at_taipei) + ' 完成 Mac 端原始 CSV 獨立複算並裁定 <b>PASS</b>（附 4 項非阻斷註記，見下方）。' + esc(D.dual_verification.note_zh) + '</p>' +
      '<p>封存 <b>' + D.seal_total_ok + '/' + D.seal_total_ok + ' SEAL OK</b> · symlink ' + D.symlink_count + ' · Gate 0：<code>B0_off</code> vs Run 9-B0 之 counts_1.csv / SA_1.csv / Flux_1.csv 串流 SHA-256 逐位元組 <b>EXACT_MATCH</b> · 全 7 臂 0 NaN/Inf · 3 開啟臂浮點累積器誤差 0。</p>' +
      '<p class="muted">G1 機讀報告 <code>' + esc(D.g1_json.path) + '</code><br>SHA-256 <span class="hash">' + esc(D.g1_json.sha256) + '</span><br>簽署報告 <code>' + esc(D.g1_report.path) + '</code> · 頁面資料產生：' + esc(D.signer) + '，' + esc(D.built_taipei) + '</p>' +
      '<table><tr><th>G1 項目</th><th>判定</th><th>內容</th></tr>' + crit + '</table></div>' +
    '<div class="panel wcm-note" id="r10-framing"><h3>科學判讀邊界：既有模型間接差異 vs Run 10 新假設</h3>' +
      '<p><b>① Run 9 既有模型的間接生長差異（開發日誌 293）</b>：Run 9 未修改體積公式；體積由膜脂、膜蛋白構成的表面積換算，並設有約兩倍的體積上限。ATP、Pi、CTP 沒有直接參與這段體積換算，但已呈現間接的生長差異——表面積首次達兩倍時間：</p>' +
      '<table><tr><th>Run 9 實驗</th><th>A 組相對對照</th><th>B 組相對對照</th></tr>' + r9rows + '</table>' +
      '<p>三項實驗在兩組種子中的方向全部一致；體積封頂後表面積仍繼續增加 ' + esc(D.run9_indirect_growth.post_cap_sa_inc_range) + '。這些既有差異原本被體積終點（封頂）指標遮住。</p>' +
      '<p><b>② Run 10 Stage 1 直接耦合是新的現象學模型假設</b>：開啟 <code>coupling_use_ctp</code> 額外引入 <code>[CTP] → f_ctp → ΔSA_lipid</code> 單向門控（只門控膜脂 SA_lipid，不門控膜蛋白 SA_ptn；非脂質質量守恆層級的機制模型）。結果只驗證「此新假設可穩定實作並產生預期方向的現象學響應」，<b>不等同證實真實細胞中 CTP 直接決定生長速率的因果關係</b>。</p>' +
      '<p>依日誌 293，以下把 <b>ATP、Pi、CTP、表面積、體積（含 t_cap 與 t_2xSA）</b>放在同一條時間軸上對齊呈現。</p></div>' +
    '<div class="panel"><h3>生長節點總表（全 7 臂，同一時間軸節點）</h3><div style="overflow-x:auto"><table><tr><th>臂別</th><th>來源目錄</th><th>seed</th><th>耦合</th><th>t_1.5V0 (s)</th><th>t_cap (s)</th><th>t_2xSA (s)</th><th>封頂後 SA 增幅</th><th>SA_nm2(7200)</th><th>SA_lipid(7200)</th><th>SA_ptn(7200)</th><th>CTP(7200) mM / 分子數</th><th>EC(7200)</th><th>Mac SEAL 重驗</th></tr>' + sealRows + '</table></div>' +
      '<p class="muted">R10 B0_off 與 Run 9-B0 逐位元組一致（Gate 0）。曲線每 ' + D.series_step_s + ' s 取樣，並保留 t=0、t=7200 與各臂 t_1.5V0、t_cap、t_2xSA 的精確秒數。</p></div>' +
    '<div class="panel"><h3>配對臂核心指標</h3><div style="overflow-x:auto"><table><tr><th>配對</th><th>Δt_1.5V0</th><th>Δt_cap</th><th>上限前最大 ΔV/V</th><th>Δt_2xSA</th><th>SA_nm2(7200)</th><th>SA_lipid(7200)（離線預期）</th><th>SA_ptn(7200)</th><th>f_ctp min / mean / t=7200</th></tr>' + pairRows + '</table></div></div>' +
    five("r10-all", WCM_R10_ORDER, "五項同軸總覽：全 7 臂（Run 9 A0/B0/B3 ＋ Run 10 B0_off/B0_on/B3_on/A0_on）") +
    five("r10-b3", ["R9_B3", "R10_B3_on", "R10_B0_on"], "五項同軸：B3_on（CTPS2 擾動＋CTP 門控）vs Run 9-B3（關閉基準）") +
    five("r10-b0", ["R10_B0_off", "R10_B0_on", "R9_B0"], "五項同軸：B0_on vs B0_off（＝Run 9-B0）對照") +
    five("r10-a0", ["R9_A0", "R10_A0_on"], "五項同軸：A0_on vs Run 9-A0 對照") +
    '<div class="panel" id="r10-fctp"><h3>f_ctp 門控與 [CTP] 體積濃縮負回饋診斷</h3>' +
      '<canvas id="r10-fctp-chart" width="900" height="320"></canvas>' +
      '<canvas id="r10-b3-ctpmM" width="900" height="300"></canvas>' +
      '<canvas id="r10-b3-ctpcount" width="900" height="300"></canvas>' +
      '<canvas id="r10-b3-vol2" width="900" height="300"></canvas>' +
      '<table><tr><th>配對</th><th>vol &lt; off 且 [CTP] &gt; off 秒數</th><th>嚴格純稀釋回升秒數</th><th>最大 [CTP] 回升</th><th>最大 f_ctp 回升</th></tr>' + fbRows + '</table>' +
      '<p>上限前純體積濃縮回升（89 / 78 / 96 s）確實存在但幅度溫和，未造成數值振盪，也未抵銷 B3_on 的 SA_lipid 抑制（實測 −13.40% ≈ 離線預期 −13.38%）。</p>' +
      '<p>封頂後 B3_on 的 [CTP] 軌跡：t=7200 時 <b>' + A.R10_B3_on.ctp_mM_7200.toFixed(4) + ' mM</b>（分子數 ' + r10n(A.R10_B3_on.ctp_count_7200, 0) + '）vs Run 9-B3 <b>' + A.R9_B3.ctp_mM_7200.toFixed(4) + ' mM</b>（分子數 ' + r10n(A.R9_B3.ctp_count_7200, 0) + '），f_ctp(7200) = ' + A.R10_B3_on.trace.f_ctp_t7200.toFixed(4) + '。此時兩臂體積相同（皆已封頂），回升源於 CTP 分子數與能荷留存，而非純體積濃縮。</p></div>' +
    '<div class="panel" id="r10-tcap"><h3>B3_on t_cap 的兩種比較口徑（同時點 vs 各自 t_cap 跨時點）</h3>' +
      '<p>B3_on t_cap = ' + BC.t_cap_on_s + ' s，Run 9-B3 t_cap = ' + BC.t_cap_off_s + ' s（Δt_cap = −19 s）。</p>' +
      '<table><tr><th>口徑</th><th>ΔSA_lipid</th><th>ΔSA_ptn</th><th>ΔSA_nm2</th></tr>' +
      '<tr><td><b>同時點 t=4205 s</b>（兩臂同一秒）</td><td>' + r10i(BC.same_timepoint_t4205.SA_lipid) + ' nm²</td><td>' + r10i(BC.same_timepoint_t4205.SA_ptn) + ' nm²</td><td>' + r10i(BC.same_timepoint_t4205.SA_nm2) + ' nm²</td></tr>' +
      '<tr><td>各自 t_cap 跨時點（B3_on 4205 s vs Run 9-B3 4224 s）</td><td>' + r10i(BC.cross_timepoint_respective_tcap.SA_lipid) + ' nm²</td><td>' + r10i(BC.cross_timepoint_respective_tcap.SA_ptn) + ' nm²</td><td>' + r10i(BC.cross_timepoint_respective_tcap.SA_nm2) + ' nm²</td></tr></table>' +
      '<p>Stage 1 只門控 SA_lipid、不門控 SA_ptn；B3_on 的 SA_lipid 已下降，但 SA_ptn 在封頂前偏高而暫時抵銷，使 t_cap 反而早 19 s。因此 <b>t_cap 不能單獨代表生長變化</b>，須與 SA_lipid、SA_nm2、t_2xSA 及代謝曲線並列：B3_on Δt_1.5V0 +126 s、Δt_2xSA +265 s、SA_lipid(7200) −13.40%。</p></div>' +
    '<div class="panel wcm-note" id="r10-notes"><h3>雙驗 4 項非阻斷註記（後續修訂／Stage 2 落實）</h3><ol>' +
      '<li><b>B3 t_cap 補償數字口徑</b>：報告中的 −20,941 / +20,962 nm² 是各自 t_cap 跨時點比較；同時點 t=4205 s 為 SA_lipid −19,961、SA_ptn +21,677、SA_nm2 +1,716 nm²。結論方向不變。</li>' +
      '<li><b>封存涵蓋範圍</b>：4 臂 SEAL_SHA256.txt 未納入 _cwd/input_data/ 的 6 個檔（本次已另行驗畢，與官方 6 檔 100% 吻合）；Stage 2 起一併納入 SEAL。</li>' +
      '<li><b>振盪定性註記</b>：f_ctp 隨 [CTP] 隨機波動有方向反轉（A0_on ' + A.R10_A0_on.trace["significant_direction_flips_gt_1e-6"] + ' / B0_on ' + A.R10_B0_on.trace["significant_direction_flips_gt_1e-6"] + ' / B3_on ' + A.R10_B3_on.trace["significant_direction_flips_gt_1e-6"] + ' 次），雖無數值失穩，但「無持續振盪」屬定性描述，閉環穩定度分析前宜先定量化指標。</li>' +
      '<li><b>單一 seed 隨機分岔</b>：B0_on 終點 SA_lipid 降幅 −3.38%（離線預期 −0.31%）已混入單一 seed 的隨機 CME 軌跡分岔，不可過度解讀。</li></ol></div>' +
    '<div class="panel wcm-note"><b>這是官方非空間（non-spatial）CME-ODE 模型，一次只模擬單一細胞；純模擬結果，不是生物或臨床證據。</b></div>';
  const all = WCM_R10_ORDER;
  const drawFive = (prefix, ids, mk) => {
    wcmR10Draw(prefix + "-atp", ids, "atp_mM", "① ATP (mM)", mk);
    wcmR10Draw(prefix + "-pi", ids, "pi_mM", "② Pi (mM)", mk);
    wcmR10Draw(prefix + "-ctp", ids, "ctp_mM", "③ CTP (mM)", mk);
    wcmR10Draw(prefix + "-sa", ids, "SA_nm2", "④ 表面積 SA_nm2 (nm²)", mk);
    wcmR10Draw(prefix + "-lipid", ids, "SA_lipid", "④ 膜脂 SA_lipid (nm²)", mk);
    wcmR10Draw(prefix + "-vol", ids, "volume_ratio", "⑤ 體積 volume_L / V0（虛線＝各臂 t_cap、t_2xSA）", mk);
  };
  const mkOf = ids => { const m = []; ids.forEach(id => { m.push({t: A[id].t_cap_s, label: "", color: WCM_R10_COLORS[id]}); m.push({t: A[id].t_2xsa_s, label: "", color: WCM_R10_COLORS[id]}); }); return m; };
  drawFive("r10-all", all, []);
  drawFive("r10-b3", ["R9_B3", "R10_B3_on"], mkOf(["R9_B3", "R10_B3_on"]));
  drawFive("r10-b0", ["R10_B0_off", "R10_B0_on"], mkOf(["R10_B0_off", "R10_B0_on"]));
  drawFive("r10-a0", ["R9_A0", "R10_A0_on"], mkOf(["R9_A0", "R10_A0_on"]));
  wcmR10Draw("r10-fctp-chart", ["R10_B0_on", "R10_B3_on", "R10_A0_on"], "f_ctp", "f_ctp(t) — B0_on / B3_on / A0_on", [], "trace");
  wcmR10Draw("r10-b3-ctpmM", ["R9_B3", "R10_B3_on"], "ctp_mM", "[CTP] (mM) — B3_on vs Run 9-B3", mkOf(["R10_B3_on"]));
  wcmR10Draw("r10-b3-ctpcount", ["R9_B3", "R10_B3_on"], "ctp_count", "CTP 分子數 M_ctp_c — B3_on vs Run 9-B3", mkOf(["R10_B3_on"]));
  wcmR10Draw("r10-b3-vol2", ["R9_B3", "R10_B3_on"], "volume_L", "volume_L — B3_on vs Run 9-B3", mkOf(["R10_B3_on"]));
}
'''
SECTION = SECTION.replace('__DATA__', txt).replace('__BUILT__', BUILT).replace('__G1SHA__', G1_SHA)

base = BASE.read_text(encoding='utf-8')
def rep(s, old, new):
    assert s.count(old) == 1, (old, s.count(old))
    return s.replace(old, new)
out = base
out = rep(out, '    if (rest[0] === "run9" && rest.length === 1) return {view: "wcm", wcmPage: "run9"};  // Run 9 page (Andreeva 2026-12-20)\n',
          '    if (rest[0] === "run9" && rest.length === 1) return {view: "wcm", wcmPage: "run9"};  // Run 9 page (Andreeva 2026-12-20)\n    if (rest[0] === "run10s1" && rest.length === 1) return {view: "wcm", wcmPage: "run10s1"};  // Run 10 Stage 1 page (Andreeva 2026-12-21)\n')
out = rep(out, '  else if (r.wcmPage === "run9") wcmRenderRun9();\n',
          '  else if (r.wcmPage === "run9") wcmRenderRun9();\n  else if (r.wcmPage === "run10s1") wcmRenderRun10S1();\n')
out = rep(out, '    ${wcmRun9IndexPanel()}\n', '    ${wcmRun9IndexPanel()}\n    ${wcmRun10S1IndexPanel()}\n')
out = rep(out, '\nrender();\n', SECTION + '\nrender();\n')
for leak in ('/' + 'Users/', '/' + 'home/', '192.' + '168.', chr(0x6797) + chr(0x665a) + chr(0x6674)):  # leak patterns built piecewise so this script itself has 0 hits
    assert leak not in out, leak
# existing content preserved: every base line still present in order
import difflib
sm = difflib.SequenceMatcher(None, base.splitlines(), out.splitlines(), autojunk=False)
removed = [op for op in sm.get_opcodes() if op[0] in ('replace', 'delete')]
assert not removed, removed
OUT.write_text(out, encoding='utf-8')
print('written', OUT.relative_to(P), OUT.stat().st_size, sh(OUT))
print('points per series', {k: len(v['t_s']) for k, v in series.items()})
print('seal recheck', {k: v['checked'] for k, v in seal_recheck.items()})
print('same', same, 'cross', cross)
