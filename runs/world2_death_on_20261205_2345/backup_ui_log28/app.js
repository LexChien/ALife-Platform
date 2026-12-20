// world2 observer front end (ALife Project - Andreeva, 2026-12-05). Read-only.
// Live mode: talks to tools/world2_viewer/serve.py on the board. Archive mode: reads window.W2_ARCHIVE /
// window.W2_ARCHIVE_INDEX embedded by tools/world2_viewer/build_archive.py (no server, no computation on the Mac).
"use strict";
const ARCH = window.W2_ARCHIVE || null, ARCH_INDEX = window.W2_ARCHIVE_INDEX || null;
const MODE = ARCH ? "archive-run" : ARCH_INDEX ? "archive-index" : "live";
const $ = (s, r = document) => r.querySelector(s);
const esc = v => String(v === undefined || v === null ? "—" : v).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt = (v, d = 2) => (typeof v === "number" && isFinite(v)) ? (Math.abs(v) >= 1e5 ? v.toExponential(3) : +v.toFixed(d)) : esc(v);
const DISABLED = "未啟用";
const DEATH_KEYS = ["biological_deaths_total", "biological_deaths_delta"];

// ---------------- data source ----------------
const src = {
  async runs() {
    if (MODE === "archive-index") return {runs: ARCH_INDEX.runs};
    if (MODE === "archive-run") return {runs: [ARCH.summary]};
    return getJSON("api/runs");
  },
  async state(id) { return MODE === "live" ? getJSON(`api/runs/${enc(id)}/state`) : {...ARCH.summary, state: ARCH.state}; },
  async manifest(id) { return MODE === "live" ? getJSON(`api/runs/${enc(id)}/manifest`) : {manifest: ARCH.manifest}; },
  async telemetry(id, through) { return MODE === "live" ? getJSON(`api/runs/${enc(id)}/telemetry?through_commit_seq=${through}`) : {rows: ARCH.telemetry || [], status: ARCH.telemetry_status || "POSTCOMMIT_AUDIT_ONLY"}; },
  async log(id) { return MODE === "live" ? getJSON(`api/runs/${enc(id)}/log`) : {log_tail: ARCH.log_tail || ""}; },
  // Pages are pinned to the snapshot commit (contract F3): never mix rows newer than the frame on screen.
  async metricsAfter(id, after, through) {
    if (MODE !== "live") return {rows: (ARCH.metrics || []).filter(r => r.commit_seq > after), has_more: false};
    return getJSON(`api/runs/${enc(id)}/metrics?after_commit_seq=${after}&through_commit_seq=${through}&limit=1000`);
  },
  async eventsAfter(id, after, limit = 200, through) {
    if (MODE !== "live") { const r = (ARCH.events || []).filter(e => e.event_seq > after); return {rows: r.slice(0, limit), has_more: r.length > limit}; }
    return getJSON(`api/runs/${enc(id)}/events?after_event_seq=${after}&limit=${Math.min(limit, 1000)}${through != null ? `&through_commit_seq=${through}` : ""}`);
  },
};
const enc = encodeURIComponent;
async function getJSON(p) { const r = await fetch(p, {cache: "no-store"}); const j = await r.json(); if (!r.ok) throw new Error(`${p}: HTTP ${r.status} ${j.error || ""}`); return j; }

// ---------------- routing ----------------
function route() { const h = new URLSearchParams(location.hash.slice(1)); return {run: h.get("run"), tab: h.get("tab") || "world"}; }
window.addEventListener("hashchange", () => render());
let timer = null, runCache = {id: null, metrics: [], lastCommit: -1};

async function render() {
  clearTimeout(timer);
  $("#mode").textContent = MODE === "live" ? `即時模式 LIVE · 板上服務 ${location.host}` : `離線封存 / offline archive${ARCH && ARCH.sealed ? " · sealed " + (ARCH.sealed.sealed_at_utc || "") : ""}`;
  const r = route();
  try {
    if (MODE === "archive-run") await renderRun(ARCH.summary.run_id, r.tab);
    else if (!r.run) await renderHome();
    else await renderRun(r.run, r.tab);
    $("#banner").hidden = true;
  } catch (e) {
    $("#banner").hidden = false; $("#banner").textContent = "讀取錯誤 / read error: " + e.message;
  }
  if (MODE === "live") timer = setTimeout(render, ["events", "records", "lineage"].includes(r.tab) && r.run ? 15000 : 2000);
}

