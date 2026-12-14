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
const WCM_PROFILES = new Set(["wcm_status_export", "wcm_run_export", "wcm_compare_export", "wcm_run7_ledger.v1", "wcm_run7_series.v1", "wcm_run7_assessment.v1"]);  // run7 P1–P3 匯出不進 world2 即時列表（log 160）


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
function route() {
  const w = (typeof wcmParseHash === "function") ? wcmParseHash(location.hash) : null;
  if (w) return {run: null, tab: "world", view: "wcm", wcmPage: w.wcmPage, wcmRun: w.wcmRun, wcmTab: w.wcmTab, cmpId: w.cmpId, wcmAlias: w.wcmAlias};
  const h = new URLSearchParams(location.hash.slice(1));
  return {run: h.get("run"), tab: h.get("tab") || "world", view: h.get("view")};
}
window.addEventListener("hashchange", () => render());
let timer = null, runCache = {id: null, metrics: [], lastCommit: -1};

async function render() {
  clearTimeout(timer);
  const requestHash = location.hash;
  $("#mode").textContent = MODE === "live" ? `即時模式 LIVE · 板上服務 ${location.host}` : `離線封存 / offline archive${ARCH && ARCH.sealed ? " · sealed " + (ARCH.sealed.sealed_at_utc || "") : ""}`;
  const r = route();
  try {
    markNav(r);
    if (r.view === "wcm") await renderWcmPages(r);
    else if (MODE === "archive-run") await renderRun(ARCH.summary.run_id, r.tab);
    else if (!r.run) await renderHome();
    else await renderRun(r.run, r.tab);
    if (location.hash !== requestHash) return;
    $("#banner").hidden = true;
  } catch (e) {
    if (location.hash !== requestHash) return;
    $("#banner").hidden = false; $("#banner").textContent = "讀取錯誤 / read error: " + e.message;
  }
  // log 85 (2026-12-09, Lex 03:58 t480u 「網頁一直會自己重整，跳動這樣根本沒辦法看資訊」):
  // the timer used to call render() every 2 s (5 s on 完整細胞 pages, 15 s on events/records/lineage), and render() rebuilds
  // #main with innerHTML, which recreates every node, collapses <details> and on the run4 page threw the scroll position back to 0.
  // Now: 完整細胞 pages (catalog, run pages, compare; static exports) are never refreshed by a timer; world2 pages are refreshed
  // by a timer only while a shown run is LIVE, and then only the changed parts are updated (see obsPoll below).
  if (MODE === "live" && r.view !== "wcm" && obsShouldPoll(r)) {
    timer = setTimeout(obsPoll, ["events", "records", "lineage"].includes(r.tab) && r.run ? 15000 : 5000);
  }
}

// ---------------- log 85: refresh without rebuilding the page ----------------
const obsLive = {home: false, run: {}};
function obsShouldPoll(r) {
  if (!r.run) return obsLive.home;
  return obsLive.run[r.run] === true;
}
function obsRouteKey() { return location.hash; }
function obsDetailsKey(d, i) { const s = d.querySelector("summary"); return i + "|" + (s ? s.textContent.trim().slice(0, 80) : ""); }
function obsCaptureUi() {
  const det = [...document.querySelectorAll("#main details")].map((d, i) => [obsDetailsKey(d, i), d.open]);
  return {y: window.scrollY, x: window.scrollX, det};
}
function obsRestoreUi(u) {
  [...document.querySelectorAll("#main details")].forEach((d, i) => { const k = obsDetailsKey(d, i); const f = u.det.find(e => e[0] === k); if (f && d.open !== f[1]) d.open = f[1]; });
  if (window.scrollY !== u.y || window.scrollX !== u.x) window.scrollTo(u.x, u.y);
}
// Copy changed text / attributes / children from `src` into `dst` without replacing nodes that still match.
function obsMorph(dst, src) {
  if (dst.nodeType !== src.nodeType || dst.nodeName !== src.nodeName) { dst.replaceWith(src.cloneNode(true)); return; }
  if (dst.nodeType === Node.TEXT_NODE || dst.nodeType === Node.COMMENT_NODE) { if (dst.nodeValue !== src.nodeValue) dst.nodeValue = src.nodeValue; return; }
  if (dst.nodeType !== Node.ELEMENT_NODE) return;
  if (dst.tagName === "CANVAS") {  // keep the same canvas element; copy the newly drawn pixels into it
    try { if (dst.width !== src.width) dst.width = src.width; if (dst.height !== src.height) dst.height = src.height; dst.getContext("2d").drawImage(src, 0, 0); } catch (e) {}
    return;
  }
  const da = dst.attributes, sa = src.attributes;
  for (const a of [...da]) if (!src.hasAttribute(a.name)) dst.removeAttribute(a.name);
  for (const a of [...sa]) if (dst.getAttribute(a.name) !== a.value) dst.setAttribute(a.name, a.value);
  const dc = [...dst.childNodes], sc = [...src.childNodes];
  const n = Math.max(dc.length, sc.length);
  for (let i = 0; i < n; i++) {
    if (i >= sc.length) { dst.removeChild(dc[i]); continue; }
    if (i >= dc.length) { dst.appendChild(sc[i].cloneNode(true)); continue; }
    obsMorph(dc[i], sc[i]);
  }
}
async function obsPoll() {
  timer = null;
  const key = obsRouteKey();
  const r = route();
  if (MODE !== "live" || r.view === "wcm" || !obsShouldPoll(r)) return;
  const main = document.getElementById("main");
  const ui = obsCaptureUi();
  const fresh = document.createElement("div");
  fresh.id = "main";
  // Build the new content off-screen, then morph it into the live #main.
  main.id = "main__live";
  fresh.id = "main";
  fresh.style.display = "none";
  document.body.appendChild(fresh);
  try {
    if (!r.run) await renderHome();
    else await renderRun(r.run, r.tab);
  } catch (e) {
    // keep the current page; try again later
  } finally {
    fresh.remove();           // off-screen scratch <div> created by this function only, never a project file
    main.id = "main";
  }
  if (obsRouteKey() !== key) return;  // user navigated meanwhile
  const scratch = fresh;
  if (scratch.childNodes.length) obsMorph(main, scratch);
  obsRestoreUi(ui);
  if (obsShouldPoll(r)) timer = setTimeout(obsPoll, ["events", "records", "lineage"].includes(r.tab) && r.run ? 15000 : 5000);
}

