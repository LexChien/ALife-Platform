// World observer v1 (Plan 49 §11). Author: Grok Bot ALife Project - Andreeva, 2026-11-29 (Asia/Taipei).
// Read-only: everything drawn comes from /data/ (exported by tools/world_viewer/export_viewer_data.py from real
// run outputs). When a file is missing the panel says so; nothing is synthesised.
"use strict";
const $ = (id) => document.getElementById(id);
const NA = "無資料 / no data";
const state = { manifest: null, w0: {}, cell: null, minp: null };

// ---------------------------------------------------------------- helpers
async function getJSON(p) { const r = await fetch("data/" + p); if (!r.ok) throw new Error(p + " HTTP " + r.status); return r.json(); }
async function getF32(p) { const r = await fetch("data/" + p); if (!r.ok) throw new Error(p + " HTTP " + r.status); return new Float32Array(await r.arrayBuffer()); }
const VIRIDIS = [[68,1,84],[72,40,120],[62,74,137],[49,104,142],[38,130,142],[31,158,137],[53,183,121],[109,205,89],[180,222,44],[253,231,37]];
function cmap(t) {
  if (!(t >= 0)) t = 0; if (t > 1) t = 1;
  const x = t * (VIRIDIS.length - 1), i = Math.min(Math.floor(x), VIRIDIS.length - 2), f = x - i;
  const a = VIRIDIS[i], b = VIRIDIS[i + 1];
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f];
}
function fmt(x, n = 4) { if (x === null || x === undefined || Number.isNaN(x)) return "—"; const a = Math.abs(x); return (a !== 0 && (a < 1e-3 || a >= 1e6)) ? x.toExponential(n - 1) : (+x.toFixed(n)).toString(); }
function esc(s) { return String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c])); }
function clear(cv) { const g = cv.getContext("2d"); g.clearRect(0, 0, cv.width, cv.height); return g; }
function noData(cv, msg) { const g = clear(cv); g.fillStyle = "#8fa0b8"; g.font = "14px sans-serif"; g.fillText(msg || NA, 12, 24); }

// Line chart: series = [{x:[], y:[], color, label}], opts {cursorX, ylog, xlabel, hline}
function lineChart(cv, series, opts = {}) {
  const g = clear(cv), W = cv.width, H = cv.height, L = 64, R = 10, T = 18, B = 26;
  let xs = [], ys = [];
  series.forEach((s) => { s.x.forEach((v, i) => { if (s.y[i] !== null && Number.isFinite(s.y[i])) { xs.push(v); ys.push(s.y[i]); } }); });
  if (!xs.length) return noData(cv);
  let x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = opts.y0 ?? Math.min(...ys), y1 = opts.y1 ?? Math.max(...ys);
  if (y1 === y0) { y1 += Math.abs(y1) * 0.01 + 1e-12; y0 -= Math.abs(y0) * 0.01 + 1e-12; }
  if (x1 === x0) x1 = x0 + 1;
  const X = (v) => L + (v - x0) / (x1 - x0) * (W - L - R), Y = (v) => H - B - (v - y0) / (y1 - y0) * (H - T - B);
  g.strokeStyle = "#2b3548"; g.fillStyle = "#8fa0b8"; g.font = "11px Menlo,monospace";
  for (let k = 0; k <= 4; k++) { const v = y0 + (y1 - y0) * k / 4; g.beginPath(); g.moveTo(L, Y(v)); g.lineTo(W - R, Y(v)); g.stroke(); g.fillText(fmt(v, 4), 2, Y(v) + 4); }
  for (let k = 0; k <= 4; k++) { const v = x0 + (x1 - x0) * k / 4; g.fillText(fmt(v, 4), X(v) - 12, H - 8); }
  if (opts.xlabel) g.fillText(opts.xlabel, W - R - 8 * opts.xlabel.length, H - 8);
  series.forEach((s, si) => {
    g.strokeStyle = s.color; g.lineWidth = 1.4; g.beginPath(); let pen = false;
    for (let i = 0; i < s.x.length; i++) { const v = s.y[i]; if (v === null || !Number.isFinite(v)) { pen = false; continue; } const px = X(s.x[i]), py = Y(v); pen ? g.lineTo(px, py) : g.moveTo(px, py); pen = true; }
    g.stroke(); g.fillStyle = s.color; g.fillText(s.label || "", L + 6 + si * 130, 12);
  });
  if (opts.cursorX !== undefined) { g.strokeStyle = "#ffcc66"; g.beginPath(); g.moveTo(X(opts.cursorX), T); g.lineTo(X(opts.cursorX), H - B); g.stroke(); }
  return { X, Y };
}