async function renderHome() {
  const j = await src.runs();
  const rows = (j.runs || []).map(s => `<tr>
    <td>${MODE === "archive-index" ? `<a href="${esc(s.archive_href)}">${esc(s.run_id)}</a>` : `<a href="#run=${enc(s.run_id)}&tab=world">${esc(s.run_id)}</a>`}</td>
    <td><span class="badge ${esc(s.view_status)}">${esc(s.view_status)}</span></td>
    <td>${esc(s.profile_id)}</td><td>${esc(s.model_scope)}</td><td>${esc(s.committed_head)}</td>
    <td>${s.snapshot_age_s == null ? "—" : fmt(s.snapshot_age_s, 1) + " s"}</td><td>${esc(s.started_utc)}</td>
    ${MODE === "archive-index" ? `<td>${esc(s.final_alive)}</td><td>${esc(s.sealed_at_utc)}</td>` : ""}</tr>`).join("");
  $("#main").innerHTML = `<h2>模擬世界執行紀錄 / World runs</h2>
    <p class="muted">${MODE === "live" ? "來源：板上 runs/world2/（只讀）" : "來源：板上 sealed 切點產生、同步到 Mac 的封存 / board-sealed archives synced to the Mac"}</p>
    ${MODE === "archive-index" && (ARCH_INDEX.rejected || []).length ? `<p class="err">未封存 / not archived：${ARCH_INDEX.rejected.map(x => esc(x.run_id) + "（" + esc(x.reason) + "）").join("；")}</p>` : ""}
    ${MODE === "archive-index" ? `<p class="muted">封存產生時間 built UTC：${esc(ARCH_INDEX.built_utc)}；每個 run 的頁面含世界紀錄（manifest、事件時間線、指標、run.log）與人工生命觀察（地圖、譜系、族群／出生／死亡圖）。</p>` : ""}
    <table><tr><th>run_id</th><th>狀態</th><th>profile</th><th>model_scope</th><th>commit</th><th>資料年齡 / age</th><th>開始 UTC</th>${MODE === "archive-index" ? "<th>最終存活</th><th>sealed UTC</th>" : ""}</tr>${rows || `<tr><td colspan="9" class="muted">尚無 run / no runs yet</td></tr>`}</table>`;
}

const TABS = [["world", "世界 World"], ["population", "族群 Population"], ["lineage", "譜系 Lineage"], ["events", "事件 Events"], ["records", "紀錄 Records"], ["perf", "量測 Performance"]];

async function renderRun(id, tab) {
  const st = await src.state(id);
  const s = st.state || {};
  if (runCache.id !== id) runCache = {id, metrics: [], lastCommit: -1, events: null};
  // incremental metrics catch-up (bounded pages)
  runCache.lagNote = "";
  if (st.state) for (let i = 0; i < 40; i++) {
    const m = await src.metricsAfter(id, runCache.lastCommit, st.state.commit_seq);
    if (m.status === "PROJECTION_LAG") { runCache.lagNote = `projection_lag：投影只到 commit ${m.projection_head}，畫面 commit ${st.state.commit_seq}`; break; }
    if (m.status === "ERROR") throw new Error("metrics: " + (m.error || "ERROR"));
    const rows = m.rows || [];
    for (const r of rows) { runCache.metrics.push(flat(r)); runCache.lastCommit = r.commit_seq; }
    if (!m.has_more) break;
  }
  const ps = s.process_status || {};
  const bar = `<div class="statusbar">
    <div><span>run</span>${MODE === "live" ? `<a href="#">◂</a> ` : ARCH_INDEX || ARCH ? `<a href="../index.html">◂</a> ` : ""}<b>${esc(id)}</b></div>
    <div><span>觀看狀態</span><span class="badge ${esc(st.view_status)}">${esc(st.view_status)}</span></div>
    <div><span>核心</span>${esc(s.status)}${s.reason ? " · " + esc(s.reason) : ""}</div>
    <div><span>commit</span>${esc(s.commit_seq)}</div><div><span>tick</span>${esc(s.tick)}</div>
    <div><span>模擬時間</span>${fmt((s.sim_time_s || 0) / 3600, 3)} h</div>
    <div><span>資料年齡</span>${st.snapshot_age_s == null ? "—" : fmt(st.snapshot_age_s, 1) + " s"}</div>
    <div><span>科學狀態</span><b class="gap">${esc(s.scientific_status)}</b></div>
    <div><span>coupling</span>${esc(s.coupling_status)}</div><div><span>scope</span>${esc(s.model_scope)}</div>
    ${runCache.lagNote ? `<div class="err">${esc(runCache.lagNote)}</div>` : ""}
    ${st.projection_error ? `<div class="err">投影錯誤 projection_error: ${esc(st.projection_error.projection_error)} @ ${esc(st.projection_error.at)}（顯示上一份有效資料）</div>` : ""}
  </div>`;
  const tabs = `<div class="tabs">${TABS.map(([k, n]) => `<a class="${k === tab ? "on" : ""}" href="#run=${enc(id)}&tab=${k}">${n}</a>`).join("")}</div>`;
  $("#main").innerHTML = bar + tabs + `<div id="tab"></div>`;
  const box = $("#tab");
  if (!st.state) { box.innerHTML = `<p class="muted">INITIALIZING：尚無已提交狀態 / no committed state yet</p>`; return; }
  if (tab === "world") return tabWorld(box, s);
  if (tab === "population") return tabPopulation(box, s, ps);
  if (tab === "lineage") return tabLineage(box, s, id);
  if (tab === "events") return tabEvents(box, id, s);
  if (tab === "records") return tabRecords(box, s, id, st);
  if (tab === "perf") return tabPerf(box, id, s);
}