async function renderHome() {
  const j = await src.runs();
  obsLive.home = (j.runs || []).some(s => s.view_status === "LIVE");
  const rows = (j.runs || []).filter(s => !WCM_PROFILES.has(s.profile_id)).map(s => `<tr>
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
  obsLive.run[id] = st.view_status === "LIVE";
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
  if (tab === "population" || tab === "events") await ensureRunClock(id, s);
  if (tab === "world") return tabWorld(box, s);
  if (tab === "population") return tabPopulation(box, s, ps);
  if (tab === "lineage") return tabLineage(box, s, id);
  if (tab === "events") return tabEvents(box, id, s);
  if (tab === "records") return tabRecords(box, s, id, st);
  if (tab === "perf") return tabPerf(box, id, s);
}

function maybeScrollLegend(box) {
  const h = new URLSearchParams(location.hash.slice(1));
  if (h.get("legend") !== "1") return;
  const el = (box && box.querySelector && box.querySelector("#time-legend")) || document.getElementById("time-legend");
  if (el) el.scrollIntoView();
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
  const ctx = cv.getContext("2d"), W = cv.width, H = cv.height;
  const P = {l: opts.ylabel ? 78 : 64, r: 12, t: 26, b: 44};
  ctx.fillStyle = "#0b0f14"; ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = "#e6edf3"; ctx.font = "14px sans-serif"; ctx.fillText(opts.title || "", P.l, 17);
  let xs = [], ys = [];
  for (const s of series) for (const p of s.pts) { if (isFinite(p[0]) && isFinite(p[1])) { xs.push(p[0]); ys.push(p[1]); } }
  if (!xs.length) { ctx.fillStyle = "#8b98a5"; ctx.fillText("尚無資料 / no data", W / 2 - 50, H / 2); return; }
  const x0 = Math.min(...xs), x1 = Math.max(...xs) || 1, y0 = opts.y0 !== undefined ? opts.y0 : Math.min(...ys), y1 = Math.max(...ys);
  const X = x => P.l + (x - x0) / ((x1 - x0) || 1) * (W - P.l - P.r), Y = y => H - P.b - (y - y0) / ((y1 - y0) || 1) * (H - P.t - P.b);
  ctx.strokeStyle = "#2a3542"; ctx.fillStyle = "#8b98a5"; ctx.font = "11px sans-serif";
  const yTickX = opts.ylabel ? 18 : 4;
  for (let i = 0; i <= 4; i++) { const yv = y0 + (y1 - y0) * i / 4, yy = Y(yv); ctx.beginPath(); ctx.moveTo(P.l, yy); ctx.lineTo(W - P.r, yy); ctx.stroke(); ctx.fillText(fmt(yv, 2), yTickX, yy + 4); }
  for (let i = 0; i <= 4; i++) { const xv = x0 + (x1 - x0) * i / 4; ctx.fillText(fmt(xv, 2), X(xv) - 10, H - P.b + 14); }
  ctx.fillStyle = "#c9d1d9"; ctx.font = "11px sans-serif";
  const xlab = opts.xlabel || "";
  ctx.fillText(xlab, Math.max(P.l, (W - ctx.measureText(xlab).width) / 2), H - 6);
  if (opts.ylabel) {
    ctx.save();
    ctx.translate(12, (P.t + H - P.b) / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textAlign = "center";
    ctx.fillText(opts.ylabel, 0, 0);
    ctx.restore();
  }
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

function lastMetricRow() {
  const m = runCache.metrics;
  return (m && m.length) ? m[m.length - 1] : null;
}

function artLiveNumbers() {
  // Latest metrics.jsonl row only; never invent a value (Lex 00:23 「我要怎麼知道現在有多少數字」).
  const m = lastMetricRow();
  const missing = "無資料";
  const num = (key) => (m && typeof m[key] === "number") ? String(m[key]) : missing;
  const simH = (m && typeof m.sim_time_s === "number") ? (fmt(m.sim_time_s / 3600, 4) + " h") : missing;
  const commit = (m && present(m.commit_seq)) ? String(m.commit_seq) : missing;
  return `<div class="art-live-numbers"><span>累計人工死亡 / simulated_deaths_total：<b>${esc(num("simulated_deaths_total"))}</b></span><span>目前存活 / alive：<b>${esc(num("alive"))}</b></span><span>子代出生 / daughter_births_total：<b>${esc(num("daughter_births_total"))}</b></span><span>模擬時間 / sim time：<b>${esc(simH)}</b></span><span>commit <b>${esc(commit)}</b></span></div>`;
}

function tabPopulation(box, s, ps) {
  const rows = decimate(runCache.metrics);
  const deathOff = procDisabled(ps, ["biological_death", "death"]) !== false;
  const outOff = procDisabled(ps, ["outflow"]) !== false;
  const artOn = artificialRuleOn(ps);
  const artOffCard = `<div class="disabled-box"><b>人工死亡 / Artificial death（工程測試，非生物資料）</b><span>本輪未開啟 / not enabled this run</span><span class="muted">這不是生物死亡，也不是測到 0。/ This is not biological death, and not a measured zero.</span></div>`;
  const artOnCard = `<h3>人工死亡 / Artificial death（工程測試，非生物資料）</h3>
      <p class="muted">ARTIFICIAL_TEST_RULE — 不是生物學、不是 syn3A 死亡率；與分裂退役分開記帳。曲線為 metrics.simulated_deaths_total 對模擬時間。/ Not biology; not a syn3A mortality rate; separate from division retirement. Cumulative counts vs simulated time.</p>
      ${artLiveNumbers()}
      <canvas id="cArt" width="1200" height="280"></canvas>`;
  box.innerHTML = `<p class="muted">metrics.jsonl 已載入 ${runCache.metrics.length} 筆提交（至 commit ${runCache.lastCommit}）。X 軸為模擬時間（小時）。</p>${MODE !== "live" && ARCH && ARCH.metrics_note ? `<p class="muted">${esc(ARCH.metrics_note)}</p>` : ""}<div class="charts">
    <div class="panel"><canvas id="c1" width="760" height="320"></canvas></div>
    <div class="panel"><canvas id="c2" width="760" height="320"></canvas></div>
    <div class="panel">${deathOff ? `<div class="disabled-box"><b>生物死亡 / Biological death：${DISABLED}</b><span>GAP_DISABLED — syn3A 無可用死亡率實驗資料；不是「0 死亡」的測量結果，也不是永生。</span><span class="muted">No usable syn3A mortality data; not a measured zero.</span></div>` : `<canvas id="c3" width="760" height="320"></canvas>`}</div>
    <div class="panel">${outOff ? `<div class="disabled-box"><b>流出 / Outflow：${DISABLED}</b><span>工程邊界，首版預設關閉（契約 C4）。流出永遠不算死亡。</span></div>` : `<canvas id="c4" width="760" height="320"></canvas>`}</div>
    <div class="panel artificial-death-card">${artOn ? artOnCard : artOffCard}</div>
  </div>${timeLegendHtml(ps)}`;
  maybeScrollLegend(box);
  chart($("#c1"), [ser(rows, "alive", "存活 alive", "#3fb950"), ser(rows, "growing", "生長 growing", "#4fb3ff"), ser(rows, "arrested", "停滯 arrested", "#8b98a5")], {title: "族群 Population（個體數）", xlabel: "X：模擬時間（小時）/ sim time (h)", y0: 0});
  chart($("#c2"), [ser(rows, "daughter_births_total", "子代出生 births_total", "#d29922"), ser(rows, "divisions_total", "分裂 divisions_total", "#a371f7")], {title: "出生與分裂（累積）/ Births & divisions (cumulative)", xlabel: "X：模擬時間（小時）/ sim time (h)", y0: 0});
  if (!deathOff) chart($("#c3"), [ser(rows, "biological_deaths_total", "生物死亡 total", "#f85149")], {title: "生物死亡 / Biological deaths", xlabel: "X：模擬時間（小時）/ sim time (h)", y0: 0});
  if (!outOff) chart($("#c4"), [ser(rows, "outflow_total", "流出 outflow_total", "#8b98a5")], {title: "工程流出 / Engineering outflow（非死亡）", xlabel: "X：模擬時間（小時）/ sim time (h)", y0: 0});
  if (artOn) chart($("#cArt"), [ser(rows, "simulated_deaths_total", "模擬死亡 simulated_deaths_total", "#e3b341")], {title: "人工死亡累計 / Artificial simulated deaths (cumulative)", xlabel: "X：模擬時間（小時）/ sim time (h)", ylabel: "Y：死亡數（個）/ deaths (count)", y0: 0});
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
function formatWallTaipei(iso) {
  // Display conversion only: recorded UTC ISO -> Asia/Taipei YYYY-MM-DD HH:MM:SS. Not an estimate.
  if (!present(iso) || typeof iso !== "string") return null;
  const d = new Date(iso);
  if (!isFinite(d.getTime())) return null;
  try {
    const parts = new Intl.DateTimeFormat("en-CA", {timeZone: "Asia/Taipei", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false, hourCycle: "h23"}).formatToParts(d);
    const g = (typ) => { const part = parts.find(x => x.type === typ); return part ? part.value : ""; };
    const y = g("year"), mo = g("month"), da = g("day"), hh = g("hour"), mi = g("minute"), se = g("second");
    if (![y, mo, da, hh, mi, se].every(present)) return null;
    return y + "-" + mo + "-" + da + " " + hh + ":" + mi + ":" + se;
  } catch (err) { return null; }
}
function worldClockTaipei(sim_time_s) {
  // Simulated-world clock: recorded start + recorded sim_time_s. Not a wall-clock estimate.
  const start = runCache && runCache.started_utc;
  if (!present(start) || typeof sim_time_s !== "number" || !isFinite(sim_time_s) || sim_time_s < 0) return "無資料";
  const t0 = Date.parse(start);
  if (!isFinite(t0)) return "無資料";
  return formatWallTaipei(new Date(t0 + sim_time_s * 1000).toISOString()) || "無資料";
}
function eventWallTaipei(metric, tel) {
  // Record time (real Taipei): recorded per-commit timestamp only. metrics.wall_time first,
  // then commit_telemetry.wall_time, then start + recorded wall_elapsed_s. Never invent elapsed.
  if (metric && present(metric.wall_time)) {
    const s = formatWallTaipei(metric.wall_time);
    if (s) return s;
  }
  if (tel && present(tel.wall_time)) {
    const s = formatWallTaipei(tel.wall_time);
    if (s) return s;
  }
  const start = runCache && runCache.started_utc;
  const elapsed = (metric && typeof metric.wall_elapsed_s === "number") ? metric.wall_elapsed_s
    : (tel && typeof tel.wall_elapsed_s === "number") ? tel.wall_elapsed_s : null;
  if (present(start) && typeof elapsed === "number" && isFinite(elapsed) && elapsed >= 0) {
    const t0 = Date.parse(start);
    if (isFinite(t0)) {
      const s = formatWallTaipei(new Date(t0 + elapsed * 1000).toISOString());
      if (s) return s;
    }
  }
  return "無資料";
}
function simClock(sim_time_s) {
  if (typeof sim_time_s !== "number" || !isFinite(sim_time_s) || sim_time_s < 0) return "無資料";
  const total = Math.floor(sim_time_s);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const sec = total % 60;
  const pad = (n) => String(n).padStart(2, "0");
  return h + ":" + pad(m) + ":" + pad(sec);
}
function simTimeCell(e) {
  if (typeof e.sim_time_s !== "number" || !isFinite(e.sim_time_s)) return "無資料";
  return fmt(e.sim_time_s / 3600, 4) + "（" + simClock(e.sim_time_s) + "）";
}
function tickSecondsFromManifest(man, s) {
  const cadence = man && man.cadence;
  if (cadence && typeof cadence.tick_seconds === "number" && isFinite(cadence.tick_seconds) && cadence.tick_seconds > 0) return cadence.tick_seconds;
  const cfg = man && man.config;
  if (cfg && typeof cfg.tick_seconds === "number" && isFinite(cfg.tick_seconds) && cfg.tick_seconds > 0) return cfg.tick_seconds;
  if (s && typeof s.tick_seconds === "number" && isFinite(s.tick_seconds) && s.tick_seconds > 0) return s.tick_seconds;
  return null;
}
async function ensureRunClock(id, s) {
  if (runCache.clockReady) return;
  try {
    const manWrap = await src.manifest(id);
    const man = (manWrap && manWrap.manifest) || manWrap || {};
    runCache.started_utc = present(man.started_utc) ? man.started_utc : (present(man.created_at_utc) ? man.created_at_utc : null);
    runCache.tick_seconds = tickSecondsFromManifest(man, s);
  } catch (err) {
    if (runCache.started_utc === undefined) runCache.started_utc = null;
    if (runCache.tick_seconds === undefined) runCache.tick_seconds = null;
  }
  if (runCache.exampleArtDeath === undefined) {
    runCache.exampleArtDeath = null;
    try {
      let after = 0;
      for (let i = 0; i < 5; i++) {
        const ev = await src.eventsAfter(id, after, 200, s && s.commit_seq);
        const rows = (ev && ev.rows) || [];
        const hit = rows.find(e => e && e.type === "simulated_death");
        if (hit) { runCache.exampleArtDeath = hit; break; }
        if (!rows.length) break;
        after = rows[rows.length - 1].event_seq;
        if (ev && ev.has_more === false) break;
      }
    } catch (err) { runCache.exampleArtDeath = null; }
  }
  runCache.clockReady = true;
}
function metricWallMs(row) {
  if (!row || !present(row.wall_time)) return null;
  const t = Date.parse(row.wall_time);
  return isFinite(t) ? t : null;
}
function runAverageTickRate(metrics) {
  // Real-time speed of the loaded metrics: (last tick - first tick) / (last wall_time - first wall_time).
  // This is the run average, not the per-commit steps_per_s. No estimate if the interval is missing.
  if (!metrics || !metrics.length) return null;
  let first = null, last = null;
  for (const m of metrics) {
    const ms = metricWallMs(m);
    if (ms === null || !m || typeof m.tick !== "number" || !isFinite(m.tick)) continue;
    if (!first) first = {ms, tick: m.tick};
    last = {ms, tick: m.tick};
  }
  if (!first || !last || last.ms <= first.ms) return null;
  const ticks = last.tick - first.tick;
  if (!(ticks > 0)) return null;
  return ticks / ((last.ms - first.ms) / 1000);
}
function lastRecordedStepsPerS(metrics) {
  // Instantaneous per-commit rate; skip rows where the field is null (e.g. commit 0 or the STOPPED row).
  if (!metrics) return null;
  for (let i = metrics.length - 1; i >= 0; i--) {
    const v = metrics[i] && metrics[i].steps_per_s;
    if (typeof v === "number" && isFinite(v)) return v;
  }
  return null;
}
function timeLegendHtml(ps) {
  const startUtc = runCache && runCache.started_utc;
  const startTaipei = present(startUtc) ? (formatWallTaipei(startUtc) || "無資料") : "無資料";
  const tickS = runCache && runCache.tick_seconds;
  const tickText = (typeof tickS === "number")
    ? ("1 tick = " + tickS + " 模擬秒 / " + tickS + " simulated seconds（來自本輪 manifest.cadence.tick_seconds 或 config.tick_seconds / from this run's manifest or config）")
    : "1 tick 的模擬秒數：無資料（manifest／config 未記錄，不推估）/ tick length: 無資料 (not recorded; not estimated)";
  const metrics = runCache && runCache.metrics;
  const avgRate = runAverageTickRate(metrics);
  const inst = lastRecordedStepsPerS(metrics);
  const avgText = (avgRate !== null) ? avgRate.toFixed(4) : "無資料";
  const instText = (inst !== null) ? inst.toFixed(4) : "無資料";
  let ratioText = "無資料（缺少 tick 長度或 metrics.wall_time 區間，不推估）/ 無資料 (missing tick length or a wall_time interval; not estimated)";
  if (typeof tickS === "number" && avgRate !== null) {
    const ratio = tickS * avgRate;
    ratioText = "約 " + ratio.toFixed(4) + " 倍（" + tickS + " 模擬秒/tick × " + avgRate.toFixed(4) + " tick/現實秒；計算：ticks / (最後一筆 wall_time − 第一筆 wall_time)）/ about " + ratio.toFixed(4) + "× (ticks / (last wall_time − first wall_time)), so the simulated-world clock runs ahead of the record time";
  }
  const stepsNote = "steps_per_s 是單筆提交相對上一筆的即時步速（1 / 兩次提交的 monotonic 間隔），不是整輪平均；最新一筆有值的 metrics.steps_per_s 為 " + instText + " tick/現實秒。／ steps_per_s is the instantaneous rate of one commit (1 / monotonic interval since the previous commit), not the run average; the latest recorded metrics.steps_per_s is " + instText + " tick/real second.";
  const artOn = artificialRuleOn(ps || {});
  let example = "本輪沒有可用的人工死亡事件實例，不編造例子。/ No artificial-death event in this run to use as an example; none is invented.";
  if (!artOn) {
    example = "本輪未開啟人工死亡規則，因此沒有實例。/ The artificial-death rule is not enabled this run, so there is no example event.";
  } else if (runCache.exampleArtDeath) {
    const e = runCache.exampleArtDeath;
    const metric = (runCache.metrics || []).find(m => m && m.commit_seq === e.commit_seq);
    const tel = runCache.telemetryByCommit && runCache.telemetryByCommit[e.commit_seq];
    const world = worldClockTaipei(e.sim_time_s);
    const rec = eventWallTaipei(metric, tel);
    const simS = (typeof e.sim_time_s === "number") ? String(e.sim_time_s) : "無資料";
    const es = present(e.event_seq) ? e.event_seq : "無資料";
    const ident = present(e.id) ? e.id : "無資料";
    const tk = present(e.tick) ? e.tick : "無資料";
    example = "本輪第一筆紀錄到的 simulated_death（event_seq " + es + "，id " + ident + "，tick " + tk + "，sim_time_s " + simS + "）：事件發生時間（模擬世界）= 開跑實際時間 + sim_time_s = " + world + "；記錄時間（現實，台北）= " + rec + "。／ First recorded simulated_death in this run (event_seq " + es + ", id " + ident + ", tick " + tk + ", sim_time_s " + simS + "): world clock = start + sim_time_s = " + world + "; record time (Taipei) = " + rec + ".";
  }
  const tickTip = (typeof tickS === "number") ? (tickS + " 模擬秒") : "無資料";
  return `<section class="time-legend" id="time-legend">
    <h3>時間欄位說明 / How to read the times</h3>
    <p>本說明固定寫在頁面下方，不是只放在游標提示裡。／ This note stays at the bottom of the page; it is not only a tooltip.</p>
    <ol>
      <li><b>事件發生時間（模擬世界時鐘）</b>：開跑實際時間 + sim_time_s。本輪開跑實際時間（台北顯示）為 ${esc(startTaipei)}（來源 manifest.started_utc）。這是模擬世界時鐘，不是牆鐘。／ Event time (simulated-world clock) = real start time + sim_time_s. This run's start (shown in Taipei) is ${esc(startTaipei)} (from manifest.started_utc). This is the world clock, not the wall clock.</li>
      <li><b>記錄時間（現實台北時間）</b>：該事件所在提交寫入時的實際牆鐘，轉成台北時間。來源為該提交的 metrics.wall_time（或 commit_telemetry.wall_time，或「開跑時間 + 已記錄的 wall_elapsed_s」）。沒有來源就寫「無資料」，不推估。／ Record time (real Taipei): the wall-clock time when that event's commit was written, displayed in Asia/Taipei. Source: the commit's metrics.wall_time (or commit_telemetry.wall_time, or start + recorded wall_elapsed_s). If none of these exist, the cell is 無資料 and is never estimated.</li>
      <li><b>本輪 tick 長度與速率 / This run's tick length and speed</b>：${esc(tickText)}。整輪以 metrics.wall_time 量到的平均速率為 ${esc(avgText)} tick/現實秒。模擬世界時鐘相對牆鐘：${esc(ratioText)}。${esc(stepsNote)}</li>
      <li><b>實例 / Worked example</b>：${esc(example)}</li>
      <li><b>圖表軸 / Chart axes</b>：族群分頁圖的 X 軸是模擬時間（小時）/ sim time (h)，不是死亡數、也不是現實時間。人工死亡圖卡的 Y 軸是死亡數（個）/ deaths (count)。／ The Population charts' X axis is simulated hours, not a death count and not real time. The artificial-death card's Y axis is a count of deaths.</li>
      <li>畫面寫「無資料」的值都沒有推估、沒有補算。／ A value shown as 無資料 is never estimated.</li>
    </ol>
    <p class="muted">表頭提示同樣寫著：模擬世界時鐘 = 開跑實際時間 + sim_time_s；1 tick = ${esc(tickTip)}。</p>
  </section>`;
}
function artDeathFields(e, metric, tel) {
  // Only fields already on the event or the commit ledger; never invent a running count or post-death alive.
  const p = e.payload || {};
  const tick = present(e.tick) ? String(e.tick) : "無資料";
  const sim = typeof e.sim_time_s === "number" && isFinite(e.sim_time_s)
    ? (fmt(e.sim_time_s, 3) + " s（" + fmt(e.sim_time_s / 3600, 4) + " h，" + simClock(e.sim_time_s) + "）")
    : "無資料";
  const world = worldClockTaipei(e.sim_time_s);
  const record = eventWallTaipei(metric, tel);
  const ident = present(e.id) ? e.id : "無資料";
  const cause = present(e.cause) ? e.cause : "無資料";
  const hazard = present(p.hazard_per_s) ? String(p.hazard_per_s) : "無資料";
  let ordinal = "無資料";
  if (metric && typeof metric.simulated_deaths_total === "number") {
    const total = metric.simulated_deaths_total, delta = metric.simulated_deaths_delta;
    if (delta === 1) ordinal = "第 " + total + " 次（本提交帳本累計 " + total + "）";
    else ordinal = "無資料（本提交帳本累計 " + total + (present(delta) ? "，delta " + delta : "") + "；事件本身無序號）";
  }
  return {tick, sim, world, record, ident, cause, hazard, ordinal, aliveAfter: "無資料"};
}
function artDeathDetailRow(e, metric, tel) {
  const d = artDeathFields(e, metric, tel);
  return `<tr class="art-death-detail-row"><td colspan="11"><div class="art-death-detail">人工死亡明細 / Artificial death detail：tick ${esc(d.tick)} · 事件發生時間（模擬世界）${esc(d.world)} · 記錄時間（現實，台北）${esc(d.record)} · 模擬時間 ${esc(d.sim)} · 個體 id <span class="oid">${esc(d.ident)}</span> · cause ${esc(d.cause)} · hazard ${esc(d.hazard)} · 第幾次／累計 ${esc(d.ordinal)} · 死後 alive：${esc(d.aliveAfter)}（事件與該提交帳本皆無此欄，不推算）</div></td></tr>`;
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
  const telBy = runCache.telemetryByCommit || {};
  const tickS = runCache.tick_seconds;
  const tickTip = "模擬世界時鐘 = 開跑實際時間 + sim_time_s；1 tick = " + ((typeof tickS === "number") ? (tickS + " 模擬秒") : "無資料");
  const recTip = "該事件所在提交寫入時的實際牆鐘（台北）。沒有紀錄就顯示無資料，不推估。";
  const body = rows.map(e => {
    const metric = metricsByCommit[e.commit_seq];
    const tel = telBy[e.commit_seq];
    const main = `<tr class="${e.type === "simulated_death" ? "art-death-row" : ""}"><td>${esc(e.event_seq)}</td><td>${esc(e.commit_seq)}</td><td>${esc(e.tick)}</td><td class="wall-clock">${esc(worldClockTaipei(e.sim_time_s))}</td><td>${esc(simTimeCell(e))}</td><td class="wall-clock">${esc(eventWallTaipei(metric, tel))}</td><td>${esc(e.type)}</td>${oidCell(e.id)}${oidCell(e.parent_id)}${oidCell(e.lineage_id)}<td>${esc(e.cause)}</td></tr>`;
    return e.type === "simulated_death" ? main + artDeathDetailRow(e, metric, tel) : main;
  }).join("");
  box.innerHTML = `<div class="panel"><h3>事件時間線 / Event timeline</h3>
   <p class="art-death-summary">${artSummary}</p>
   <p><a href="#run=${enc(id)}&tab=events&after=0">⇤ 最早</a> · <a href="#run=${enc(id)}&tab=events&after=${Math.max(0, after - 200)}">◂ 前 200</a> · <a href="#run=${enc(id)}&tab=events&after=${next}">後 200 ▸</a> · <span class="muted">after_event_seq=${after}，本頁 ${rows.length} 筆；固定於 commit ${esc(s.commit_seq)} / pinned to the header snapshot</span></p>
   <table><tr><th>event_seq</th><th>commit</th><th>tick</th><th title="${esc(tickTip)}">事件發生時間（模擬世界）</th><th>模擬 h</th><th title="${esc(recTip)}">記錄時間（現實，台北）</th><th>type</th><th>id</th><th>parent</th><th>lineage</th><th>cause</th></tr>
   ${body}</table>
   ${MODE !== "live" && ARCH && ARCH.events_note ? `<p class="muted">${esc(ARCH.events_note)}</p>` : ""}</div>
   ${timeLegendHtml(ps)}`;
  maybeScrollLegend(box);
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

function markNav(r) {
  const n = $("#topnav"); if (!n) return; n.hidden = MODE !== "live";
  n.querySelectorAll("a").forEach(a => a.classList.toggle("on", (a.dataset.nav === "wcm") === (r.view === "wcm")));
}

// ---------------- 完整細胞 / Full cell (CME-ODE) pages (rebuilt 2026-12-07, Andreeva) ----------------
// One URL and one data file per run. Comparison is a separate page. No overlaid multi-run charts.
const WCM_NYP = "尚未產生 / not yet produced";
const WCM_CATALOG_RUN = "20261214_1456_wcmstatus8abc_332938cf";  // P8（log 160）；前一版 20261210_1538_wcmstatus_a103c006 保留不動
const WCM_STATUS = {running: ["執行中 running", "LIVE"], done: ["完成 done", "LIVE"], failed: ["失敗 failed", "ERROR"], starting: ["啟動中 starting", "INITIALIZING"], not_started: ["尚未開始 not started", "STOPPED"], unknown: ["未知 unknown", "STOPPED"]};
const WCM_COLOR = "#4fb3ff";

function wcmParseHash(raw) {
  const hash = (raw == null ? location.hash : raw).replace(/^#/, "");
  if (hash === "view=wcm" || hash.startsWith("view=wcm&") || hash.startsWith("view=wcm?")) {
    const h = new URLSearchParams(hash);
    const page = h.get("page");
    const run = h.get("wcm_run") || h.get("run");
    const cmp = h.get("cmp") || h.get("compare");
    if (cmp) return {view: "wcm", wcmPage: "compare", cmpId: cmp};
    if (run) return {view: "wcm", wcmPage: "run", wcmRun: run, wcmTab: h.get("tab") || "world"};
    if (page === "compare") return {view: "wcm", wcmPage: "compare", cmpId: "c7200_seed20261206"};
    return {view: "wcm", wcmPage: "index"};
  }
  if (hash === "wcm" || hash.startsWith("wcm/")) {
    const rest = hash.split("/").slice(1).filter(Boolean);
    if (!rest.length) return {view: "wcm", wcmPage: "index"};
    if (rest[0] === "compare") return {view: "wcm", wcmPage: "compare", cmpId: rest.slice(1).join("/") || "c7200_seed20261206"};
    let wcmTab = "world";
    if (rest.length >= 2 && ["world", "population", "lineage", "events", "records", "perf", "run7"].includes(rest[rest.length - 1])) wcmTab = rest.pop();
    if (rest[0] === "run_1" || rest[0] === "run_2") return {view: "wcm", wcmPage: "run", wcmRun: "c7200_seed20261206/" + rest[0], wcmAlias: rest[0], wcmTab};
    return {view: "wcm", wcmPage: "run", wcmRun: rest.join("/"), wcmTab};
  }
  return null;
}

function wcmDur(s) {
  if (typeof s !== "number" || !isFinite(s)) return WCM_NYP;
  const m = Math.floor(s / 60);
  return `${m} 分 ${(s - 60 * m).toFixed(0)} 秒（${fmt(s, 1)} s）`;
}

function wcmVal(v, digits) {
  if (v === undefined || v === null || v === "") return WCM_NYP;
  if (typeof v === "number") return fmt(v, digits == null ? 2 : digits);
  return esc(v);
}

function wcmSrc(path, runId) {
  const bits = [];
  if (runId) bits.push(`run ${esc(runId)}`);
  if (path) bits.push(`來源 source: ${esc(path)}`);
  return bits.length ? `<div class="muted wcm-src">${bits.join(" · ")}</div>` : "";
}

function wcmDisclaimer(d) {
  const zh = (d && d.disclaimer_zh) || "這是官方非空間（non-spatial）CME-ODE 模型，一次只模擬單一細胞；純模擬結果，不是生物或臨床證據。";
  const en = (d && d.disclaimer_en) || "Official non-spatial CME-ODE model, one cell per run; pure simulation, not biological or clinical evidence.";
  return `<div class="panel wcm-note"><b>${esc(zh)}</b><br><span class="muted">${esc(en)}</span></div>`;
}

function wcmNav(extra) {
  return `<p class="wcm-nav"><a href="#wcm">完整細胞目錄 / Full-cell index</a>${extra || ""}</p>`;
}

async function wcmParseLog(exportRunId) {
  const j = await getJSON(`api/runs/${enc(exportRunId)}/log`);
  const lines = String(j.log_tail || "").split("\n").map(s => s.trim()).filter(Boolean);
  if (!lines.length) throw new Error("empty export log: " + exportRunId);
  return JSON.parse(lines[lines.length - 1]);
}

async function wcmLoadCatalog() {
  return wcmParseLog(WCM_CATALOG_RUN);
}

function wcmFindRun(cat, id) {
  const alias = (cat.short_aliases || {})[id] || id;
  return (cat.runs || []).find(r => r.id === id || r.id === alias || r.page_hash === "#wcm/" + id);
}

function wcmFindCompare(cat, id) {
  const wanted = id || "c7200_seed20261206";
  return (cat.comparisons || []).find(c => c.id === wanted || c.page_hash === "#wcm/compare" && wanted === "c7200_seed20261206");
}

async function renderWcmPages(r) {
  const routeHash = location.hash;
  $("#main").textContent = "讀取本頁資料…";
  const cat = await wcmLoadCatalog();
  if (location.hash !== routeHash) return;
  if (cat.schema !== "wcm_catalog.v2") throw new Error("catalog schema is " + cat.schema + ", expected wcm_catalog.v2");
  if (r.wcmPage === "run") await wcmRenderRun(cat, r.wcmRun, r.wcmTab);
  else if (r.wcmPage === "compare") await wcmRenderCompare(cat, r.cmpId);
  else await wcmRenderIndex(cat);
}

function wcmTypeLabel(t) {
  return ({
    full_cycle: "完整週期 full cycle (7200 s)",
    smoke_60s: "冒煙測試 smoke (60 s)",
    smoke_60s_attempt_failed: "冒煙測試失敗嘗試 smoke attempt (failed)",
  })[t] || t || WCM_NYP;
}

function wcmRun8Members(cat, comparison) {
  const ids = comparison.run_ids;
  if (!Array.isArray(ids) || ids.length !== 3 || new Set(ids).size !== 3)
    throw new Error("Run 8 比較目錄需要三個不同的執行 ID");
  return ids.map(id => {
    const run = wcmFindRun(cat, id);
    if (!run || run.id !== id || !run.review_export_id || run.page_hash !== "#wcm/" + id)
      throw new Error("Run 8 詳情與目錄身分不符：" + id);
    return run;
  });
}

async function wcmRun8Review(meta, linkToDetails) {
  const d = await wcmLoadTabsData(meta.review_export_id, "wcm_run8_review.v1", meta.id);
  if (!Array.isArray(d.metrics) || !Array.isArray(d.sources))
    throw new Error("Run 8 判讀缺少數值或來源：" + meta.id);
  const title = linkToDetails ? `<a href="#wcm/${esc(meta.id)}">${esc(d.label)}</a>` : esc(d.label);
  const metrics = d.metrics.map(m => `<tr><th scope="row">${esc(m.label)}</th><td>${esc(m.value)}</td><td>${esc(m.reference)}</td><td>${esc(m.note)}</td></tr>`).join("");
  const sources = d.sources.map(s => `<tr><th scope="row">${esc(s.name)}</th><td class="hash">${esc(s.file)}</td><td class="hash">${esc(s.sha256)}</td></tr>`).join("");
  return `<section class="panel" data-attempt="${esc(meta.id)}"><h3>${title}</h3>
    <p><strong>${esc(d.conclusion)}</strong></p>
    <p>觀察終點 ${esc(d.endpoint_s)} 模擬秒 · 判讀時間 ${esc(d.assessed_at)}</p>
    <table><thead><tr><th>指標</th><th>本輪</th><th>對照或判準</th><th>判讀</th></tr></thead><tbody>${metrics}</tbody></table>
    <details><summary>來源與檔案指紋</summary><p class="muted">${esc(meta.id)}</p>
    <table><thead><tr><th>來源</th><th>檔案</th><th>SHA-256</th></tr></thead><tbody>${sources}</tbody></table></details></section>`;
}

function wcmIndexLabel(run) {
  if (run.run_number != null) return "Run " + run.run_number;
  return run.run_label ? run.run_label.replace(/^run\s*/i, "Run ") : run.id;
}

async function wcmRenderIndex(cat) {
  const runs = cat.runs || [];
  // Older catalogs classify numbered short observations as smoke_observe_data.
  const isTest = r => String(r.type).startsWith("smoke") && r.type !== "smoke_observe_data" && r.run_number == null;
  const cycles = runs.filter(r => !isTest(r)).sort((a, b) =>
    wcmIndexLabel(a).localeCompare(wcmIndexLabel(b), "en", {numeric: true}));
  const smoke = runs.filter(isTest);
  const full = cycles.filter(r => r.type === "full_cycle");
  const isolated = full.filter(r => ["withdrawn", "unusable"].includes(r.reference_status));
  const current = full.filter(r => !isolated.includes(r) && r.detail_kind !== "run8_review");
  const abc = (cat.comparisons || []).find(c => c.kind === "run8_review" && c.id === "run8abc");
  const summary = abc ? `<section class="panel"><h3>Run 8-A／B／C</h3>
    <p><a href="#wcm/compare/run8abc">三組結果與對照比較</a></p>
    <p class="wcm-nav">${wcmRun8Members(cat, abc).map(r => `<a href="${esc(r.page_hash)}">${esc(r.run_label || r.label_zh || r.id)} 詳情</a>`).join(" · ")}</p></section>` : "";
  const row = r => {
    const partial = !isTest(r) && Number.isFinite(r.sim_time_s) && r.sim_time_s < 7200;
    const [lab, cls] = partial ? ["未跑完整", "warn"] : WCM_STATUS[r.status] || [r.status, "STOPPED"];
    const type = partial ? `${r.sim_time_s.toLocaleString("en-US")} / 7,200 s` : wcmTypeLabel(r.type);
    return `<tr>
      <td><a href="${esc(r.page_hash)}">${esc(wcmIndexLabel(r))}</a></td>
      <td>${esc(type)}</td>
      <td>${esc(r.seed)}</td>
      <td><span class="badge ${esc(cls)}">${esc(lab)}</span></td>
      <td>${wcmVal(r.started)} → ${wcmVal(r.ended)}</td>
      <td>${r.wall_s == null ? "—" : wcmDur(r.wall_s)}</td>
      <td>${r.approval_ref == null ? "—" : wcmVal(r.approval_ref)}</td>
      <td class="muted">${esc(r.source_dir || WCM_NYP)}</td>
    </tr>`;
  };
  const cmp = (cat.comparisons || []).map(c => `<tr>
      <td><a href="${esc(c.page_hash)}">${esc(c.id)}</a></td>
      <td>${esc((c.run_ids || []).join(" vs "))}</td>
      <td>${esc(c.label_zh || "")}</td>
    </tr>`).join("");
  $("#main").innerHTML = `
    ${wcmDisclaimer(cat)}
    ${wcmNav("")}
    <h2>完整細胞模型目錄 / Full-cell model index</h2>
    <p class="muted">每一次 run 有自己的頁面與自己的資料檔，互不混用。比較只在獨立比較頁。／ Each run has its own page and its own data file. Comparison is a separate page.
    匯出時間 exported：${esc(cat.generated_at)}（${esc(cat.tz || "Asia/Taipei")}）</p>
    ${summary}
    <div class="panel"><h3>完整週期 / Full-cycle runs</h3>
      <table><tr><th>run</th><th>類型 type</th><th>種子 seed</th><th>狀態</th><th>開始→結束（Asia/Taipei）</th><th>牆鐘 wall</th><th>核准 approval</th><th>來源目錄</th></tr>
      ${cycles.map(row).join("") || `<tr><td colspan="8" class="muted">${WCM_NYP}</td></tr>`}</table>
    </div>
    <div class="panel"><h3>歷史隔離｜不可作為參考</h3>
      <table><tr><th>原始資料</th><th>判定依據</th></tr>
      ${isolated.map(r => `<tr><td><a href="${esc(r.page_hash)}">Run ${esc(r.run_number)}</a></td><td>${esc(r.reference_note)}</td></tr>`).join("")}</table>
    </div>
    <div id="wcm-assessments" class="panel"></div>
    <div class="panel"><h3>冒煙測試 / Smoke runs</h3>
      <p class="muted">冒煙測試與完整週期分開列，不會進入完整週期的圖表。／ Smoke runs are listed separately and never appear on a full-cycle chart.</p>
      <table><tr><th>run</th><th>類型 type</th><th>種子 seed</th><th>狀態</th><th>開始→結束（Asia/Taipei）</th><th>牆鐘 wall</th><th>核准 approval</th><th>來源目錄</th></tr>
      ${smoke.map(row).join("") || `<tr><td colspan="8" class="muted">${WCM_NYP}</td></tr>`}</table>
    </div>
    <div class="panel"><h3>比較頁 / Comparison pages</h3>
      <p class="muted">${abc ? "各頁所列的資料與比較方式見下表。／ Data and methods are listed for each comparison." : "比較頁只列 sha 與逐變數最大絕對差，不畫重疊曲線。／ Comparison pages show sha and per-variable max abs diff, not overlaid lines."}</p>
      <table><tr><th>比較 id</th><th>對象</th><th>說明</th></tr>${cmp || `<tr><td colspan="3" class="muted">${WCM_NYP}</td></tr>`}</table>
    </div>`;
  const assessments = $("#wcm-assessments");
  const sections = await Promise.all(current.map(async meta => {
    const origin = await wcmOrigin(meta);
    if (origin.engineering_acceptance) return wcmAccRun(origin.engineering_acceptance);
    if (origin.artificial_rule_result) return wcmRuleResult(origin);
    throw new Error("缺少本輪結果 " + meta.id);
  }));
  if (assessments.isConnected) assessments.innerHTML = "<h3>逐輪驗收與結果</h3>" + sections.join("");
}

function wcmRow(label, value, runId, source) {
  return `<tr><td>${esc(label)}</td><td>${value}${wcmSrc(source, runId)}</td></tr>`;
}

const WCM_TABS = [["world", "世界 World"], ["population", "族群 Population"], ["lineage", "譜系 Lineage"], ["events", "事件 Events"], ["records", "紀錄 Records"], ["perf", "量測 Performance"]];
const WCM_KIND = {observed: ["觀察 observed (from output file)", "LIVE"], derived: ["推算 derived", "INITIALIZING"], source_inference: ["原始碼推論，非觀察事件 source-code inference, NOT observed", "ERROR"]};

function wcmNum(v) {
  if (typeof v !== "number" || !isFinite(v)) return v == null ? WCM_NYP : esc(String(v));
  const a = Math.abs(v);
  if (a !== 0 && (a < 1e-3 || a >= 1e9)) return v.toExponential(6);
  return Number.isInteger(v) ? String(v) : fmt(v, 4);
}

async function wcmLoadTabsData(id, schema, runId) {
  const x = await wcmParseLog(id);
  if (x.schema !== schema) throw new Error("tab export schema is " + x.schema + ", expected " + schema);
  if (x.run_id !== runId) throw new Error("tab export run_id " + x.run_id + " != " + runId);
  return x;
}

function wcmFileRows(list, withScope) {
  return (list || []).map(f => `<tr><td>${esc(f.name)}${withScope ? `<div class="muted">${esc(f.scope === "this_run" ? "本 run 專屬 this run" : "共通治理紀錄 shared governance")}</div>` : ""}</td><td class="hash">${esc(f.path)}</td><td class="hash">${esc(f.sha256)}</td><td>${wcmVal(f.bytes, 0)}</td><td>${esc(f.mtime || "")}</td></tr>`).join("") || `<tr><td colspan="5" class="muted">${WCM_NYP}</td></tr>`;
}

async function wcmOrigin(meta) {
  const origin = await wcmParseLog(meta.origin_export_id);
  if (origin.schema !== "wcm_origin_record.v1" || origin.run_id !== meta.id ||
      origin.run_number !== meta.run_number || origin.source_dir !== meta.source_dir ||
      origin.reference_status !== meta.reference_status) throw new Error("原始資料身分不符 " + meta.id);
  for (const name of ["counts_1.csv", "SA_1.csv", "Flux_1.csv"]) {
    const f = origin.tables[name];
    if (!f || f.path !== origin.source_dir + "/" + name || !/^[0-9a-f]{64}$/.test(f.sha256))
      throw new Error("原始表來源不符 " + meta.id);
  }
  if (origin.engineering_acceptance && origin.engineering_acceptance.run_id !== meta.id)
    throw new Error("工程驗收身分不符 " + meta.id);
  if (origin.artificial_rule_result && origin.artificial_rule_result.attempt !== meta.id.split("/").pop())
    throw new Error("規則結果身分不符 " + meta.id);
  return origin;
}

function wcmRuleResult(origin) {
  const r = origin.artificial_rule_result;
  const outcome = {survived_artificial_rule: "未抽中，依規則存活至終點",
                   artificial_death: "觸發人工規則並到達指定停點", unresolved: "結果未定"}[r.status] || r.status;
  return `<div class="panel" data-attempt="${esc(origin.run_id)}"><h3>Run ${esc(origin.run_number)}｜人工規則結果</h3>
    <p><b>${esc(outcome)}</b> · ${esc(r.observed_sim_time_s)} 模擬秒</p>
    <p>起始 ${esc(r.n_initial)} · 依規則存活 ${esc(r.n_survived)} · 人工死亡 ${esc(r.n_artificial_death)} · 未定 ${esc(r.n_unresolved)}</p>
    <p class="muted">單一軌跡。來源 <code>${esc(r.source)}</code> · SHA-256 <span class="hash">${esc(r.source_sha256)}</span></p></div>`;
}

function wcmOriginPanel(o, expanded) {
  const download = "data:application/json;charset=utf-8," + encodeURIComponent(JSON.stringify(o, null, 2));
  const files = Object.entries(o.tables).map(([name, f]) =>
    `<tr><td>${esc(name)}</td><td>${esc(f.rows)} × ${esc(f.points)}</td><td>${esc(f.first_s)}–${esc(f.last_s)}</td><td class="hash">${esc(f.sha256)}</td></tr>`).join("");
  const geo = Object.entries(o.geometry).map(([key, v]) =>
    `<tr><td>${esc(key)}</td><td>${esc(v.initial)}</td><td>${esc(v.final)}</td><td>${esc(v.first_double_s)}</td><td>${esc(v.last_change_s)}</td><td>SA_1.csv · 第 ${esc(v.source_row)} 列</td></tr>`).join("");
  return `<details class="panel" ${expanded ? "open" : ""}><summary>Run ${esc(o.run_number)} 原始數據與檔案核對</summary>
    <p>目錄 <code>${esc(o.source_dir)}</code> · seed ${esc(o.summary.seed)}<br>${esc(o.summary.launcher_started)} → ${esc(o.summary.ended)}（台北）</p>
    <table><tr><th>原始檔案</th><th>變數列 × 時間點</th><th>模擬秒</th><th>SHA-256</th></tr>${files}</table>
    <table><tr><th>幾何量</th><th>起始</th><th>終值</th><th>首次達兩倍（秒）</th><th>最後變動（秒）</th><th>來源</th></tr>${geo}</table>
    <p class="muted">執行摘要 <code>${esc(o.summary.path)}</code> · SHA-256 ${esc(o.summary.sha256)}</p>
    <a href="${esc(download)}" download="run${esc(o.run_number)}-origin.json">下載本輪整理資料（JSON）</a></details>`;
}

async function wcmRenderRun(cat, runKey, tab) {
  const routeHash = location.hash;
  tab = (WCM_TABS.some(t => t[0] === tab) || tab === WCM_TAB_RUN7[0]) ? tab : "world";
  const meta = wcmFindRun(cat, runKey);
  if (!meta) {
    $("#main").innerHTML = `${wcmDisclaimer(cat)}${wcmNav("")}<div class="panel"><p class="err">目錄中沒有這個 run：${esc(runKey)}</p></div>`;
    return;
  }
  if (meta.detail_kind === "run8_review") {
    const section = await wcmRun8Review(meta, false);
    if (location.hash !== routeHash) return;
    $("#main").innerHTML = wcmDisclaimer(cat) + wcmNav(' · <a href="#wcm/compare/run8abc">Run 8-A／B／C 比較</a>') + section;
    return;
  }
  const origin = meta.origin_export_id ? await wcmOrigin(meta) : null;
  if (location.hash !== routeHash) return;
  if (origin && ["withdrawn", "unusable"].includes(origin.reference_status)) {
    $("#main").innerHTML = wcmNav("") + `<h2>Run ${esc(origin.run_number)}｜原始資料重整</h2>
      <div class="panel"><b>歷史隔離 · 不可參考</b><p>${esc(origin.reference_note)}</p></div>` + wcmOriginPanel(origin, true);
    return;
  }
  const d = await wcmParseLog(meta.export_run_id);
  if (location.hash !== routeHash) return;
  if (tab === WCM_TAB_RUN7[0] && !meta.run7_export_ids) tab = "world";
  if (d.schema !== "wcm_run.v2") throw new Error("run export schema is " + d.schema + ", expected wcm_run.v2");
  if (d.run_id !== meta.id) throw new Error("export run_id " + d.run_id + " != catalog id " + meta.id);
  if (origin && d.source_dir !== origin.source_dir) throw new Error("詳情來源目錄不符 " + meta.id);
  const id = d.run_id;
  const [lab, cls] = WCM_STATUS[d.status] || [d.status, "STOPPED"];
  const attempt = d.attempt_note ? `<p class="muted">${esc(d.attempt_note)}</p>` : "";
  const cmpLinks = (cat.comparisons || []).filter(c => (c.run_ids || []).includes(id))
    .map(c => `<a href="${esc(c.page_hash)}">比較 ${esc(c.id)} / compare</a>`).join(" · ");
  const tabsBar = `<div class="tabs">${wcmTabsFor(meta).map(([k, n]) => `<a class="${k === tab ? "on" : ""}" href="${esc(d.page_hash)}${k === "world" ? "" : "/" + k}">${n}</a>`).join("")}</div>`;
  $("#main").innerHTML = `
    ${wcmDisclaimer(d)}
    ${wcmNav(` · <a href="${esc(d.page_hash)}">${esc(id)}</a>${cmpLinks ? " · " + cmpLinks : ""}`)}
    <h2>${esc(id)} <span class="badge ${esc(cls)}">${esc(lab)}</span></h2>
    <p class="muted">本頁所有分頁只顯示這一筆 run 自己的資料檔，不含其他 run。／ Every tab on this page shows only this run's own data files, no other run.
    資料 API：<code>api/runs/${esc(meta.export_run_id)}/log</code> · 匯出時間 ${esc(d.generated_at)}</p>
    ${meta.run7_export_ids ? `<p class="warn">例外：「Run7 事件帳」分頁另外讀取配對對照支 ${esc(meta.run7_export_ids.control_run_id)} 的資料做疊圖與差值；其他分頁仍只顯示這一筆 run 自己的資料檔。／ Exception: the Run7 event-ledger tab also reads the paired control arm.</p>` : ""}
    ${origin && origin.artificial_rule_result ? wcmRuleResult(origin) : ""}
    ${origin ? wcmOriginPanel(origin, false) : ""}${attempt}${tabsBar}<div id="wcmtab"></div>`;
  const box = $("#wcmtab");
  const ids = meta.tabs_export_ids || {};
  if (tab === WCM_TAB_RUN7[0]) return wcmTabRun7(box, meta, d);
  if (tab === "world") return wcmTabWorld(box, meta, d, ids);
  if (!ids.tabs) {
    box.innerHTML = `<div class="panel"><p class="muted">${WCM_NYP}（目錄沒有這個 run 的分頁資料 / catalog has no tab data for this run）</p></div>`;
    return;
  }
  const x = await wcmLoadTabsData(ids.tabs, "wcm_tabs_x.v1", id);
  if (!box.isConnected) return;
  if (origin && x.source_dir !== origin.source_dir) throw new Error("分頁來源目錄不符 " + id);
  if (origin && ["population", "lineage"].includes(tab)) {
    box.innerHTML = `<div class="panel"><h3>${tab === "population" ? "族群" : "譜系"}｜${esc(id)}</h3>
      <p>本輪只追蹤一條完整細胞軌跡。原始輸出沒有可繪製的多個體或親子紀錄。</p></div>`;
    return;
  }
  if (tab === "events") return wcmTabEvents(box, d, x, ids);
  if (tab === "records") return wcmTabRecords(box, d, x, ids);
  if (tab === "perf") return wcmTabPerf(box, d, x, ids);
  return wcmTabNA(box, d, x, tab, ids);
}

// ---------------- Run7 事件帳分頁 / Run7 event-ledger tab (P9, P10; log 160, Andreeva 2026-12-11) ----------------
// 只在目錄項有 run7_export_ids 時顯示。event vs control 疊圖只限本分頁（李雅英決定檔 P9、Q2 的明文例外）。
// P10：標記線用本分頁自己的 wcmMarkChart()，不改共用 chart()；不動 wcmTabWorld。
const WCM_TAB_RUN7 = ["run7", "Run7 事件帳 Event ledger"];
const WCM_R7_EVENT = "#4fb3ff", WCM_R7_CONTROL = "#f0a35e", WCM_R7_DIFF = "#b48ef0", WCM_R7_MARK = "#ff5c5c";

function wcmTabsFor(meta) {
  return meta && meta.run7_export_ids ? WCM_TABS.concat([WCM_TAB_RUN7]) : WCM_TABS;
}

function wcmMarkChart(cv, series, markers, opts = {}) {
  const ctx = cv.getContext("2d"), W = cv.width, H = cv.height;
  const P = {l: 70, r: 14, t: 30, b: 40};
  ctx.fillStyle = "#0b0f14"; ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = "#e6edf3"; ctx.font = "14px sans-serif"; ctx.fillText(opts.title || "", P.l, 18);
  const xs = [], ys = [];
  for (const s of series) for (const p of s.pts) if (isFinite(p[0]) && isFinite(p[1]) && p[1] !== null) { xs.push(p[0]); ys.push(p[1]); }
  if (!xs.length) { ctx.fillStyle = "#8b98a5"; ctx.fillText("尚無資料 / no data", W / 2 - 50, H / 2); return; }
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
  let y0 = Math.min(...ys), y1 = Math.max(...ys);
  if (y0 === y1) { y0 -= 1; y1 += 1; }
  const X = x => P.l + (x - x0) / ((x1 - x0) || 1) * (W - P.l - P.r);
  const Y = y => H - P.b - (y - y0) / (y1 - y0) * (H - P.t - P.b);
  ctx.strokeStyle = "#2a3542"; ctx.fillStyle = "#8b98a5"; ctx.font = "11px sans-serif"; ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const yv = y0 + (y1 - y0) * i / 4, yy = Y(yv);
    ctx.beginPath(); ctx.moveTo(P.l, yy); ctx.lineTo(W - P.r, yy); ctx.stroke();
    ctx.fillText(wcmNum(+yv.toPrecision(5)), 4, yy + 4);
    const xv = x0 + (x1 - x0) * i / 4;
    ctx.fillText(String(+xv.toFixed(1)) + " s", X(xv) - 12, H - P.b + 16);
  }
  for (const m of markers || []) {
    if (!isFinite(m.t) || m.t < x0 || m.t > x1) continue;
    const xx = X(m.t);
    ctx.save(); ctx.strokeStyle = m.color || WCM_R7_MARK; ctx.setLineDash([5, 4]);
    ctx.beginPath(); ctx.moveTo(xx, P.t); ctx.lineTo(xx, H - P.b); ctx.stroke(); ctx.restore();
    ctx.fillStyle = m.color || WCM_R7_MARK; ctx.fillText(m.label || "", Math.min(xx + 3, W - P.r - 60), P.t + 10);
  }
  let lx = P.l;
  for (const s of series) {
    ctx.strokeStyle = s.color; ctx.lineWidth = 1.6; ctx.beginPath(); let on = false;
    for (const p of s.pts) {
      if (!(isFinite(p[0]) && isFinite(p[1]) && p[1] !== null)) { on = false; continue; }
      if (on) ctx.lineTo(X(p[0]), Y(p[1])); else { ctx.moveTo(X(p[0]), Y(p[1])); on = true; }
    }
    ctx.stroke();
    ctx.fillStyle = s.color; ctx.fillRect(lx, H - 14, 10, 4); ctx.fillStyle = "#e6edf3";
    ctx.fillText(s.name, lx + 14, H - 9); lx += 24 + ctx.measureText(s.name).width;
  }
}

function wcmR7Pts(ser, key) {
  const t = ser.t || [], v = ser[key] || [];
  return t.map((x, i) => [x, v[i] === undefined ? null : v[i]]);
}

function wcmR7Ec(atp, adp, amp) {
  const d = atp + adp + amp;
  return (typeof atp === "number" && typeof adp === "number" && typeof amp === "number" && d) ? (atp + 0.5 * adp) / d : null;
}

async function wcmTabRun7(box, meta, d) {
  const r7 = meta.run7_export_ids || {};
  const wins = r7.series_windows || [];
  const [led, ov, ...ws] = await Promise.all([wcmParseLog(r7.ledger), wcmParseLog(r7.series_overview), ...wins.map(w => wcmParseLog(w))]);
  if (!box.isConnected) return;
  if (led.schema !== "wcm_run7_ledger.v1") throw new Error("run7 ledger export schema is " + led.schema);
  if (ov.schema !== "wcm_run7_series.v1" || ov.part !== "overview_and_metrics") throw new Error("run7 series overview schema/part mismatch");
  const att = (led.attempts || []).find(a => a.label === r7.ledger_label);
  if (!att) throw new Error("事件帳沒有這一支 / ledger lacks arm " + r7.ledger_label);
  const evSrc = String((ov.sources || {}).event_counts || "");
  if (!evSrc.startsWith(d.source_dir + "/")) throw new Error("事件帳分頁來源目錄不符 " + evSrc + " vs " + d.source_dir);
  for (const w of ws) if (w.schema !== "wcm_run7_series.v1" || w.part !== "hit_window") throw new Error("run7 window export schema/part mismatch");
  const crit = led.criteria_now || {};
  const hits = att.hits || [];
  const ovs = ov.overview || {};
  const ecAt = (ser, t) => { const i = (ser.t || []).indexOf(t); return i < 0 ? null : {amp: (ser.event_amp || [])[i], ec: (ser.event_ec || [])[i]}; };
  const anySer = ws.length ? ws[0].series : ovs;
  const hitRows = hits.map(h => {
    const at = ecAt(anySer, h.t_apply_s != null ? h.t_apply_s : h.t_hit_s) || {};
    const pre = h.pre || {}, post = h.post || {};
    const preEc = wcmR7Ec(pre.M_atp_c, pre.M_adp_c, at.amp);
    return `<tr class="${h.applied ? "" : "err"}"><td>${esc(h.event_id)}</td><td>${wcmNum(h.t_hit_s)}</td><td>${wcmNum(h.t_apply_s)}</td>
      <td>${h.applied ? esc(h.label || h.status) : `<b class="err">${esc(h.label || "抽中未施加 / hit, not applied")}</b>`}</td>
      <td>${wcmNum(pre.M_atp_c)} → ${wcmNum(post.M_atp_c)}</td><td>${wcmNum(pre.M_adp_c)} → ${wcmNum(post.M_adp_c)}</td>
      <td>${wcmNum(pre.M_pi_c)} → ${wcmNum(post.M_pi_c)}</td><td>${wcmNum(at.amp)}</td>
      <td>${wcmNum(preEc == null ? null : +preEc.toFixed(4))} → ${wcmNum(at.ec == null ? null : +(+at.ec).toFixed(4))}</td></tr>`;
  }).join("") || `<tr><td colspan="9" class="muted">未抽中 / no hit</td></tr>`;
  const sched = att.draw_schedule || {};
  const plan = (sched.events || []).map(e => `<tr><td>${esc(e.draw_index)}</td><td>${esc(e.event_id)}</td><td>${wcmNum(e.t_draw_s)}</td><td>${wcmNum(e.t_apply_s)}</td></tr>`).join("");
  const term = att.termination || {};
  const per = ((ov.report_metrics || {}).per_hit || []).map(p => {
    const a = p.a_atp_ratio_min || {}, b = p.b_energy_charge_difference_max_abs || {}, c = p.c_return_to_control || {}, q = p.d_rehit_within_window || {};
    const cTxt = c.seconds != null ? `${wcmNum(c.seconds)} s（第 ${wcmNum(c.time_s)} 秒）` : esc(c.status || WCM_NYP);
    return `<tr><td>${esc(p.event_id)}</td><td>${wcmNum(a.value == null ? null : +a.value.toFixed(4))}（${wcmNum(a.time_s)} s）</td>
      <td>${wcmNum(b.signed_value == null ? null : +b.signed_value.toFixed(4))}（${wcmNum(b.time_s)} s）</td><td>${cTxt}</td>
      <td>${q.rehit ? "是 " + esc((q.rehit_times_s || []).join("、")) + " s" : "否"}</td></tr>`;
  }).join("") || `<tr><td colspan="5" class="muted">${WCM_NYP}</td></tr>`;
  const asm = r7.assessment ? `<p>判讀匯出 <code>${esc(r7.assessment)}</code></p>` : `<p class="muted">${esc(r7.assessment_note_zh || "沒有判讀匯出 / no assessment export")}</p>`;
  box.innerHTML = `
    <div class="panel wcm-note"><b>${esc(r7.exception_note_zh || "例外：本分頁把本支與配對對照支疊圖，只限 run7 配對頁。")}</b>
      <br><span class="muted">對照支 control：<a href="#wcm/${esc(r7.control_run_id)}">${esc(r7.control_run_id)}</a> · 施加前的值只在事件帳（CSV 該秒記施加後的值）；AMP 取 CSV 同秒。60 秒平均與瞬間指標只作報告列示，不是判準。</span></div>
    <div class="panel"><h3>判準狀態 / Criteria</h3>
      <p>state <b>${esc(crit.state)}</b> · ${esc(crit.criteria_version)} · sha256 <span class="hash">${esc(crit.sha256)}</span>（匯出時讀到的判準檔）<br><span class="muted">事件帳記錄內的判準 sha256 <span class="hash">${esc(att.ledger_criteria_sha256)}</span>（開跑當時）</span></p>
      <p class="muted">規則檔 v2 sha256 <span class="hash">${esc((led.rules || {}).sha256)}</span> · 事件帳 <code>${esc(att.ledger)}</code> sha256 <span class="hash">${esc(att.ledger_sha256)}</span> · 雜湊鏈 ${att.chain && att.chain.ok ? "完整 ok" : `<b class="err">有問題 ${esc(JSON.stringify((att.chain || {}).errors))}</b>`}（${esc((att.chain || {}).n_records)} 筆）</p>
      ${asm}</div>
    <div class="panel"><h3>抽籤計畫 / Draw schedule</h3>
      <p class="muted">事件 seed ${esc(sched.event_seed)} · 終點 ${esc(sched.endpoint_s)} s · 抽中後續抽 ${esc(sched.continue_drawing_after_hit)} · ${esc(sched.rule)}</p>
      <table><tr><th>#</th><th>event_id</th><th>抽中秒</th><th>施加秒</th></tr>${plan || `<tr><td colspan="4" class="muted">計畫內沒有抽中 / no hit in plan</td></tr>`}</table></div>
    <div class="panel"><h3>抽中與施加 / Hits and applies</h3>
      <p>抽中 ${esc((att.counts || {}).draw_hit)} · 施加 ${esc((att.counts || {}).apply)} · <b class="${(att.counts || {}).hit_not_applied ? "err" : ""}">抽中未施加 ${esc((att.counts || {}).hit_not_applied)}</b> · 無抽中的施加 ${esc((att.counts || {}).apply_without_hit)}</p>
      <table><tr><th>event_id</th><th>抽中秒</th><th>施加秒</th><th>狀態</th><th>ATP 前→後</th><th>ADP 前→後</th><th>Pi 前→後</th><th>AMP（CSV 同秒）</th><th>能荷 EC 前→後</th></tr>${hitRows}</table></div>
    <div class="panel"><h3>報告用瞬間指標（非判準）/ Report-only metrics</h3>
      <table><tr><th>event_id</th><th>(a) ATP 比例最小</th><th>(b) 能荷差（事件−對照）最大絕對值</th><th>(c) 回到對照附近</th><th>(d) 120 秒內再抽中</th></tr>${per}</table></div>
    <div class="panel"><h3>終止 / Termination</h3>
      <p>${esc(term.reason)} · rc ${esc(term.returncode)} <span class="muted">· ${esc(att.termination_note_zh || "")}</span></p></div>
    <div class="charts" id="wcmR7charts"></div>`;
  const host = $("#wcmR7charts", box);
  const marks = hits.map(h => ({t: h.t_apply_s != null ? h.t_apply_s : h.t_hit_s, label: (h.applied ? "施加 " : "未施加 ") + h.event_id, color: h.applied ? WCM_R7_MARK : "#ffd166"}));
  const groups = [["概覽（每 30 秒）/ Overview", ovs]].concat(ws.map((w, i) => [`抽中 ${i + 1} 前後各 ${wcmNum((w.window || {}).each_side_s)} 秒（1 秒）· ${(w.hit || {}).event_id}`, w.series || {}]));
  let n = 0;
  for (const [title, ser] of groups) {
    const ids = ["a", "e", "r", "d"].map(k => `wcmR7_${n}_${k}`); n += 1;
    host.insertAdjacentHTML("beforeend", `<h3>${esc(title)}</h3>` + ids.map(id => `<div class="panel"><canvas id="${id}" width="640" height="260"></canvas></div>`).join(""));
    wcmMarkChart($("#" + ids[0], host), [{name: "ATP 事件 event", color: WCM_R7_EVENT, pts: wcmR7Pts(ser, "event_atp")}, {name: "ATP 對照 control", color: WCM_R7_CONTROL, pts: wcmR7Pts(ser, "control_atp")}], marks, {title: "ATP（分子數）event vs control"});
    wcmMarkChart($("#" + ids[1], host), [{name: "EC 事件", color: WCM_R7_EVENT, pts: wcmR7Pts(ser, "event_ec")}, {name: "EC 對照", color: WCM_R7_CONTROL, pts: wcmR7Pts(ser, "control_ec")}], marks, {title: "能荷 EC = (ATP+0.5·ADP)/(ATP+ADP+AMP)"});
    wcmMarkChart($("#" + ids[2], host), [{name: "ATP 比例 event/control", color: WCM_R7_DIFF, pts: wcmR7Pts(ser, "atp_ratio")}], marks, {title: "ATP 比例（同秒）"});
    wcmMarkChart($("#" + ids[3], host), [{name: "EC 差 event−control", color: WCM_R7_DIFF, pts: wcmR7Pts(ser, "ec_difference")}, {name: "60 秒平均 EC 差（報告用）", color: "#7bd88f", pts: wcmR7Pts(ser, "report_only_rolling60_ec_difference")}], marks, {title: "能荷差（同秒；60 秒平均僅報告用）"});
  }
}

async function wcmTabWorld(box, meta, d, ids) {
  const id = d.run_id;
  const series = d.series || {};
  const seriesPath = series.source_path || "";
  const files = (d.files || []).map(f => `<tr>
      <td>${esc(f.name)}</td>
      <td class="hash">${esc(f.path)}</td>
      <td class="hash">${esc(f.sha256)}</td>
      <td>${wcmVal(f.bytes, 0)}</td>
    </tr>`).join("");
  const rec = d.record_package ? `<tr><td>完整紀錄包 record package</td><td><code>${esc(d.record_package)}</code>${wcmSrc(d.record_package, id)}</td></tr>` : "";
  const approvalNote = d.approval_ref_note ? `<div class="muted">${esc(d.approval_ref_note)}</div>` : "";
  const purpose = d.purpose ? `<details><summary>用途備註 RUN_PURPOSE（本 run 自己的 RUN_PURPOSE.json 原文；內容可能提到其他 run 的參考路徑，那是這份用途聲明的文字，不是本頁讀取其他 run 的資料 / this run\u0027s own RUN_PURPOSE.json verbatim; any other-run path inside it is text of that declaration, not data read from another run）</summary><pre class="wcm-log">${esc(JSON.stringify(d.purpose, null, 2))}</pre></details>` : "";
  const metricsSrc = d.wall_source;
  let w = null, wnote = "";
  if (ids.world) {
    const wd = await wcmLoadTabsData(ids.world, "wcm_tabs_world.v1", id);
    if (!box.isConnected) return;
    if (wd.source_dir !== d.source_dir) throw new Error("世界資料來源目錄不符 " + id);
    w = wd.series;
    wnote = `<p class="muted">世界資料檔 world data：<code>api/runs/${esc(ids.world)}/log</code> · 取樣 sampled every ${esc(String(w.stride_s))} s（共 ${esc(String(w.n_frames))} 個 1 s 欄位，畫 ${esc(String(w.n_plotted))} 點）· 來源 source: ${esc((w.source_files || []).join(" + "))}</p>`;
  } else {
    wnote = `<p class="muted">此 run 沒有 counts／SA 輸出檔，沒有時間序列可畫。／ This run has no counts/SA outputs; there is no time series to plot.</p>`;
  }
  const keyRows = w ? [["volume_L", "體積 volume (L)"], ["SA_nm2", "表面積 SA (nm²)"], ["ATP", "ATP 計數 count"], ["PEP", "PEP 計數 count"], ["ADP", "ADP 計數 count"], ["RNAP", "RNAP"], ["Ribosome", "核糖體 Ribosome"], ["Degradosome", "降解體 Degradosome"]].map(([k, n]) => {
    const a = w[k] || []; return `<tr><td>${esc(n)}</td><td>${wcmNum(a[0])}</td><td>${wcmNum(a[a.length - 1])}</td></tr>`;
  }).join("") : "";
  box.innerHTML = `
    <div class="panel wcm-run">
      <h3>這顆細胞的 run 摘要 / run summary（單一細胞）</h3>
      <table class="kv">
        ${wcmRow("類型 type", esc(wcmTypeLabel(d.type)), id, d.source_dir)}
        ${wcmRow("種子 seed", esc(d.seed), id, d.summary_path || d.source_dir)}
        ${wcmRow("核准 approval", wcmVal(d.approval_ref) + approvalNote, id, d.summary_path)}
        ${d.approval_ref_in_source_summary && d.approval_ref_in_source_summary !== d.approval_ref ? wcmRow("原始摘要欄位 approval_ref（未改寫）", esc(d.approval_ref_in_source_summary), id, d.summary_path) : ""}
        ${wcmRow("開始 / 結束（Asia/Taipei）", `${wcmVal(d.started)} → ${wcmVal(d.ended)}`, id, metricsSrc)}
        ${wcmRow("實際耗時 wall elapsed", wcmDur(d.wall_s), id, metricsSrc)}
        ${wcmRow("生物秒 sim time", wcmVal(d.sim_time_s, 0) + " s", id, d.summary_path)}
        ${wcmRow("returncode", wcmVal(d.returncode, 0), id, metricsSrc)}
        ${wcmRow("來源目錄 source dir", `<code>${esc(d.source_dir)}</code>`, id, d.source_dir)}
        ${rec}
      </table>
      ${purpose}
    </div>
    ${wnote}
    ${w ? `<div class="panel"><h3>起點與終點 / first and last sampled value（${esc(id)}）</h3>
      <table><tr><th>量</th><th>t=0</th><th>t=${esc(String(w.t_s[w.t_s.length - 1]))} s</th></tr>${keyRows}</table>
      ${wcmSrc((w.source_files || []).join(" + "), id)}</div>` : ""}
    <div class="grid2 charts">
      <div class="panel"><canvas id="wVol" width="640" height="280"></canvas></div>
      <div class="panel"><canvas id="wSA" width="640" height="280"></canvas></div>
      <div class="panel"><canvas id="wEn" width="640" height="280"></canvas></div>
      <div class="panel"><canvas id="wATPm" width="640" height="280"></canvas></div>
      <div class="panel"><canvas id="wPEPm" width="640" height="280"></canvas></div>
      <div class="panel"><canvas id="wRNAP" width="640" height="280"></canvas></div>
      <div class="panel"><canvas id="wRIB" width="640" height="280"></canvas></div>
      <div class="panel"><canvas id="wDEG" width="640" height="280"></canvas></div>
    </div>
    <div class="panel"><h3>輸出檔 / files（僅 ${esc(id)}）</h3>
      <table><tr><th>檔名</th><th>路徑 path</th><th>sha256</th><th>位元組</th></tr>
      ${files || `<tr><td colspan="4" class="muted">${WCM_NYP}</td></tr>`}</table>
    </div>
    <div class="panel"><h3>log 尾段 / last log lines</h3>
      ${wcmSrc(d.log_tail_source, id)}
      <pre class="wcm-log">${esc((d.log_tail || []).join("\n")) || WCM_NYP}</pre>
    </div>`;
  const src = w ? (w.source_files || []).join(" + ") : "";
  const pts = k => w && w[k] ? w.t_s.map((t, i) => [t, w[k][i]]).filter(p => typeof p[1] === "number") : [];
  const one = (cid, title, ylabel, k) => {
    const cv = document.getElementById(cid); if (!cv) return;
    chart(cv, pts(k).length ? [{name: `${id} · ${k}`, color: WCM_COLOR, pts: pts(k)}] : [], {title: `${title} — ${id} · 來源 ${src}`, ylabel, xlabel: "生物秒 bio-s"});
  };
  const cvSA = document.getElementById("wSA");
  if (cvSA) chart(cvSA, w ? [{name: "SA_nm2 總 total", color: "#4fb3ff", pts: pts("SA_nm2")}, {name: "SA_lipid", color: "#f0883e", pts: pts("SA_lipid")}, {name: "SA_ptn", color: "#3fb950", pts: pts("SA_ptn")}] : [], {title: `表面積 SA nm²（總／脂質／蛋白）— ${id} · 來源 ${(w && w.source_files || [])[0] || ""}`, ylabel: "nm²", xlabel: "生物秒 bio-s"});
  const cvEn = document.getElementById("wEn");
  if (cvEn) chart(cvEn, w ? [{name: "ATP", color: "#4fb3ff", pts: pts("ATP")}, {name: "ADP", color: "#f0883e", pts: pts("ADP")}, {name: "PEP", color: "#3fb950", pts: pts("PEP")}] : [], {title: `ATP／ADP／PEP 計數 count — ${id} · 來源 ${src}`, ylabel: "個 count", xlabel: "生物秒 bio-s"});
  one("wVol", "體積 volume", "L", "volume_L");
  one("wATPm", "ATP 濃度 conc. (mM，由 counts 與 volume 推算 derived)", "mM", "ATP_mM");
  one("wPEPm", "PEP 濃度 conc. (mM，由 counts 與 volume 推算 derived)", "mM", "PEP_mM");
  one("wRNAP", "RNAP 計數 count", "個 count", "RNAP");
  one("wRIB", "核糖體 Ribosome 計數 count", "個 count", "Ribosome");
  one("wDEG", "降解體 Degradosome 計數 count", "個 count", "Degradosome");
}

function wcmDetailHtml(e) {
  const dt = e.detail || {};
  const lab = dt.label_zh ? `<div class="err"><b>${esc(dt.label_zh)}</b><br>${esc(dt.label_en || "")}</div>` : "";
  const skip = new Set(["label_zh", "label_en", "reference_source", "source_condition"]);
  const bits = Object.entries(dt).filter(([k]) => !skip.has(k)).map(([k, v]) => `${esc(k)}=${typeof v === "number" ? wcmNum(v) : esc(String(v))}`);
  const cond = dt.source_condition ? `<div class="muted">${esc(dt.source_condition)}</div>` : "";
  const refs = dt.reference_source ? `<div class="muted">參考來源 reference: ${esc(dt.reference_source)}</div>` : "";
  return `${lab}${bits.length ? `<div class="muted">${bits.join(" · ")}</div>` : ""}${cond}${refs}`;
}

function wcmTabEvents(box, d, x, ids) {
  const id = d.run_id;
  const rules = x.rules || {};
  const rows = (x.events || []).map(e => {
    const [kl, kc] = WCM_KIND[e.kind] || [e.kind, "STOPPED"];
    const when = e.t_s != null ? `${wcmNum(e.t_s)} s（生物秒 bio-s）` : esc(e.wall_time || "");
    return `<tr>
      <td>${esc(String(e.seq))}</td>
      <td><b>${esc(e.title_zh)}</b><br><span class="muted">${esc(e.title_en)}</span><br><span class="badge ${esc(kc)}">${esc(kl)}</span></td>
      <td>${when}</td>
      <td>${wcmNum(e.value)} <span class="muted">${esc(e.unit || "")}</span>${wcmDetailHtml(e)}</td>
      <td class="hash">${esc(e.rule_id)}</td>
      <td class="hash">${esc(e.source)}<br>${esc(e.locator)}</td>
    </tr>`;
  }).join("");
  const notTrig = (x.rules_not_triggered || []).map(n => `<tr><td class="hash">${esc(n.rule_id)}</td><td>${esc(n.reason_zh)}<br><span class="muted">${esc(n.reason_en)}</span></td></tr>`).join("");
  const ruleRows = (rules.rules || []).map(r => `<tr><td class="hash">${esc(r.id)}</td><td>${esc((WCM_KIND[r.kind] || [r.kind])[0])}</td><td>${esc(r.title_zh)}<br><span class="muted">${esc(r.title_en)}</span></td><td>${esc(r.rule_zh)}<br><span class="muted">${esc(r.rule_en)}</span></td><td class="hash">${esc(r.source_file)}<br>${esc(r.locator)}</td></tr>`).join("");
  const ws = x.slow_step_warnings || {};
  const wrows = (ws.rows || []).map(r => `<tr><td>${esc(String(r[0]))}</td><td>${wcmNum(r[1])}</td><td>${wcmNum(r[2])}</td></tr>`).join("");
  box.innerHTML = `
    <div class="panel wcm-note"><b>純模擬結果，不是生物或臨床證據。</b>每個事件都由這一筆 run 自己的輸出檔，依下方「規則定義」機械判定；沒有任何事件是手寫或推測的觀察。<br>
      <span class="muted">Pure simulation, not biological or clinical evidence. Every event is detected mechanically from this run's own output files by the rules below; no event is hand-written.</span></div>
    <div class="panel"><h3>事件時間線 / Event timeline — ${esc(id)}（${esc(String((x.events || []).length))} 筆）</h3>
      <p class="muted">資料 API：<code>api/runs/${esc(ids.tabs)}/log</code> · 規則檔 rules file <code>${esc(rules.file)}</code> ${esc(rules.version)} · sha256 <span class="hash">${esc(rules.sha256)}</span></p>
      <table><tr><th>#</th><th>事件 event</th><th>時間 time</th><th>值 value</th><th>規則 rule</th><th>來源檔／位置 source / locator</th></tr>${rows || `<tr><td colspan="6" class="muted">${WCM_NYP}</td></tr>`}</table>
    </div>
    ${notTrig ? `<div class="panel"><h3>沒有觸發的規則 / rules not triggered</h3><table><tr><th>規則</th><th>原因</th></tr>${notTrig}</table></div>` : ""}
    <div class="panel"><h3>ODE 慢步警告逐筆 / every ODE slow-step warning（${esc(String((ws.rows || []).length))} 筆，規則 ${esc(ws.rule_id || "")}）</h3>
      ${wcmSrc(ws.source, id)}
      <details><summary>展開 / expand</summary><table><tr><th>${esc((ws.columns || [])[0] || "log_line")}（log_1.txt 行號）</th><th>${esc((ws.columns || [])[1] || "sim_time_s")}</th><th>${esc((ws.columns || [])[2] || "seconds")}</th></tr>${wrows || `<tr><td colspan="3" class="muted">沒有 / none</td></tr>`}</table></details>
    </div>
    <div class="panel"><h3>規則定義 / Rule definitions（${esc(rules.version || "")}，版本化檔案）</h3>
      <table><tr><th>規則 id</th><th>類別</th><th>名稱</th><th>判定規則 detection rule</th><th>來源檔／位置</th></tr>${ruleRows}</table>
    </div>`;
}

function wcmTabRecords(box, d, x, ids) {
  const id = d.run_id;
  const r = x.records || {};
  const ap = r.approval || {};
  if (d.type === "full_cycle") {
    const groups = [["本輪原始輸出", r.raw_outputs], ["本輪執行與封存紀錄", r.summary_files]];
    box.innerHTML = groups.map(([label, list]) => `<div class="panel"><h3>${label}｜${esc(id)}</h3>
      <table><tr><th>檔名</th><th>來源路徑</th><th>SHA-256</th><th>位元組</th><th>修改時間</th></tr>
      ${wcmFileRows(list)}</table></div>`).join("");
    return;
  }
  box.innerHTML = `
    <div class="panel"><h3>核准 / Approval — ${esc(id)}</h3>
      <table class="kv"><tr><td>approval_ref（採用）</td><td>${wcmVal(ap.approval_ref)}</td></tr>
      ${ap.approval_ref_in_source_summary ? `<tr><td>原始摘要檔欄位（未改寫）</td><td>${esc(ap.approval_ref_in_source_summary)}</td></tr>` : ""}
      ${ap.note ? `<tr><td>說明 note</td><td>${esc(ap.note)}</td></tr>` : ""}</table>
    </div>
    <div class="panel"><h3>原始輸出檔 / raw outputs（唯讀，僅 ${esc(id)}）</h3>
      <table><tr><th>檔名</th><th>路徑 path</th><th>sha256</th><th>位元組</th><th>修改時間 mtime</th></tr>${wcmFileRows(r.raw_outputs)}</table></div>
    <div class="panel"><h3>摘要檔 / summary files</h3>
      <table><tr><th>檔名</th><th>路徑 path</th><th>sha256</th><th>位元組</th><th>修改時間 mtime</th></tr>${wcmFileRows(r.summary_files)}</table></div>
    <div class="panel"><h3>紀錄包 / record package${d.record_package ? `（<code>${esc(d.record_package)}</code>）` : ""}</h3>
      <table><tr><th>檔名</th><th>路徑 path</th><th>sha256</th><th>位元組</th><th>修改時間 mtime</th></tr>${wcmFileRows(r.record_package)}</table>
      <h4>紀錄包上層的 run 專屬檔 / run-specific files at the package root</h4>
      <table><tr><th>檔名</th><th>路徑 path</th><th>sha256</th><th>位元組</th><th>修改時間 mtime</th></tr>${wcmFileRows(r.record_root_files)}</table></div>
    <div class="panel"><h3>工作紀錄 / work logs</h3>
      <p class="muted">「本 run 專屬」是只談這一次 run 的紀錄；「共通治理紀錄」是兩次 run 共用的頁面、規則與稽核紀錄。紀錄 53 本身在匯出之後才寫成，見 log/2026-12-07/53.*。／ "this run" logs concern only this run; "shared governance" logs cover pages, rules and audits for both runs. Log 53 was written after this export.</p>
      <table><tr><th>檔名</th><th>路徑 path</th><th>sha256</th><th>位元組</th><th>修改時間 mtime</th></tr>${wcmFileRows(r.logs, true)}</table></div>
    <p class="muted">資料 API：<code>api/runs/${esc(ids.tabs)}/log</code> · 匯出時間 ${esc(x.generated_at)}</p>`;
}

function wcmTabPerf(box, d, x, ids) {
  const id = d.run_id;
  const p = x.perf || {};
  const ss = p.slow_step || {};
  const sp = p.speed_sim_s_per_wall_s;
  const kv = (k, v, src) => wcmRow(k, v, id, src);
  const mh = p.memory_history;
  const mhHtml = mh ? `<p class="muted">${esc(mh.note_zh)}<br>${esc(mh.note_en)}<br>來源 source: <span class="hash">${esc(mh.source)}</span> sha256 <span class="hash">${esc(mh.sha256)}</span></p>
      <details><summary>展開 ${esc(String((mh.rows || []).length))} 筆 / expand rows</summary><table><tr>${(mh.columns || []).map(c => `<th>${esc(c)}</th>`).join("")}</tr>${(mh.rows || []).map(r => `<tr>${r.map(c => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</table></details>`
    : `<p class="muted">${esc(p.memory_history_gap_zh || WCM_NYP)}<br>${esc(p.memory_history_gap_en || "")}</p>`;
  box.innerHTML = `
    <div class="panel wcm-run"><h3>量測 / Performance — ${esc(id)}</h3>
      <table class="kv">
        ${kv("實際耗時 wall", wcmDur(p.wall_s), p.source_metrics)}
        ${kv("生物秒 sim time", wcmVal(p.sim_time_s, 0) + " s", p.source_metrics)}
        ${kv("速度 speed", sp == null ? WCM_NYP : `${fmt(sp, 4)} 生物秒 / 牆鐘秒 sim-s per wall-s（每生物秒 ${fmt(p.wall_s_per_sim_s, 3)} 牆鐘秒）`, p.source_metrics)}
        ${kv("開始 → 結束（Asia/Taipei）", `${wcmVal(p.started)} → ${wcmVal(p.ended)}`, p.source_metrics)}
        ${kv("returncode / 被 harness 中止", `${wcmVal(p.returncode, 0)} / ${p.aborted_by_harness == null ? "否 no" : esc(String(p.aborted_by_harness))}`, p.source_metrics)}
        ${kv("峰值 RSS peak tree", p.peak_tree_rss_MiB == null ? WCM_NYP : fmt(p.peak_tree_rss_MiB, 1) + " MiB", p.source_metrics)}
        ${kv("單一程序峰值 peak single proc", p.peak_single_proc_rss_MiB == null ? WCM_NYP : fmt(p.peak_single_proc_rss_MiB, 1) + " MiB", p.source_metrics)}
        ${kv("RSS 上限 limit", p.rss_limit_MiB == null ? WCM_NYP : fmt(p.rss_limit_MiB, 0) + " MiB", p.source_metrics)}
        ${kv("MemAvailable 起始 → 最低", `${wcmVal(p.MemAvailable_start_MiB, 0)} → ${wcmVal(p.MemAvailable_min_MiB, 0)} MiB`, p.source_metrics)}
        ${kv("SwapFree 起始 → 最低", `${wcmVal(p.SwapFree_start_MiB, 0)} → ${wcmVal(p.SwapFree_min_MiB, 0)} MiB`, p.source_metrics)}
      </table>
    </div>
    <div class="panel"><h3>板上記憶體歷史 / Board memory history</h3>${mhHtml}</div>
    <div class="panel"><h3>log 結尾的耗時分解 / timing lines at the end of log_1.txt</h3>
      ${wcmSrc(p.log_timing_source, id)}
      <pre class="wcm-log">${esc((p.log_timing_lines || []).join("\n")) || WCM_NYP}</pre></div>
    <div class="panel"><h3>ODE 慢步警告統計 / slow-step warning statistics</h3>
      ${wcmSrc(ss.source, id)}
      <table class="kv"><tr><td>筆數 count</td><td>${wcmVal(ss.count, 0)}</td></tr><tr><td>總秒數 total (s)</td><td>${wcmVal(ss.total_s, 3)}</td></tr><tr><td>最長 max (s)</td><td>${wcmVal(ss.max_s, 3)}</td></tr><tr><td>平均 mean (s)</td><td>${wcmVal(ss.mean_s, 3)}</td></tr></table>
    </div>
    <div class="panel"><canvas id="wWarn" width="640" height="280"></canvas></div>
    <p class="muted">資料 API：<code>api/runs/${esc(ids.tabs)}/log</code> · 匯出時間 ${esc(x.generated_at)}</p>`;
  const rows = ((x.slow_step_warnings || {}).rows || []);
  const cv = document.getElementById("wWarn");
  if (cv) chart(cv, rows.length ? [{name: "ODE slow step", color: WCM_COLOR, pts: rows.map(r => [r[1], r[2]])}] : [], {title: `ODE 慢步警告耗時 s（每筆）— ${id} · 來源 ${(x.slow_step_warnings || {}).source || ""}`, ylabel: "秒 s", xlabel: "生物秒 bio-s"});
}

function wcmTabNA(box, d, x, tab, ids) {
  const id = d.run_id;
  const n = x.not_applicable || {};
  const name = tab === "population" ? "族群 Population" : "譜系 Lineage";
  const occ = (n.division_started_occurrences_in_programs || []).map(o => `<tr><td class="hash">${esc(o.file)}:${esc(String(o.line))}</td><td><code>${esc(o.text)}</code></td></tr>`).join("");
  const snip = (n.volume_cap_code || []).map(o => `<tr><td class="hash">${esc(o.file)}:${esc(String(o.line))}</td><td><code>${esc(o.text)}</code></td></tr>`).join("");
  const rd = (n.readme_context || []).map(o => `<tr><td class="hash">${esc(o.file)}:${esc(String(o.line))}</td><td>${esc(o.text)}</td></tr>`).join("");
  const outside = (n.division_started_used_outside_programs || []);
  box.innerHTML = `
    <div class="panel wcm-note"><h3>${esc(name)} — ${esc(n.message_zh || "")}</h3>
      <p><b>${esc(n.message_zh || "")}</b><br><span class="muted">${esc(n.message_en || "")}</span></p>
      <p>${esc(n.claim_zh || "")}<br><span class="muted">${esc(n.claim_en || "")}</span></p>
      <p class="muted">這一頁沒有任何資料表或曲線，也沒有編造的族群或譜系。／ No tables or charts and no invented population or lineage data on this tab.</p>
    </div>
    <div class="panel"><h3>原始碼證據 1：division_started 全部出現處 / every occurrence of division_started in programs/</h3>
      <table><tr><th>檔案:行</th><th>內容</th></tr>${occ || `<tr><td colspan="2" class="muted">${WCM_NYP}</td></tr>`}</table>
      <p class="muted">CMEODE_WCM 其他 .py 是否使用 division_started：${outside.length ? esc(outside.join(", ")) : "沒有 none"}。</p></div>
    <div class="panel"><h3>原始碼證據 2：體積上限程式 / volume-cap code（communicate.py）</h3>
      <table><tr><th>檔案:行</th><th>內容</th></tr>${snip || `<tr><td colspan="2" class="muted">${WCM_NYP}</td></tr>`}</table></div>
    <div class="panel"><h3>官方 README 脈絡 / README context</h3>
      <table><tr><th>檔案:行</th><th>內容</th></tr>${rd || `<tr><td colspan="2" class="muted">${WCM_NYP}</td></tr>`}</table>
      <p class="muted">${esc(n.readme_note_zh || "")}<br>${esc(n.readme_note_en || "")}</p></div>
    ${n.cross_check_file ? `<p class="muted">交叉檢查檔 cross-check file：<span class="hash">${esc(n.cross_check_file.path)}</span> sha256 <span class="hash">${esc(n.cross_check_file.sha256)}</span></p>` : ""}
    <p class="muted">資料 API：<code>api/runs/${esc(ids.tabs)}/log</code> · 匯出時間 ${esc(x.generated_at)}</p>`;
}

function wcmChartOne(canvasId, title, ylabel, runId, series, key, sourcePath, ref) {
  const cv = document.getElementById(canvasId);
  if (!cv) return;
  const ts = (series && series.t_s) || [];
  const ys = series && series[key];
  const pts = [];
  if (ys && ys.length) {
    for (let i = 0; i < ts.length; i++) if (typeof ys[i] === "number") pts.push([ts[i], ys[i]]);
  }
  const srcNote = sourcePath ? ` · 來源 ${sourcePath}` : "";
  const refNote = (typeof ref === "number") ? ` · t0 參考 ${ref}` : "";
  const fullTitle = `${title} — ${runId}${srcNote}${refNote}`;
  const legend = `${runId} · ${key}`;
  chart(cv, pts.length ? [{name: legend, color: WCM_COLOR, pts}] : [], {
    title: fullTitle,
    ylabel,
    xlabel: "生物秒 bio-s",
  });
}

async function wcmRenderCompare(cat, cmpId) {
  const routeHash = location.hash;
  if (cmpId === "c7200_seed20261206") {
    $("#main").innerHTML = wcmNav("") + '<div class="panel"><h3>歷史比較已隔離</h3><p>此比較涉及已撤回或不可參考的軌跡。各輪原始檔案可從目錄獨立查閱。</p></div>';
    return;
  }
  const meta = wcmFindCompare(cat, cmpId);
  if (!meta) {
    $("#main").innerHTML = `${wcmDisclaimer(cat)}${wcmNav("")}<div class="panel"><p class="err">目錄中沒有這個比較：${esc(cmpId)}</p></div>`;
    return;
  }
  if (meta.kind === "run8_review") {
    const members = wcmRun8Members(cat, meta);
    const sections = await Promise.all(members.map(run => wcmRun8Review(run, true)));
    if (location.hash !== routeHash) return;
    $("#main").innerHTML = wcmDisclaimer(cat) + wcmNav("") + `<h2>${esc(meta.label_zh || "Run 8-A／B／C")}</h2>` + sections.join("");
    return;
  }
  const d = await wcmParseLog(meta.export_run_id);
  if (location.hash !== routeHash) return;
  if (d.schema !== "wcm_compare.v2") throw new Error("compare export schema is " + d.schema + ", expected wcm_compare.v2");
  const files = (d.files || []).map(f => `<tr>
      <td>${esc(f.name)}</td>
      <td>${f.match ? "是 yes" : "否 no"}</td>
      <td class="hash">${esc(f.path_a || WCM_NYP)}<br>${esc(f.sha256_a || WCM_NYP)}</td>
      <td class="hash">${esc(f.path_b || WCM_NYP)}<br>${esc(f.sha256_b || WCM_NYP)}</td>
    </tr>`).join("");
  const diff = d.counts_diff;
  let diffHtml = `<p class="muted">${WCM_NYP}</p>`;
  if (diff) {
    const nz = (diff.nonzero_variables || []).map(z => `<tr><td>${esc(z.name)}</td><td>${wcmVal(z.max_abs_diff)}</td><td>${wcmVal(z.first_nonzero_t_s)}</td></tr>`).join("");
    const ex = (diff.example_variables || []).map(z => `<tr><td>${esc(z.name)}</td><td>${wcmVal(z.max_abs_diff)}</td></tr>`).join("");
    diffHtml = `
      ${wcmSrc(diff.source_a, d.run_a && d.run_a.run_id)}
      ${wcmSrc(diff.source_b, d.run_b && d.run_b.run_id)}
      <table class="kv">
        <tr><td>方法 method</td><td>${esc(diff.method || WCM_NYP)}</td></tr>
        <tr><td>sha256 是否相同</td><td>${diff.sha256_identical ? "是 identical" : "否 different"}</td></tr>
        <tr><td>變數個數 n_variables</td><td>${wcmVal(diff.n_variables, 0)}</td></tr>
        <tr><td>時間點 n_timepoints</td><td>${wcmVal(diff.n_timepoints, 0)}</td></tr>
        <tr><td>全體最大絕對差 max abs diff overall</td><td>${wcmVal(diff.max_abs_diff_overall)}</td></tr>
        <tr><td>非零差的變數個數</td><td>${wcmVal(diff.n_variables_with_nonzero_diff, 0)}</td></tr>
        ${diff.error ? `<tr><td>錯誤</td><td class="err">${esc(diff.error)}</td></tr>` : ""}
      </table>
      <h4>非零差的變數 / variables with nonzero diff</h4>
      <table><tr><th>變數</th><th>max abs diff</th><th>第一個非零時間 first t (s)</th></tr>
      ${nz || `<tr><td colspan="3" class="muted">沒有非零差（全部為 0）/ none (all zero)</td></tr>`}</table>
      <h4>示例變數 / example variables</h4>
      <table><tr><th>變數</th><th>max abs diff</th></tr>${ex || `<tr><td colspan="2" class="muted">${WCM_NYP}</td></tr>`}</table>`;
  }
  $("#main").innerHTML = `
    ${wcmDisclaimer(d)}
    ${wcmNav(` · 比較 / compare ${esc(d.compare_id)}`)}
    <h2>比較頁 / Comparison — ${esc(d.compare_id)}</h2>
    <p><b>${esc(d.label_zh || "")}</b><br><span class="muted">${esc(d.label_en || "")}</span></p>
    <p>對照：<a href="${esc((d.run_a || {}).page_hash || "#wcm")}">${esc((d.run_a || {}).run_id)}</a>
      （<code>${esc((d.run_a || {}).source_dir || "")}</code>）
      vs
      <a href="${esc((d.run_b || {}).page_hash || "#wcm")}">${esc((d.run_b || {}).run_id)}</a>
      （<code>${esc((d.run_b || {}).source_dir || "")}</code>）</p>
    <p class="muted">本頁沒有曲線圖，避免兩條軌跡疊在一起。／ This page has no line charts, so one run cannot hide the other.
    資料 API：<code>api/runs/${esc(meta.export_run_id)}/log</code> · 匯出時間 ${esc(d.generated_at)}</p>
    <div class="panel"><h3>檔案 sha256（含完整路徑）</h3>
      <table><tr><th>檔名</th><th>一致 match</th><th>run_a 路徑 / sha256</th><th>run_b 路徑 / sha256</th></tr>
      ${files || `<tr><td colspan="4" class="muted">${WCM_NYP}</td></tr>`}</table>
    </div>
    <div class="panel"><h3>counts_1.csv 逐變數最大絕對差 / per-variable max abs diff</h3>
      ${diffHtml}
    </div>`;
}

// ---- 69 (2026-12-08, Andreeva): 驗收結果 / acceptance results section. Add-only; Lex 09:24「好，新增驗收結果」(relayed by 林語晴).
// Reads only the export pseudo-run written by tools/wcm_viewer/export_wcm_acceptance.py; existing renderers are untouched.
const WCM_ACC_LABEL = {PASS: ["通過 PASS", "LIVE"], FAIL: ["未通過 FAIL", "ERROR"], REPORT_DIFF: ["只報告差值 REPORT", "INITIALIZING"],
  REPORT: ["只報告 REPORT", "INITIALIZING"], UNDETERMINED: ["無法判定 UNDETERMINED", "STOPPED"],
  NOT_COMPUTED: ["未計算／只報告 not computed / report only", "STOPPED"], NOT_COMPUTED_DEFINITION_PENDING: ["未計算／只報告 not computed / report only", "STOPPED"],
  NOT_IN_FILE: ["驗收檔無此項 not in file", "STOPPED"], ACCEPTED: ["驗收通過 ACCEPTED", "LIVE"], NOT_ACCEPTED: ["驗收未通過 NOT_ACCEPTED", "ERROR"]};
function wcmAccBadge(s) { const [l, c] = WCM_ACC_LABEL[s] || [s == null ? "—" : s, "STOPPED"]; return `<span class="badge ${esc(c)}">${esc(l)}</span>`; }
function wcmAccJudge(j) { return j == null ? "—" : ({MUST: "MUST 必須通過", REPORT: "REPORT 只報告", REPORT_DIFF: "REPORT 只報告差值", REPORT_UNDETERMINED: "REPORT 無法判定", NOT_COMPUTED: "未計算 not computed"})[j] || j; }
function wcmAccV(v) { if (v == null) return "—"; if (typeof v === "number") return wcmNum(v); if (typeof v === "object") return esc(Object.entries(v).map(([k, x]) => `${k}=${typeof x === "number" ? (Number.isInteger(x) ? x : +x.toFixed(2)) : JSON.stringify(x)}`).join(", ")); return esc(String(v)); }
function wcmAccRun(run) {
  const rows = (run.checks || []).map(c => {
    const sub = (c.sub || []).map(s => `<tr class="muted"><td></td><td>${esc(s.group)}</td><td>${s.status ? wcmAccBadge(s.status) : ""}${s.judge ? " " + esc(wcmAccJudge(s.judge)) : ""}</td><td>${wcmAccV(s.value)}${s.free != null ? ` <span class="muted">(free ${wcmAccV(s.free)})</span>` : ""}</td><td>${wcmAccV(s.expected)}</td><td>${wcmAccV(s.difference)}</td><td></td></tr>`).join("");
    return `<tr><td><b>${esc(c.code)}</b></td><td>${esc(c.key || "—")}</td><td>${wcmAccBadge(c.status)} <span class="muted">${esc(wcmAccJudge(c.judge))}</span></td><td>${wcmAccV(c.value)}</td><td>${wcmAccV(c.expected)}</td><td>${wcmAccV(c.difference)}</td><td class="muted">${esc(c.note || "")}</td></tr>${sub}`;
  }).join("");
  return `<div class="panel wcm-accept-run"><h3>${esc(run.run_id)} — 總判定 overall ${wcmAccBadge(run.overall)}</h3>
    <table><tr><th>項目</th><th>檢查 check</th><th>判定 verdict（標準 judge）</th><th>實際值 value</th><th>預期值 expected</th><th>差值 difference</th><th>備註 note</th></tr>${rows}</table>
    <p class="muted">來源 source：<code>${esc(run.source)}</code> sha256 <span class="hash">${esc(run.source_sha256)}</span> · 檔案時間 ${esc(run.source_mtime)}<br>
    驗收標準 criteria：<code>${esc(run.criteria || "—")}</code> sha256 <span class="hash">${esc(run.criteria_sha256 || "—")}</span><br>
    總判定規則 overall rule：${esc(run.overall_rule || "—")}</p></div>`;
}
// log 84 (2026-12-09): the initial render() call was missing since the 2026-12-07 rewrite (page stayed on 載入中… until a hashchange).
render();