// Histogram with optional vertical lines / shaded band
function histogram(cv, values, opts = {}) {
  const v = values.filter((a) => a !== null && Number.isFinite(a));
  if (!v.length) return noData(cv);
  const lo = opts.lo ?? Math.min(...v), hi = opts.hi ?? Math.max(...v), nb = opts.bins || 60;
  const cnt = new Array(nb).fill(0); v.forEach((a) => { let k = Math.floor((a - lo) / (hi - lo) * nb); if (k < 0) k = 0; if (k >= nb) k = nb - 1; cnt[k]++; });
  const g = clear(cv), W = cv.width, H = cv.height, L = 50, R = 10, T = 14, B = 26, mx = Math.max(...cnt);
  const X = (a) => L + (a - lo) / (hi - lo) * (W - L - R);
  if (opts.band) { g.fillStyle = "rgba(95,211,141,0.12)"; g.fillRect(X(opts.band[0]), T, X(opts.band[1]) - X(opts.band[0]), H - T - B); }
  g.fillStyle = "#6f9be8";
  const ylog = opts.log;
  cnt.forEach((c, k) => { if (!c) return; const h = ylog ? Math.log10(c + 1) / Math.log10(mx + 1) : c / mx; const x = L + k / nb * (W - L - R); g.fillRect(x, H - B - h * (H - T - B), (W - L - R) / nb - 1, h * (H - T - B)); });
  g.fillStyle = "#8fa0b8"; g.font = "11px Menlo,monospace";
  for (let k = 0; k <= 4; k++) { const a = lo + (hi - lo) * k / 4; g.fillText(fmt(a, 3), X(a) - 10, H - 8); }
  g.fillText((ylog ? "log " : "") + "max " + mx, 2, 12);
  (opts.vlines || []).forEach(([a, col]) => { g.strokeStyle = col; g.lineWidth = 1.5; g.beginPath(); g.moveTo(X(a), T); g.lineTo(X(a), H - B); g.stroke(); });
  g.fillText("n=" + v.length, W - 80, 12);
}

// ---------------------------------------------------------------- tabs
document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll("#tabs button").forEach((x) => x.classList.toggle("on", x === b));
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("on", t.id === "tab-" + b.dataset.tab));
}));

function openTabFromHash() { const m = /tab=(\w+)/.exec(location.hash); if (m) { const b = document.querySelector(`#tabs button[data-tab="${m[1]}"]`); if (b) b.click(); } }
window.addEventListener("hashchange", openTabFromHash); openTabFromHash();