function flat(r) { const o = {...r}; if (r.counts && typeof r.counts === "object") Object.assign(o, r.counts); return o; }
function procDisabled(ps, names) { for (const n of names) { const p = ps[n]; if (p) return !p.enabled; } return null; }
function counts(s) { return s.counts || {}; }

// ---------------- world map ----------------
function lineageColor(l) { let h = 0; const t = String(l); for (let i = 0; i < t.length; i++) h = (h * 31 + t.charCodeAt(i)) >>> 0; return `hsl(${h % 360},70%,60%)`; }
function csText(c) { if (!c) return "未標示"; if (typeof c !== "object") return String(c); return [c.classification, c.unit, c.note || c.source].filter(Boolean).join(" · "); }
function tabWorld(box, s) {
  const orgs = s.organisms || [], g = s.grid || {}, c = counts(s);
  box.innerHTML = `<div class="grid2"><div class="panel"><canvas id="map" width="900" height="900"></canvas>
    <div class="muted" style="margin-top:6px">座標系 / coordinate system：${esc(csText(g.coordinate_system || s.coordinate_system))}；格距 / spacing：${esc(g.spacing ? (g.spacing.value + " " + g.spacing.unit) : "dimensionless")}。
    圖示大小不代表實測細胞尺寸或密度；子代位置為工程顯示偏移（0.125 格），非運動，故重疊。/ Glyph size is not measured cell size; daughter offsets are display placement only, so glyphs overlap.</div></div>
    <div class="panel"><h3>本次提交 / This commit</h3><table class="kv">
    ${kv("存活 alive", c.alive)}${kv("生長中 growing", c.growing)}${kv("停滯 arrested", c.arrested)}${kv("創始 founders_total", c.founders_total)}
    ${kv("子代出生 daughter_births_total", c.daughter_births_total)}${kv("分裂 divisions_total", c.divisions_total)}
    ${kv("親代因分裂退役 division_parent_retired_total", c.division_parent_retired_total)}
    ${kvGap("生物死亡 biological_deaths_total", c.biological_deaths_total, s, ["biological_death", "death"])}
    ${kvGap("流出 outflow_total", c.outflow_total, s, ["outflow"])}
    ${c.simulated_deaths_total === undefined ? "" : kv("模擬死亡 simulated_deaths_total（人工測試規則 ARTIFICIAL_TEST_RULE，非生物學；與分裂退役分開記帳）", c.simulated_deaths_total)}
    ${kv("畫面個體 / organisms in snapshot", orgs.length)}${kv("族群上限 population_cap", s.population_cap)}
    <tr><td>state_hash</td><td class="hash" title="${esc(s.state_hash || "")}">${esc(s.state_hash || "")}</td></tr></table>
    <div class="legend" id="legend"></div></div></div>`;
  drawMap($("#map"), s);
}
// Organism/lineage ids are shown whole in monospace, never broken inside the id (Lex 20:10 UI fix).
function oidCell(v) { return `<td class="oid" title="${esc(v)}">${esc(v)}</td>`; }
function kv(k, v) { return `<tr><td>${esc(k)}</td><td>${typeof v === "number" ? fmt(v, 4) : esc(v)}</td></tr>`; }
function procStatus(ps, names) { for (const n of names) if (ps[n]) return ps[n].measurement_status || ""; return ""; }
function kvGap(k, v, s, names) { const ps = s.process_status || {}, d = procDisabled(ps, names); return d === true || v === null || v === undefined ? `<tr><td>${esc(k)}</td><td class="gap">${DISABLED}（${esc(procStatus(ps, names) || "no process_status")}）</td></tr>` : kv(k, v); }
function drawMap(cv, s) {
  const ctx = cv.getContext("2d"), W = cv.width, H = cv.height, g = s.grid || {};
  ctx.fillStyle = "#0b0f14"; ctx.fillRect(0, 0, W, H);
  const gw = g.w || 1, gh = g.h || 1, fields = g.fields || {}, fname = Object.keys(fields)[0];
  if (fname && Array.isArray(fields[fname])) {
    let a = fields[fname], fw = gw, fh = gh;
    if (Array.isArray(a[0])) { fh = a.length; fw = a[0].length; a = a.flat(); }
    else if (g.projection && g.projection.w) { fw = g.projection.w; fh = g.projection.h; }
    else if (a.length !== gw * gh) { fw = Math.round(Math.sqrt(a.length)); fh = Math.ceil(a.length / fw); }
    let lo = Infinity, hi = -Infinity; for (const v of a) if (isFinite(v)) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
    const cw = W / fw, ch = H / fh;
    for (let y = 0; y < fh; y++) for (let x = 0; x < fw; x++) {
      const v = a[y * fw + x]; const t = hi > lo ? (v - lo) / (hi - lo) : 0.5;
      ctx.fillStyle = `rgb(${10 + 20 * t | 0},${30 + 90 * t | 0},${50 + 110 * t | 0})`; ctx.fillRect(x * cw, y * ch, cw + 1, ch + 1);
    }
    ctx.fillStyle = "#8b98a5"; ctx.font = "13px sans-serif"; ctx.fillText(`場 field: ${fname}${fname === "resource_reference" ? "（工程參考場，尚未耦合生長；非已驗證營養模型 / engineering reference, not coupled to growth）" : ""} ${fmt(lo, 3)}–${fmt(hi, 3)}`, 8, H - 8);
  }
  const orgs = s.organisms || [], sx = W / gw, sy = H / gh, r = Math.max(1.5, Math.min(6, 600 / Math.sqrt(orgs.length + 1)));
  const lin = {};
  for (const o of orgs) {
    const col = lineageColor(o.lineage_id); lin[o.lineage_id] = (lin[o.lineage_id] || 0) + 1;
    ctx.fillStyle = o.growth_state === "arrested" ? "#8b98a5" : col;
    ctx.beginPath(); ctx.arc((o.x + 0.5) * sx, (o.y + 0.5) * sy, r, 0, 6.2832); ctx.fill();
  }
  const top = Object.entries(lin).sort((a, b) => b[1] - a[1]).slice(0, 12);
  const lg = $("#legend"); if (lg) lg.innerHTML = `<h3>譜系（前 12）/ Lineages (top 12)</h3>` + top.map(([l, n]) => `<span><i class="sw" style="background:${lineageColor(l)}"></i><span class="oid">${esc(l)}</span>: ${n}</span>`).join("") + `<p class="muted">灰色＝停滯 arrested</p>`;
}

// ---------------- charts ----------------
function chart(cv, series, opts = {}) {
  const ctx = cv.getContext("2d"), W = cv.width, H = cv.height, P = {l: 64, r: 12, t: 26, b: 34};
  ctx.fillStyle = "#0b0f14"; ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = "#e6edf3"; ctx.font = "14px sans-serif"; ctx.fillText(opts.title || "", P.l, 17);
  let xs = [], ys = [];
  for (const s of series) for (const p of s.pts) { if (isFinite(p[0]) && isFinite(p[1])) { xs.push(p[0]); ys.push(p[1]); } }
  if (!xs.length) { ctx.fillStyle = "#8b98a5"; ctx.fillText("尚無資料 / no data", W / 2 - 50, H / 2); return; }
  const x0 = Math.min(...xs), x1 = Math.max(...xs) || 1, y0 = opts.y0 !== undefined ? opts.y0 : Math.min(...ys), y1 = Math.max(...ys);
  const X = x => P.l + (x - x0) / ((x1 - x0) || 1) * (W - P.l - P.r), Y = y => H - P.b - (y - y0) / ((y1 - y0) || 1) * (H - P.t - P.b);
  ctx.strokeStyle = "#2a3542"; ctx.fillStyle = "#8b98a5"; ctx.font = "11px sans-serif";
  for (let i = 0; i <= 4; i++) { const yv = y0 + (y1 - y0) * i / 4, yy = Y(yv); ctx.beginPath(); ctx.moveTo(P.l, yy); ctx.lineTo(W - P.r, yy); ctx.stroke(); ctx.fillText(fmt(yv, 2), 4, yy + 4); }
  for (let i = 0; i <= 4; i++) { const xv = x0 + (x1 - x0) * i / 4; ctx.fillText(fmt(xv, 2), X(xv) - 10, H - P.b + 14); }
  ctx.fillText(opts.xlabel || "", W / 2 - 30, H - 4);
  series.forEach((s, k) => {
    ctx.strokeStyle = s.color; ctx.lineWidth = 1.6; ctx.beginPath(); let first = true;
    for (const p of s.pts) { if (!isFinite(p[0]) || !isFinite(p[1])) continue; const px = X(p[0]), py = Y(p[1]); first ? ctx.moveTo(px, py) : ctx.lineTo(px, py); first = false; }
    ctx.stroke(); ctx.fillStyle = s.color; ctx.fillText(s.name, P.l + 8 + k * 150, P.t + 12);
  });
}
function decimate(rows, n = 2500) { if (rows.length <= n) return rows; const step = rows.length / n, out = []; for (let i = 0; i < n; i++) out.push(rows[Math.floor(i * step)]); out.push(rows[rows.length - 1]); return out; }
function ser(rows, key, name, color, xkey = "sim_time_s", xs = 3600) { return {name, color, pts: rows.filter(r => typeof r[key] === "number").map(r => [r[xkey] / xs, r[key]])}; }