// ---------------------------------------------------------------- W0 world
const W = { id: null, meta: null, frames: null, totals: null, events: null, idx: 0, sp: 0, timer: null, range: null };
async function loadW0(id) {
  W.id = id;
  if (!state.w0[id]) {
    const meta = await getJSON(id + "/meta.json");
    const [frames, totals, events] = await Promise.all([getF32(id + "/frames.f32"), getJSON(id + "/totals.json"), getJSON(id + "/events.json")]);
    const need = meta.frame_ticks.length * meta.species.length * meta.nx * meta.ny;
    if (frames.length !== need) throw new Error(`${id}: frames.f32 has ${frames.length} values, expected ${need}`);
    state.w0[id] = { meta, frames, totals, events };
  }
  Object.assign(W, state.w0[id]);
  $("w0-sp").innerHTML = W.meta.species.map((s, i) => `<option value="${i}">${s}</option>`).join("");
  W.sp = 0; W.idx = 0;
  const sl = $("w0-slider"); sl.max = W.meta.frame_ticks.length - 1; sl.value = 0;
  const m = W.meta;
  $("w0-prov").innerHTML = [
    `來源 run / source: ${esc(m.source_run)}`, `模式 / mode: <b>${esc(m.mode)}</b> — ${esc(m.note)}`,
    `格點 / grid: ${m.nx}×${m.ny}, dx = ${m.dx_m} m, 1 tick = ${m.tick_seconds} s (1 模擬日 / sim-day), steps = ${m.steps}, seed = ${m.seed}`,
    `邊界 / boundary: ${esc(m.boundary || NA)}; backend ${esc(m.backend)}; 狀態 / status ${esc(m.status || NA)}`,
    `帳本最大累積相對殘差 / ledger max cum. rel. residual: ${fmt(m.ledger_max_cum_rel_residual)}`,
    `final_state_hash: ${esc(m.final_state_hash || NA)}`, `frames.f32 sha256: ${esc(m.frames_sha256)}`,
    `畫面數 / frames: ${m.frame_ticks.length}（tick ${m.frame_ticks[0]}–${m.frame_ticks[m.frame_ticks.length - 1]}）`].join("<br>");
  const hf = /frame=(\d+)/.exec(location.hash), hs = /sp=(\d+)/.exec(location.hash);
  if (hs && +hs[1] < W.meta.species.length) { W.sp = +hs[1]; $("w0-sp").value = W.sp; }
  if (hf) { W.idx = Math.min(+hf[1], W.meta.frame_ticks.length - 1); sl.value = W.idx; }
  drawW0();
}
function w0Range(sp) {
  const r = W.meta.per_frame_range[W.meta.species[sp]];
  if ($("w0-scale").value === "frame") return [r.min[W.idx], r.max[W.idx]];
  return [Math.min(...r.min), Math.max(...r.max)];
}
function drawW0() {
  const m = W.meta, cv = $("w0-map"), g = cv.getContext("2d"), nx = m.nx, ny = m.ny, S = m.species.length;
  const off = (W.idx * S + W.sp) * nx * ny, [lo, hi] = w0Range(W.sp); W.range = [lo, hi];
  const img = g.createImageData(nx, ny);
  for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) {
    const v = W.frames[off + i * ny + j], c = cmap((v - lo) / (hi - lo || 1)), p = (j * nx + i) * 4; // x = i (column), y = j (row)
    img.data[p] = c[0]; img.data[p + 1] = c[1]; img.data[p + 2] = c[2]; img.data[p + 3] = 255;
  }
  const tmp = document.createElement("canvas"); tmp.width = nx; tmp.height = ny; tmp.getContext("2d").putImageData(img, 0, 0);
  g.imageSmoothingEnabled = false; g.drawImage(tmp, 0, 0, cv.width, cv.height);
  const tick = m.frame_ticks[W.idx], prevTick = W.idx ? m.frame_ticks[W.idx - 1] : -1;
  const sx = cv.width / nx, sy = cv.height / ny;
  W.events.filter((e) => (e.type === "resource_pulse" || e.type === "command_applied") && e.payload && Array.isArray(e.payload.cell) && e.tick > prevTick && e.tick <= tick).forEach((e) => {
    const [i, j] = e.payload.cell; g.strokeStyle = e.payload.species === m.species[W.sp] ? "#ff5050" : "#ffffff"; g.lineWidth = 2;
    g.strokeRect(i * sx - 3, j * sy - 3, sx + 6, sy + 6);
  });
  const day = tick, yr = (day / 365).toFixed(2);
  $("w0-tick").textContent = `tick ${tick} / ${m.steps}（模擬第 ${day} 天，約 ${yr} 年 / sim-day ${day}, ~${yr} y）· 畫面 frame ${W.idx + 1}/${m.frame_ticks.length} · ${m.species[W.sp]} 色階 ${fmt(lo)}–${fmt(hi)} mol/格`;
  const lg = clear($("w0-legend")), LW = $("w0-legend").width;
  for (let x = 0; x < LW; x++) { const c = cmap(x / (LW - 1)); lg.fillStyle = `rgb(${c[0]|0},${c[1]|0},${c[2]|0})`; lg.fillRect(x, 0, 1, 14); }
  lg.fillStyle = "#dde3ea"; lg.font = "11px Menlo"; lg.fillText(fmt(lo), 2, 26); lg.fillText(fmt(hi), LW - 60, 26); lg.fillText("mol/格 cell · 方框＝本區間脈衝或命令 boxes = pulses/commands", 70, 26);
  const t = W.totals, sp = m.species[W.sp];
  lineChart($("w0-totals"), [{ x: t.tick, y: t[sp], color: "#6f9be8", label: sp + " total (mol)" }], { cursorX: tick, xlabel: "tick" });
  const near = W.events.filter((e) => Math.abs(e.tick - tick) <= 50).slice(0, 80);
  $("w0-events").innerHTML = near.length ? near.map((e) => `t=${e.tick} #${e.seq} <b>${esc(e.type)}</b> ${esc(JSON.stringify(e.payload).slice(0, 160))}`).join("<br>") : "±50 tick 內沒有事件 / no events within ±50 ticks";
}
$("w0-map").addEventListener("mousemove", (ev) => {
  if (!W.meta) return; const cv = $("w0-map"), r = cv.getBoundingClientRect();
  const i = Math.floor((ev.clientX - r.left) / r.width * W.meta.nx), j = Math.floor((ev.clientY - r.top) / r.height * W.meta.ny);
  if (i < 0 || j < 0 || i >= W.meta.nx || j >= W.meta.ny) return;
  const S = W.meta.species.length, base = W.idx * S * W.meta.nx * W.meta.ny + i * W.meta.ny + j;
  $("w0-hover").textContent = `格 cell (${i}, ${j}) — ` + W.meta.species.map((s, k) => `${s} = ${fmt(W.frames[base + k * W.meta.nx * W.meta.ny], 6)} mol`).join(", ");
});
function setIdx(k) { if (!W.meta) return; W.idx = Math.max(0, Math.min(W.meta.frame_ticks.length - 1, k)); $("w0-slider").value = W.idx; drawW0(); }
$("w0-slider").addEventListener("input", (e) => setIdx(+e.target.value));
$("w0-prev").onclick = () => setIdx(W.idx - 1); $("w0-next").onclick = () => setIdx(W.idx + 1);
$("w0-sp").onchange = (e) => { W.sp = +e.target.value; drawW0(); };
$("w0-scale").onchange = () => drawW0();
$("w0-run").onchange = (e) => loadW0(e.target.value).catch(showErr);
$("w0-play").onclick = () => {
  if (W.timer) { clearInterval(W.timer); W.timer = null; $("w0-play").textContent = "▶ 播放 Play"; return; }
  $("w0-play").textContent = "⏸ 暫停 Pause";
  W.timer = setInterval(() => { if (W.idx >= W.meta.frame_ticks.length - 1) setIdx(0); else setIdx(W.idx + 1); }, 1000 / +$("w0-speed").value);
};
$("w0-speed").onchange = () => { if (W.timer) { $("w0-play").click(); $("w0-play").click(); } };