function artificialRuleOn(ps) {
  const art = (ps && ps.artificial_simulated_death) || {};
  return art.enabled === true && art.classification === "ARTIFICIAL_TEST_RULE";
}

function tabPopulation(box, s, ps) {
  const rows = decimate(runCache.metrics);
  const deathOff = procDisabled(ps, ["biological_death", "death"]) !== false;
  const outOff = procDisabled(ps, ["outflow"]) !== false;
  const artOn = artificialRuleOn(ps);
  const artOffCard = `<div class="disabled-box"><b>人工死亡 / Artificial death（工程測試，非生物資料）</b><span>本輪未開啟 / not enabled this run</span><span class="muted">這不是生物死亡，也不是測到 0。/ This is not biological death, and not a measured zero.</span></div>`;
  const artOnCard = `<h3>人工死亡 / Artificial death（工程測試，非生物資料）</h3>
      <p class="muted">ARTIFICIAL_TEST_RULE — 不是生物學、不是 syn3A 死亡率；與分裂退役分開記帳。曲線為 metrics.simulated_deaths_total 對模擬時間。/ Not biology; not a syn3A mortality rate; separate from division retirement. Cumulative counts vs simulated time.</p>
      <canvas id="cArt" width="1200" height="280"></canvas>`;
  box.innerHTML = `<p class="muted">metrics.jsonl 已載入 ${runCache.metrics.length} 筆提交（至 commit ${runCache.lastCommit}）。X 軸為模擬時間（小時）。</p>${MODE !== "live" && ARCH && ARCH.metrics_note ? `<p class="muted">${esc(ARCH.metrics_note)}</p>` : ""}<div class="charts">
    <div class="panel"><canvas id="c1" width="760" height="320"></canvas></div>
    <div class="panel"><canvas id="c2" width="760" height="320"></canvas></div>
    <div class="panel">${deathOff ? `<div class="disabled-box"><b>生物死亡 / Biological death：${DISABLED}</b><span>GAP_DISABLED — syn3A 無可用死亡率實驗資料；不是「0 死亡」的測量結果，也不是永生。</span><span class="muted">No usable syn3A mortality data; not a measured zero.</span></div>` : `<canvas id="c3" width="760" height="320"></canvas>`}</div>
    <div class="panel">${outOff ? `<div class="disabled-box"><b>流出 / Outflow：${DISABLED}</b><span>工程邊界，首版預設關閉（契約 C4）。流出永遠不算死亡。</span></div>` : `<canvas id="c4" width="760" height="320"></canvas>`}</div>
    <div class="panel artificial-death-card">${artOn ? artOnCard : artOffCard}</div>
  </div>`;
  chart($("#c1"), [ser(rows, "alive", "存活 alive", "#3fb950"), ser(rows, "growing", "生長 growing", "#4fb3ff"), ser(rows, "arrested", "停滯 arrested", "#8b98a5")], {title: "族群 Population（個體數）", xlabel: "模擬時間 h", y0: 0});
  chart($("#c2"), [ser(rows, "daughter_births_total", "子代出生 births_total", "#d29922"), ser(rows, "divisions_total", "分裂 divisions_total", "#a371f7")], {title: "出生與分裂（累積）/ Births & divisions (cumulative)", xlabel: "模擬時間 h", y0: 0});
  if (!deathOff) chart($("#c3"), [ser(rows, "biological_deaths_total", "生物死亡 total", "#f85149")], {title: "生物死亡 / Biological deaths", xlabel: "模擬時間 h", y0: 0});
  if (!outOff) chart($("#c4"), [ser(rows, "outflow_total", "流出 outflow_total", "#8b98a5")], {title: "工程流出 / Engineering outflow（非死亡）", xlabel: "模擬時間 h", y0: 0});
  if (artOn) chart($("#cArt"), [ser(rows, "simulated_deaths_total", "模擬死亡 simulated_deaths_total", "#e3b341")], {title: "人工死亡累計 / Artificial simulated deaths (cumulative)", xlabel: "模擬時間 h", y0: 0});
}

async function tabPerf(box, id, s) {
  const rows = decimate(runCache.metrics);
  const wx = "wall_elapsed_s" in (rows[0] || {});
  box.innerHTML = `<div class="charts"><div class="panel"><canvas id="p1" width="760" height="320"></canvas></div><div class="panel"><canvas id="p2" width="760" height="320"></canvas><p class="muted" id="p2note"></p></div></div>
  <p class="muted">步速由板上核心以單調時鐘量測；SQLite 提交耗時來自 commit_telemetry.jsonl（POSTCOMMIT_AUDIT_ONLY，提交後稽核紀錄，不屬原子 metrics）。皆不構成任何 PASS。/ Step rate from the core's monotonic clock; SQLite commit time from commit_telemetry.jsonl (post-commit audit only). Not a gate.</p>`;
  chart($("#p1"), [ser(rows, "steps_per_s", "steps/s", "#4fb3ff", wx ? "wall_elapsed_s" : "sim_time_s", wx ? 60 : 3600)], {title: "步速 / Step rate (ticks per wall second)", xlabel: wx ? "牆鐘 min" : "模擬時間 h", y0: 0});
  const hasMs = runCache.metrics.some(m => typeof m.commit_ms === "number");
  if (hasMs) { chart($("#p2"), [ser(rows, "commit_ms", "commit ms", "#d29922")], {title: "提交耗時 / Commit time (ms)", xlabel: "模擬時間 h", y0: 0}); return; }
  try {
    const t = await src.telemetry(id, s.commit_seq || 0), tr = decimate(t.rows || []);
    chart($("#p2"), [ser(tr, "sqlite_commit_ms", "sqlite_commit_ms", "#d29922", "commit_seq", 1)], {title: "SQLite 提交耗時 / commit time (ms) — POSTCOMMIT_AUDIT_ONLY", xlabel: "commit_seq", y0: 0});
    $("#p2note").textContent = `${(t.rows || []).length} 筆 telemetry（≤ commit ${s.commit_seq}）${t.truncated ? "；僅顯示尾段 / tail only" : ""}`;
  } catch (e) { $("#p2note").textContent = "telemetry 無法讀取 / unavailable: " + e.message; }
}