// ---------------------------------------------------------------- cell division
function statusCls(s) { return /PASS/.test(s) ? "pass" : /FAIL/.test(s) ? "fail" : "na"; }
async function loadCell(id) {
  const [summary, divs] = await Promise.all([getJSON(id + "/summary.json"), getJSON(id + "/divisions.json")]);
  state.cell = { id, summary, divs };
  const m4 = summary.M4 || {};
  const rows = Object.entries(summary.gates_status).map(([k, v]) => `<tr><td>${esc(k)}</td><td class="${statusCls(String(v))}">${esc(v ?? "資訊（無 status 欄）/ info, no status field")}</td></tr>`).join("");
  const key = [["嚴格 M4 / strict M4", m4.status], ["分裂數 / divisions", m4.n_divisions], ["體積偏差 >10% / dev >10%", m4.n_divisions_dev_gt_10pct],
    ["最大體積偏差 / max vol. dev.", m4.volume_deviation_max], ["最大位點偏移 / max site offset", m4.site_offset_max_of_length],
    ["位點超出 ±10% / sites outside", m4.n_sites_outside_centre_10pct], ["已建立 / established", m4.n_min_established_final],
    ["未建立 / not established", m4.n_min_not_established_final], ["需重跑細胞 / cells re-run", m4.cells_needing_min_retry],
    ["週期中位 / period median (s)", m4.min_period_median_s], ["倍增中位 / doubling median (s)", m4.doubling_median_s]]
    .map(([k, v]) => `<tr><td>${k}</td><td class="${typeof v === "string" ? statusCls(v) : ""}">${v === undefined || v === null ? NA : esc(typeof v === "number" ? fmt(v, 6) : v)}</td></tr>`).join("");
  $("cell-gates").innerHTML = `<div class="row"><div class="col"><h3>門檻 / Gates — ${esc(summary.source_run)}</h3><table>${rows}</table></div><div class="col"><h3>M4 重點 / M4 key numbers</h3><table>${key}</table></div></div>`;
  const gens = [...new Set(divs.gen)].sort((a, b) => a - b);
  $("c-gen").innerHTML = `<option value="all">全部 all (${divs.gen.length})</option>` + gens.map((g) => `<option value="${g}">gen ${g}</option>`).join("");
  $("c-gens").innerHTML = "<table><tr><th>gen</th><th>sim_time_s</th><th>not_ready</th><th>dead</th><th>self-made lipid</th><th>Min wall s</th></tr>" +
    summary.generations.map((g, i) => `<tr><td>${g.gen}</td><td>${fmt(g.sim_time_s, 6)}</td><td>${g.not_ready}</td><td>${g.dead}</td><td>${fmt(g.self_made_lipid_fraction_mean, 4)}</td><td>${fmt(i ? g.min_wall_s - summary.generations[i - 1].min_wall_s : g.min_wall_s, 4)}</td></tr>`).join("") + "</table>";
  drawCell();
}
function drawCell() {
  const C = state.cell; if (!C) return; const d = C.divs, sel = $("c-gen").value;
  const idx = d.gen.map((g, i) => i).filter((i) => sel === "all" || d.gen[i] === +sel);
  const pick = (k) => d[k] ? idx.map((i) => d[k][i]) : [];
  histogram($("c-dev"), pick("volume_deviation"), { lo: 0, hi: Math.max(0.12, ...pick("volume_deviation").filter(Number.isFinite)), vlines: [[0.1, "#ff6b6b"]], log: true });
  histogram($("c-site"), pick("site_fraction"), { lo: 0.35, hi: 0.65, band: [0.4, 0.6], vlines: [[0.5, "#ffcc66"]], log: true });
  histogram($("c-per"), pick("min_period_s"), { lo: 25, hi: 60, vlines: [[30, "#ff6b6b"]] });
  const cv = $("c-onset"), on = pick("min_onset_s"), dev = pick("volume_deviation"), est = pick("min_established");
  if (!on.length) noData(cv); else {
    const pts = on.map((o, k) => [o, dev[k], est[k]]).filter((p) => p[0] !== null);
    const g = clear(cv), Wd = cv.width, H = cv.height, L = 50, B = 26, T = 14, xm = Math.max(...pts.map((p) => p[0])), ym = Math.max(0.12, ...pts.map((p) => p[1]));
    g.strokeStyle = "#ff6b6b"; g.beginPath(); const y10 = H - B - 0.1 / ym * (H - T - B); g.moveTo(L, y10); g.lineTo(Wd - 10, y10); g.stroke();
    pts.forEach((p) => { g.fillStyle = p[2] ? "rgba(111,155,232,0.5)" : "#ff9f43"; g.fillRect(L + p[0] / xm * (Wd - L - 10) - 1, H - B - p[1] / ym * (H - T - B) - 1, 3, 3); });
    g.fillStyle = "#8fa0b8"; g.font = "11px Menlo"; g.fillText("onset s → max " + fmt(xm), Wd - 200, H - 8); g.fillText("dev max " + fmt(ym, 3), 2, 12);
    g.fillText("藍＝已建立 橘＝未建立 / blue established, orange not; 無起振者不畫 / no-onset cells omitted: " + (on.length - pts.length), L + 4, 26);
  }
  const k = {}; pick("min_retry_kinds").forEach((x) => { k[x || "none"] = (k[x || "none"] || 0) + 1; });
  $("c-kinds").innerHTML = Object.keys(k).length ? "<table>" + Object.entries(k).sort((a, b) => b[1] - a[1]).map(([a, b]) => `<tr><td>${esc(a)}</td><td>${b}</td></tr>`).join("") + "</table><div>C＝接續同一模擬 continue · F＝換 seed 重跑 fresh re-seed</div>" : NA;
  const devs = pick("volume_deviation").filter(Number.isFinite), ne = est.filter((x) => x === false).length;
  $("c-gen-info").textContent = `n=${idx.length} · max dev ${fmt(Math.max(...devs), 6)} · >10%: ${devs.filter((x) => x > 0.1).length} · 未建立 not established: ${ne}`;
}
$("c-gen").onchange = drawCell;

// ---------------------------------------------------------------- lineage
let LIN = null;
async function loadLineage(id) {
  const lin = await getJSON(id + "/lineage.json");
  const by = new Map(), kids = new Map();
  lin.rows.forEach((r) => { by.set(r[0], r); if (r[1] !== null) { if (!kids.has(r[1])) kids.set(r[1], []); kids.get(r[1]).push(r[0]); } });
  const founders = lin.rows.filter((r) => r[1] === null).map((r) => r[0]);
  const dbl = lin.rows.map((r) => r[3]).filter(Number.isFinite);
  LIN = { lin, by, kids, founders, dlo: Math.min(...dbl), dhi: Math.max(...dbl), pts: [] };
  $("l-founder").innerHTML = founders.map((f) => `<option>${esc(f)}</option>`).join("");
  $("l-info").textContent = `${lin.rows.length} 筆紀錄 / records, ${founders.length} 始祖 / founders, 來源 source ${lin.source}; 倍增 doubling ${fmt(LIN.dlo, 6)}–${fmt(LIN.dhi, 6)} s`;
  drawTree();
}
function drawTree() {
  const cv = $("l-tree"), g = clear(cv), f = $("l-founder").value; if (!LIN) return noData(cv);
  const levels = []; (function walk(u, d) { (levels[d] = levels[d] || []).push(u); (LIN.kids.get(u) || []).sort().forEach((c) => walk(c, d + 1)); })(f, 0);
  const pos = new Map(), H = cv.height, Wd = cv.width; LIN.pts = [];
  levels.forEach((lv, d) => lv.forEach((u, k) => pos.set(u, [ (k + 0.5) / lv.length * Wd, 30 + d * (H - 60) / Math.max(1, levels.length - 1) ])));
  g.strokeStyle = "#3a4a66";
  pos.forEach((p, u) => { const par = LIN.by.get(u)[1]; if (par !== null && pos.has(par)) { const q = pos.get(par); g.beginPath(); g.moveTo(q[0], q[1]); g.lineTo(p[0], p[1]); g.stroke(); } });
  pos.forEach((p, u) => {
    const r = LIN.by.get(u), c = cmap((r[3] - LIN.dlo) / (LIN.dhi - LIN.dlo || 1));
    g.fillStyle = Number.isFinite(r[3]) ? `rgb(${c[0]|0},${c[1]|0},${c[2]|0})` : "#555"; g.beginPath(); g.arc(p[0], p[1], 6, 0, 7); g.fill();
    if (r[4] > 0) { g.fillStyle = "#ff4d4d"; g.beginPath(); g.arc(p[0] + 6, p[1] - 6, 3, 0, 7); g.fill(); }
    LIN.pts.push([p[0], p[1], r]);
  });
  g.fillStyle = "#8fa0b8"; g.font = "11px Menlo"; levels.forEach((lv, d) => g.fillText(`gen ${d} (${lv.length})`, 4, 30 + d * (H - 60) / Math.max(1, levels.length - 1) - 8));
}
$("l-founder").onchange = drawTree;
$("l-tree").addEventListener("mousemove", (ev) => {
  if (!LIN) return; const cv = $("l-tree"), r = cv.getBoundingClientRect(), x = (ev.clientX - r.left) * cv.width / r.width, y = (ev.clientY - r.top) * cv.height / r.height;
  let best = null, bd = 100; LIN.pts.forEach((p) => { const dd = (p[0] - x) ** 2 + (p[1] - y) ** 2; if (dd < bd) { bd = dd; best = p[2]; } });
  if (best) $("l-hover").textContent = `${best[0]} ← parent ${best[1] ?? "—"} · gen ${best[2]} · doubling ${fmt(best[3], 6)} s · mutated loci ${best[4]} · genome ${best[5]}`;
});