// ---------------- lineage ----------------
async function tabLineage(box, s, id) {
  const by = {};
  for (const o of s.organisms || []) { const L = by[o.lineage_id] || (by[o.lineage_id] = {n: 0, gmax: 0, mass: 0, arrested: 0}); L.n++; L.gmax = Math.max(L.gmax, o.gen || 0); L.mass += +o.mass || 0; if (o.growth_state === "arrested") L.arrested++; }
  const rows = Object.entries(by).sort((a, b) => b[1].n - a[1].n);
  const unit = ((s.organisms || [])[0] || {}).mass_unit || "relative_biomass";
  box.innerHTML = `<div class="grid-lineage"><div class="panel"><h3>譜系 / Lineages（目前存活 ${rows.length} 個）</h3><table><tr><th>lineage_id</th><th>存活</th><th>停滯</th><th>最大世代</th><th>平均質量 (${esc(unit)})</th></tr>
    ${rows.slice(0, 300).map(([l, L]) => `<tr><td class="oid"><i class="sw" style="background:${lineageColor(l)}"></i>${esc(l)}</td><td>${L.n}</td><td>${L.arrested}</td><td>${L.gmax}</td><td>${fmt(L.mass / L.n, 4)}</td></tr>`).join("")}</table>
    ${rows.length > 300 ? `<p class="muted">只列前 300 / first 300 only</p>` : ""}</div>
    <div class="panel"><h3>最近分裂 / Recent divisions</h3><div id="recent" class="muted">載入中…</div></div></div>`;
  const ev = await recentEvents(id, 400, s);
  const div = ev.filter(e => e.type === "division" || e.type === "birth" || e.type === "daughter_birth").slice(-60).reverse();
  $("#recent").innerHTML = div.length ? `<table><tr><th>event</th><th>h</th><th>type</th><th>id</th><th>parent</th><th>lineage</th></tr>${div.map(e => `<tr><td>${esc(e.event_seq)}</td><td>${fmt(e.sim_time_s / 3600, 3)}</td><td>${esc(e.type)}</td>${oidCell(e.id)}${oidCell(e.parent_id)}${oidCell(e.lineage_id)}</tr>`).join("")}</table>` : "尚無分裂事件 / none yet";
}
// Same frame: every tab uses the snapshot renderRun() already fetched (never re-reads state). Codex review 19:42Z.
async function recentEvents(id, n, s) {
  const last = s.last_event_seq || 0;
  const j = await src.eventsAfter(id, Math.max(0, last - n), n, s.commit_seq);
  if (j.status === "ERROR" || j.status === "PROJECTION_LAG") throw new Error(`events ${j.status}: ${j.error || "projection head " + (j.projection_head ?? "?")}`);
  return j.rows || [];
}

// ---------------- events ----------------
function present(v) { return v !== undefined && v !== null && v !== ""; }
function artDeathFields(e, metric) {
  // Only fields already on the event or the commit ledger; never invent a running count or post-death alive.
  const p = e.payload || {};
  const tick = present(e.tick) ? String(e.tick) : "無資料";
  const sim = typeof e.sim_time_s === "number" ? (fmt(e.sim_time_s, 3) + " s（" + fmt(e.sim_time_s / 3600, 4) + " h）") : "無資料";
  const ident = present(e.id) ? e.id : "無資料";
  const cause = present(e.cause) ? e.cause : "無資料";
  const hazard = present(p.hazard_per_s) ? String(p.hazard_per_s) : "無資料";
  let ordinal = "無資料";
  if (metric && typeof metric.simulated_deaths_total === "number") {
    const total = metric.simulated_deaths_total, delta = metric.simulated_deaths_delta;
    if (delta === 1) ordinal = "第 " + total + " 次（本提交帳本累計 " + total + "）";
    else ordinal = "無資料（本提交帳本累計 " + total + (present(delta) ? "，delta " + delta : "") + "；事件本身無序號）";
  }
  return {tick, sim, ident, cause, hazard, ordinal, aliveAfter: "無資料"};
}
function artDeathDetailRow(e, metric) {
  const d = artDeathFields(e, metric);
  return `<tr class="art-death-detail-row"><td colspan="9"><div class="art-death-detail">人工死亡明細 / Artificial death detail：tick ${esc(d.tick)} · 模擬時間 ${esc(d.sim)} · 個體 id <span class="oid">${esc(d.ident)}</span> · cause ${esc(d.cause)} · hazard ${esc(d.hazard)} · 第幾次／累計 ${esc(d.ordinal)} · 死後 alive：${esc(d.aliveAfter)}（事件與該提交帳本皆無此欄，不推算）</div></td></tr>`;
}

async function tabEvents(box, id, s) {
  const h = new URLSearchParams(location.hash.slice(1)); const after = +(h.get("after") || 0);
  const j = await src.eventsAfter(id, after, 200, s.commit_seq); const rows = j.rows || [];
  if (j.status === "ERROR" || j.status === "PROJECTION_LAG") { box.innerHTML = `<div class="err">事件 ${esc(j.status)}：${esc(j.error || "投影尚未到 commit " + s.commit_seq)}（不混用不同提交 / not mixing commits）</div>`; return; }
  const next = rows.length ? rows[rows.length - 1].event_seq : after;
  const ps = s.process_status || {};
  const artOn = artificialRuleOn(ps);
  const ledgerTotal = (s.counts || {}).simulated_deaths_total;
  const artSummary = artOn
    ? `人工死亡總數 / Artificial deaths (pinned snapshot)：${present(ledgerTotal) ? ledgerTotal : "無資料"}（帳本 simulated_deaths_total，釘在 commit ${esc(s.commit_seq)}）`
    : "人工死亡總數 / Artificial deaths：本輪未開啟 / not enabled this run";
  const metricsByCommit = {};
  for (const m of (runCache.metrics || [])) if (m && present(m.commit_seq)) metricsByCommit[m.commit_seq] = m;
  const body = rows.map(e => {
    const main = `<tr class="${e.type === "simulated_death" ? "art-death-row" : ""}"><td>${esc(e.event_seq)}</td><td>${esc(e.commit_seq)}</td><td>${esc(e.tick)}</td><td>${fmt(e.sim_time_s / 3600, 4)}</td><td>${esc(e.type)}</td>${oidCell(e.id)}${oidCell(e.parent_id)}${oidCell(e.lineage_id)}<td>${esc(e.cause)}</td></tr>`;
    return e.type === "simulated_death" ? main + artDeathDetailRow(e, metricsByCommit[e.commit_seq]) : main;
  }).join("");
  box.innerHTML = `<div class="panel"><h3>事件時間線 / Event timeline</h3>
   <p class="art-death-summary">${artSummary}</p>
   <p><a href="#run=${enc(id)}&tab=events&after=0">⇤ 最早</a> · <a href="#run=${enc(id)}&tab=events&after=${Math.max(0, after - 200)}">◂ 前 200</a> · <a href="#run=${enc(id)}&tab=events&after=${next}">後 200 ▸</a> · <span class="muted">after_event_seq=${after}，本頁 ${rows.length} 筆；固定於 commit ${esc(s.commit_seq)} / pinned to the header snapshot</span></p>
   <table><tr><th>event_seq</th><th>commit</th><th>tick</th><th>模擬 h</th><th>type</th><th>id</th><th>parent</th><th>lineage</th><th>cause</th></tr>
   ${body}</table>
   ${MODE !== "live" && ARCH && ARCH.events_note ? `<p class="muted">${esc(ARCH.events_note)}</p>` : ""}</div>`;
}

// ---------------- records ----------------
async function tabRecords(box, s, id, st) {
  const [m, lg] = await Promise.all([src.manifest(id), src.log(id)]);
  const ps = s.process_status || {};
  box.innerHTML = `<div class="charts">
   <div class="panel" style="grid-column:1/-1"><h3>過程狀態 / Process status</h3><table><tr><th>過程</th><th>啟用</th><th>分類</th><th>來源</th><th>量測狀態</th></tr>
   ${Object.entries(ps).map(([k, p]) => `<tr><td>${esc(k)}</td><td class="${p.enabled ? "" : "gap"}">${p.enabled ? "是" : DISABLED}</td><td>${esc(p.classification)}</td><td>${esc(p.source)}</td><td>${esc(p.measurement_status)}</td></tr>`).join("") || `<tr><td colspan="5" class="muted">核心未提供 process_status</td></tr>`}</table>
   <h3>預算 / Budgets</h3><pre>${esc(JSON.stringify(s.budgets || null, null, 1))}</pre>
   ${st.stopped ? `<h3>終態收據 STOPPED</h3><pre>${esc(JSON.stringify(st.stopped, null, 1))}</pre>` : ""}
   ${MODE !== "live" && ARCH && ARCH.sealed ? `<h3>封存切點 / Sealed cut</h3><pre>${esc(JSON.stringify(ARCH.sealed, null, 1))}</pre>` : ""}</div>
   <div class="panel"><h3>manifest.json</h3><pre>${esc(JSON.stringify(m.manifest, null, 1))}</pre></div>
   <div class="panel" style="grid-column:1/-1"><h3>run.log（尾段 / tail）</h3><pre>${esc(lg.log_tail || "")}</pre></div></div>`;
}

render();