// ---------------------------------------------------------------- Min probe
async function loadMin(id) {
  const meta = await getJSON(id + "/meta.json"); const fr = await getF32(id + "/frames.f32");
  if (fr.length !== meta.cells * meta.frames * meta.voxels) throw new Error("min probe size mismatch");
  state.minp = { meta, fr };
  $("m-cell").innerHTML = Array.from({ length: meta.cells }, (_, i) => `<option value="${i}">cell ${i}</option>`).join("");
  drawMin();
}
function drawMin() {
  const P = state.minp; if (!P) return; const { meta, fr } = P, c = +$("m-cell").value, F = meta.frames, N = meta.voxels, base = c * F * N;
  let vmax = 0; for (let k = 0; k < F * N; k++) vmax = Math.max(vmax, fr[base + k]);
  const cv = $("m-kymo"), g = cv.getContext("2d"), img = g.createImageData(F, N);
  for (let f = 0; f < F; f++) for (let x = 0; x < N; x++) { const col = cmap(fr[base + f * N + x] / (vmax || 1)), p = (x * F + f) * 4; img.data[p] = col[0]; img.data[p + 1] = col[1]; img.data[p + 2] = col[2]; img.data[p + 3] = 255; }
  const tmp = document.createElement("canvas"); tmp.width = F; tmp.height = N; tmp.getContext("2d").putImageData(img, 0, 0);
  g.imageSmoothingEnabled = false; g.drawImage(tmp, 0, 0, cv.width, cv.height);
  const t = [], a = [], h = N / 2; const prof = new Array(N).fill(0);
  for (let f = 0; f < F; f++) { let l = 0, r = 0, tot = 0; for (let x = 0; x < N; x++) { const v = fr[base + f * N + x]; tot += v; (x < h ? (l += v) : (r += v)); prof[x] += v / F; } t.push(f * meta.frame_s); a.push(tot ? (l - r) / tot : null); }
  lineChart($("m-asym"), [{ x: t, y: a, color: "#6f9be8", label: "(L−R)/membrane MinD" }], { y0: -1, y1: 1, xlabel: "s" });
  lineChart($("m-prof"), [{ x: prof.map((_, i) => (i + 0.5) * meta.dx_um), y: prof, color: "#5fd38d", label: "mean membrane MinD (0–220 s)" }], { xlabel: "µm" });
  $("m-info").textContent = `${meta.cells} cells × ${meta.frames} frames (${meta.frame_s} s) × ${meta.voxels} voxels (${meta.dx_um} µm) · 此細胞最大值 max ${fmt(vmax, 5)} · 來源 ${meta.source}`;
}
$("m-cell").onchange = drawMin;

// ---------------------------------------------------------------- P7 / P8 / Min validation
async function loadP78(id) {
  try {
    const p7 = await getJSON(id + "/p7.json");
    const t = p7.t_s.map((x) => x / 3600), a0 = Math.max(...p7.atp_mean.filter(Number.isFinite));
    lineChart($("p7-chart"), [{ x: t, y: p7.atp_mean.map((v) => v / a0), color: "#6f9be8", label: "ATP mean / max" },
      { x: t, y: p7.glucose, color: "#ffcc66", label: "glucose (relative)" }, { x: t, y: p7.sat_mean, color: "#5fd38d", label: "saturation mean" }], { xlabel: "h" });
    const P7 = (state.cell && state.cell.summary.P7) || {};
    $("p7-info").textContent = `status ${P7.status ?? NA} · ATP before ${fmt(P7.atp_before, 7)} → after ${fmt(P7.atp_after, 7)} · 63% latency ${fmt(P7.atp_response_latency_63pct_s)} s · doubling ${fmt(P7.doubling_before_median_s)} → ${fmt(P7.doubling_after_median_s)} s`;
  } catch (e) { noData($("p7-chart"), "P7 " + NA + " (" + e.message + ")"); }
  try {
    const p8 = await getJSON(id + "/p8.json"); const P8 = (state.cell && state.cell.summary.P8) || {};
    $("p8-table").innerHTML = `status <span class="${statusCls(String(P8.status))}">${esc(P8.status ?? NA)}</span><table><tr><th>starve_s</th><th>death_frac</th><th>n</th><th>dead</th><th>revived</th></tr>` +
      p8.map((r) => `<tr><td>${r.starve_s}</td><td>${r.death_frac}</td><td>${r.n}</td><td>${r.dead}</td><td>${r.revived}</td></tr>`).join("") + "</table>";
  } catch (e) { $("p8-table").textContent = "P8 " + NA; }
  try {
    const mv = await getJSON(id + "/min_validation.json");
    $("m-val").innerHTML = "<table><tr><th>length µm</th><th>period s</th><th>site</th><th>min/max contrast</th><th>MinD conservation</th></tr>" +
      mv.map((r) => `<tr><td>${r.length_um}</td><td>${fmt(r.period_s)}</td><td>${fmt(r.site_fraction)}</td><td>${fmt(r.contrast_min_over_max)}</td><td>${fmt(r.mind_conservation, 10)}</td></tr>`).join("") + "</table>";
  } catch (e) { $("m-val").textContent = NA; }
}

// ---------------------------------------------------------------- boot
function showErr(e) { $("status").textContent = "錯誤 / error: " + e.message; $("status").style.color = "#ff6b6b"; console.error(e); }
async function boot() {
  const man = await getJSON("manifest.json"); state.manifest = man;
  const by = (k) => man.datasets.filter((d) => d.kind === k);
  $("sources").innerHTML = `<p>匯出時間 / exported at ${esc(man.generated_at)} by ${esc(man.generator)}</p><table><tr><th>id</th><th>kind</th><th>title</th><th>mode / note</th></tr>` +
    man.datasets.map((d) => `<tr><td>${esc(d.id)}</td><td>${esc(d.kind)}</td><td>${esc(d.title)}</td><td>${esc((d.mode || "") + " " + (d.note || ""))}</td></tr>`).join("") + "</table>" +
    `<p>缺少的來源 / missing sources: ${man.missing_sources.length ? esc(man.missing_sources.join(", ")) : "無 / none"}</p>`;
  const w0 = by("w0"), cell = by("cell")[0], minp = by("min_probe")[0];
  const jobs = [];
  if (w0.length) { $("w0-run").innerHTML = w0.map((d) => `<option value="${d.id}">${esc(d.id)} (${esc(d.mode)})</option>`).join(""); jobs.push(loadW0(w0[0].id)); }
  else noData($("w0-map"), "W0 " + NA);
  if (cell) jobs.push(loadCell(cell.id).then(() => Promise.all([loadLineage(cell.id), loadP78(cell.id)])));
  else { $("cell-gates").textContent = "cell_sim " + NA; noData($("l-tree")); }
  if (minp) jobs.push(loadMin(minp.id)); else noData($("m-kymo"), "Min probe " + NA);
  await Promise.all(jobs);
  $("status").textContent = `已載入 / loaded: ${man.datasets.map((d) => d.id).join(", ")} · 匯出 ${man.generated_at}`;
  window.__observerReady = true;
}
boot().catch(showErr);
