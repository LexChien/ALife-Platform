// World observer v2: Life (生老病死) and Plan check (企劃對照) tabs.
// Author: Grok Bot ALife Project - Andreeva, 2026-11-30 (Asia/Taipei).
// Data: /data/life/ written by tools/world_viewer/export_life_data.py from a real world.life run.
// Read-only; when a file is missing the panel says so and nothing is synthesised.
"use strict";
const L = { man: null, met: null, ind: null, fm: null, fr: {}, cur: 0, sel: null, playing: null, byId: null, kids: null };
const CAUSE_COL = { starvation: "#6f9be8", senescence: "#ffa94d", lysis: "#ff5c5c" };
const CAUSE_ZH = { starvation: "飢餓 starvation", senescence: "老化 senescence", lysis: "感染裂解 lysis" };
async function getBin(p, T) { const r = await fetch("data/" + p); if (!r.ok) throw new Error(p + " HTTP " + r.status); return new T(await r.arrayBuffer()); }
const hashParam = (k) => { const m = new RegExp("[#&]" + k + "=([^&]+)").exec(location.hash); return m ? decodeURIComponent(m[1]) : null; };
const simH = (t) => t * L.man.dt_s / 3600;

function jitter(id, k) { let h = (id * 2654435761 + k * 40503) >>> 0; h ^= h >>> 13; h = Math.imul(h, 1274126177) >>> 0; return (h % 1000) / 1000; }

function frameSlice(f) { const a = L.fm.off[f], b = L.fm.off[f + 1]; return [a, b]; }

function drawMap() {
  const cv = $("life-map"), g = cv.getContext("2d"), nx = L.fm.nx, ny = L.fm.ny, cs = cv.width / nx, f = L.cur;
  const layer = $("life-layer").value;
  g.fillStyle = "#0b0e13"; g.fillRect(0, 0, cv.width, cv.height);
  if (layer !== "none") {
    const F = layer === "S" ? L.fr.S : L.fr.V, mx = layer === "S" ? L.fm.S_max : L.fm.V_max, base = f * nx * ny;
    const img = g.createImageData(nx, ny);
    for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) {
      const v = F[base + i * ny + j], t = layer === "V" ? Math.log10(1 + v) / Math.log10(1 + mx) : v / mx;
      const c = cmap(t), p = (j * nx + i) * 4; img.data[p] = c[0] * 0.55; img.data[p + 1] = c[1] * 0.55; img.data[p + 2] = c[2] * 0.55; img.data[p + 3] = 255;
    }
    const tmp = document.createElement("canvas"); tmp.width = nx; tmp.height = ny; tmp.getContext("2d").putImageData(img, 0, 0);
    g.imageSmoothingEnabled = false; g.drawImage(tmp, 0, 0, cv.width, cv.height);
  }
  const tb = L.man.toxin_box; g.strokeStyle = "#ffd43b"; g.lineWidth = 1.5; g.strokeRect(tb[0] * cs, tb[2] * cs, (tb[1] - tb[0]) * cs, (tb[3] - tb[2]) * cs);
  const t = L.fm.t[f];
  L.man.commands.forEach((c) => { if (c.name === "supply_off" && t >= c.t && !L.man.commands.some((d) => d.name === "supply_on" && t >= d.t && d.t > c.t)) { const a = c.args; g.strokeStyle = "#6f9be8"; g.setLineDash([4, 4]); g.strokeRect(a.i0 * cs + 1, a.j0 * cs + 1, (a.i1 - a.i0) * cs - 2, (a.j1 - a.j0) * cs - 2); g.setLineDash([]); } });
  if ($("life-dots").checked) {
    const [a, b] = frameSlice(f), col = ["#d8f3dc", "#ff5c5c", "#ffa94d"];
    for (let k = a; k < b; k++) {
      const id = L.fr.id[k], x = (L.fr.x[k] + 0.1 + 0.8 * jitter(id, 1)) * cs, y = (L.fr.y[k] + 0.1 + 0.8 * jitter(id, 2)) * cs;
      g.fillStyle = col[L.fr.st[k]] || "#fff"; g.fillRect(x - 1, y - 1, 2, 2);
    }
    if (L.sel !== null) for (let k = a; k < b; k++) if (L.fr.id[k] === L.sel) {
      const x = (L.fr.x[k] + 0.1 + 0.8 * jitter(L.sel, 1)) * cs, y = (L.fr.y[k] + 0.1 + 0.8 * jitter(L.sel, 2)) * cs;
      g.strokeStyle = "#ffffff"; g.lineWidth = 2; g.beginPath(); g.arc(x, y, 7, 0, 2 * Math.PI); g.stroke();
    }
  }
  const [a, b] = frameSlice(f);
  let inf = 0; for (let k = a; k < b; k++) if (L.fr.st[k] === 1) inf++;
  $("life-tick").textContent = `frame ${f}/${L.fm.t.length - 1} · tick ${t} · 模擬時間 sim ${simH(t).toFixed(1)} h（第 ${(simH(t) / 24).toFixed(2)} 天 day）· 存活 alive ${b - a} · 感染中 infected ${inf}`;
  $("life-slider").value = f;
  drawCharts(); drawAge();
}

function drawCharts() {
  const m = L.met, cur = simH(L.fm.t[L.cur]);
  lineChart($("life-pop"), [{ x: m.sim_h, y: m.alive, color: "#d8f3dc", label: "存活 alive" }, { x: m.sim_h, y: m.infected, color: "#ff5c5c", label: "感染 infected" }], { cursorX: cur, xlabel: "h", y0: 0 });
  lineChart($("life-bd"), [{ x: m.sim_h, y: m.births, color: "#5fd38d", label: "出生 births" },
    ...Object.keys(CAUSE_COL).map((c) => ({ x: m.sim_h, y: m.deaths[c], color: CAUSE_COL[c], label: c }))], { cursorX: cur, xlabel: "h", y0: 0 });
  lineChart($("life-dmg"), [{ x: m.sim_h, y: m.mean_D, color: "#ffa94d", label: "平均損傷 mean D" }], { cursorX: cur, xlabel: "h", y0: 0 });
}

function drawCauses() {
  const cv = $("life-causes"), g = clear(cv), c = L.man.counts, tot = c.death_starvation + c.death_senescence + c.death_lysis;
  if (!tot) return noData(cv, "沒有死亡 / no deaths");
  let x = 10; const W = cv.width - 20;
  g.font = "12px sans-serif";
  Object.keys(CAUSE_COL).forEach((k, i) => {
    const n = c["death_" + k], w = n / tot * W; g.fillStyle = CAUSE_COL[k]; g.fillRect(x, 20, w, 30); x += w;
    g.fillText(`${CAUSE_ZH[k]}: ${n} (${(100 * n / tot).toFixed(1)}%)`, 10, 70 + i * 16);
  });
  g.fillStyle = "#8fa0b8"; g.fillText(`總死亡 total deaths ${tot} · 出生 births ${c.births}（含 64 創始 incl. founders）· 分裂 divisions ${c.divisions} · 感染 infections ${c.infections}`, 10, 13);
}

function drawAge() {
  const [a, b] = frameSlice(L.cur), t = L.fm.t[L.cur], ages = [];
  for (let k = a; k < b; k++) { const i = L.byId.get(L.fr.id[k]); if (i !== undefined) ages.push((t - L.ind.bt[i]) * L.man.dt_s / 3600); }
  if (!ages.length) return noData($("life-age"), "此刻無存活個體 / nobody alive at this frame");
  histogram($("life-age"), ages, { lo: 0, bins: 50 });
}

function pickAt(ev) {
  const cv = $("life-map"), r = cv.getBoundingClientRect(), sx = cv.width / r.width, px = (ev.clientX - r.left) * sx, py = (ev.clientY - r.top) * sx;
  const cs = cv.width / L.fm.nx, [a, b] = frameSlice(L.cur); let best = null, bd = 64;
  for (let k = a; k < b; k++) { const id = L.fr.id[k], x = (L.fr.x[k] + 0.1 + 0.8 * jitter(id, 1)) * cs, y = (L.fr.y[k] + 0.1 + 0.8 * jitter(id, 2)) * cs, d = (x - px) ** 2 + (y - py) ** 2; if (d < bd) { bd = d; best = id; } }
  return { best, i: Math.floor(px / cs), j: Math.floor(py / cs) };
}

function endText(i) {
  const e = L.ind.end[i];
  if (e === "alive") return "run 結束時仍存活 / alive at end of run";
  if (e === "division") return "分裂成兩個女兒 / divided into two daughters";
  return "死亡 / died: " + CAUSE_ZH[e];
}

function showInd(id) {
  const i = L.byId.get(id); const box = $("life-ind");
  if (i === undefined) { box.textContent = `id ${id}: ${NA}`; noData($("life-tl")); return; }
  L.sel = id; $("life-id").value = id;
  const I = L.ind, dt = L.man.dt_s, h = (t) => (t * dt / 3600).toFixed(2) + " h";
  const anc = []; let p = I.parent[i]; while (p >= 0 && anc.length < 200) { anc.push(p); const q = L.byId.get(p); p = q === undefined ? -1 : I.parent[q]; }
  const kids = L.kids.get(id) || [], sib = I.parent[i] >= 0 ? (L.kids.get(I.parent[i]) || []).filter((x) => x !== id) : [];
  const link = (x) => `<span class="idlink" data-id="${x}">${x}</span>`;
  const rows = [[h(I.bt[i]), `出生 born（${I.pole[i] === "founder" ? "創始 founder" : (I.pole[i] === "old" ? "舊極女兒 old-pole daughter" : "新極女兒 new-pole daughter")}），格 patch (${I.bx[i]},${I.by[i]})，質量 M=${fmt(I.Mb[i])}，損傷 D=${fmt(I.Db[i])}，第 ${I.gen[i]} 代 gen`]];
  if (I.it[i] >= 0) rows.push([h(I.it[i]), `感染 infected：潛伏期 latent ${fmt(I.latent_s[i] / 60, 3)} min，預計裂解量 burst ${I.burst[i]}`]);
  if (I.et[i] >= 0) rows.push([h(I.et[i]), `${endText(i)}；壽命 lifespan ${fmt((I.et[i] - I.bt[i]) * dt / 3600, 4)} h，M=${fmt(I.Me[i])}，D=${fmt(I.De[i])}` + (I.partition[i] !== null ? `，分裂比例 partition ${fmt(I.partition[i])}` : "") + (I.ex[i] >= 0 ? `，格 patch (${I.ex[i]},${I.ey[i]})` : "")]);
  else rows.push(["—", endText(i)]);
  box.innerHTML = `<b>個體 individual ${id}</b> · 攝取倍率 vmult ${fmt(I.vmult[i])}<table>${rows.map((r) => `<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join("")}</table>` +
    `<p>親代 parent: ${I.parent[i] >= 0 ? link(I.parent[i]) : "無（創始）/ none (founder)"} · 手足 sibling: ${sib.map(link).join(", ") || "—"} · 子代 children: ${kids.map(link).join(", ") || "—"}</p>` +
    `<p>祖先鏈 ancestors（近→遠，${anc.length} 代）: ${anc.slice(0, 40).map(link).join(" ← ")}${anc.length > 40 ? " …" : ""}</p>`;
  box.querySelectorAll(".idlink").forEach((e) => e.addEventListener("click", () => showInd(+e.dataset.id)));
  // timeline bar over the whole run, with the ancestor chain shaded
  const cv = $("life-tl"), g = clear(cv), T = L.man.steps, X = (t) => 10 + t / T * (cv.width - 20);
  g.fillStyle = "#2b3548"; g.fillRect(10, 30, cv.width - 20, 10);
  anc.forEach((a) => { const q = L.byId.get(a); if (q !== undefined) { g.fillStyle = "rgba(111,155,232,0.35)"; g.fillRect(X(I.bt[q]), 30, Math.max(1, X(I.et[q]) - X(I.bt[q])), 10); } });
  const end = I.et[i] >= 0 ? I.et[i] : T; g.fillStyle = "#d8f3dc"; g.fillRect(X(I.bt[i]), 26, Math.max(2, X(end) - X(I.bt[i])), 18);
  if (I.it[i] >= 0) { g.fillStyle = "#ff5c5c"; g.fillRect(X(I.it[i]) - 1, 22, 3, 26); }
  if (I.et[i] >= 0 && I.end[i] !== "division") { g.fillStyle = CAUSE_COL[I.end[i]]; g.fillRect(X(I.et[i]) - 2, 20, 4, 30); }
  g.fillStyle = "#8fa0b8"; g.font = "11px Menlo,monospace"; g.fillText("0 h", 10, 64); g.fillText(`${simH(T).toFixed(0)} h`, cv.width - 50, 64);
  g.fillText("藍＝祖先 ancestors · 白＝本個體 this one · 紅＝感染 infection · 色標＝死因 cause", 10, 14);
  drawMap();
}

async function loadLife() {
  try { L.man = await getJSON("life/life_manifest.json"); }
  catch (e) { $("life-banner").textContent = "生命層資料 / life data: " + NA + " (" + e.message + ")"; $("plan-head").textContent = NA; return; }
  const [met, ind, fm, gates, pc, cal] = await Promise.all(["metrics", "individuals", "frames_meta", "gates", "plan_check", "calibration"].map((n) => getJSON(`life/${n}.json`)));
  L.met = met; L.ind = ind; L.fm = fm;
  [L.fr.id, L.fr.x, L.fr.y, L.fr.st, L.fr.S, L.fr.V] = await Promise.all([getBin("life/frames_id.i32", Int32Array), getBin("life/frames_x.u8", Uint8Array), getBin("life/frames_y.u8", Uint8Array), getBin("life/frames_st.u8", Uint8Array), getF32("life/frames_S.f32"), getF32("life/frames_V.f32")]);
  L.byId = new Map(); ind.id.forEach((x, i) => L.byId.set(x, i));
  L.kids = new Map(); ind.parent.forEach((p, i) => { if (p >= 0) { if (!L.kids.has(p)) L.kids.set(p, []); L.kids.get(p).push(ind.id[i]); } });
  const m = L.man;
  $("life-banner").innerHTML = `生命層 v1（${esc(m.profile)}，seed ${m.seed}，${m.steps} ticks × ${m.dt_s} s = ${simH(m.steps).toFixed(0)} h）· run <span class="mono">${esc(m.run)}</span> · final hash <span class="mono">${esc(m.final_state_hash.slice(0, 16))}…</span> · ${esc(m.host)} 模擬耗時 wall ${m.wall_s} s · 企劃 <span class="mono">${esc(m.proposal)}</span><br>每個點是一個粗粒化細胞個體；底圖是格點養分場（W0 擴散核心）。/ Each dot is one coarse-grained cell; the background is the nutrient grid (W0 diffusion kernel).`;
  $("life-cmds").innerHTML = "<table>" + m.commands.map((c) => `<tr><td>${simH(c.t).toFixed(0)} h</td><td>${esc(c.name)}</td><td>${esc(JSON.stringify(c.args))}</td></tr>`).join("") + `<tr><td>0 h →</td><td>toxin_box</td><td>${esc(JSON.stringify(m.toxin_box))}（固定 fixed）</td></tr></table>`;
  const sl = $("life-slider"); sl.max = fm.t.length - 1; sl.addEventListener("input", () => { L.cur = +sl.value; drawMap(); });
  $("life-prev").onclick = () => { L.cur = Math.max(0, L.cur - 1); drawMap(); };
  $("life-next").onclick = () => { L.cur = Math.min(fm.t.length - 1, L.cur + 1); drawMap(); };
  $("life-play").onclick = () => {
    if (L.playing) { clearInterval(L.playing); L.playing = null; $("life-play").textContent = "▶ 播放 Play"; return; }
    $("life-play").textContent = "⏸ 暫停 Pause";
    L.playing = setInterval(() => { L.cur = (L.cur + 1) % fm.t.length; drawMap(); }, 1000 / +$("life-speed").value);
  };
  $("life-layer").onchange = drawMap; $("life-dots").onchange = drawMap;
  $("life-map").addEventListener("click", (ev) => { const r = pickAt(ev); if (r.best !== null) showInd(r.best); });
  $("life-map").addEventListener("mousemove", (ev) => { const r = pickAt(ev), base = L.cur * fm.nx * fm.ny + r.i * fm.ny + r.j; if (r.i >= 0 && r.i < fm.nx && r.j >= 0 && r.j < fm.ny) $("life-hover").textContent = `patch (${r.i},${r.j}) S=${fmt(L.fr.S[base])} V=${fmt(L.fr.V[base])}` + (r.best !== null ? ` · 最近個體 nearest id ${r.best}` : ""); });
  $("life-go").onclick = () => showInd(+$("life-id").value);
  $("life-rand").onclick = () => { const [a, b] = frameSlice(L.cur); if (b > a) showInd(L.fr.id[a + Math.floor(Math.random() * (b - a))]); };
  drawCauses();
  const fh = hashParam("frame"); L.cur = fh !== null ? Math.max(0, Math.min(fm.t.length - 1, +fh)) : 0;
  const idh = hashParam("id");
  if (idh !== null) showInd(+idh); else drawMap();
  renderPlan(gates, pc, cal);
  window.__lifeReady = true;
}

function vclass(v) { v = String(v); return v.startsWith("match") ? "v-match" : v.startsWith("deviate") ? "v-deviate" : v.startsWith("assumed") ? "v-assumed" : v.startsWith("reference") ? "v-ref" : "v-na"; }
function renderPlan(gates, pc, cal) {
  const G = gates.gates;
  $("plan-head").innerHTML = `run ${esc(L.man.run)} · gates generated ${esc(gates.generated)} · 校準 calibration: ${cal.n_divisions} divisions, median ${cal.doubling_median_s} s, CV ${fmt(cal.doubling_cv)} · 判定統計 verdicts: ` +
    Object.entries(pc.reduce((a, r) => { const k = String(r.verdict).split(" ")[0]; a[k] = (a[k] || 0) + 1; return a; }, {})).map(([k, n]) => `<span class="${vclass(k)}">${esc(k)} ${n}</span>`).join(" · ");
  $("plan-gates").innerHTML = "<table><tr><th>gate</th><th>條件 criterion</th><th>量測 measured</th><th>判定 status</th></tr>" + Object.entries(G).map(([k, g]) =>
    `<tr><td>${k}</td><td>${esc(g.criterion)}</td><td class="mono">${esc(JSON.stringify(g.measured))}</td><td class="${String(g.status).startsWith("PASS") ? "pass" : (String(g.status).startsWith("FAIL") ? "fail" : "na")}">${esc(g.status)}</td></tr>`).join("") + "</table>";
  const draw = () => {
    const f = $("plan-filter").value;
    const rows = pc.filter((r) => !f || String(r.verdict).startsWith(f));
    $("plan-table").innerHTML = "<table><tr><th>ID</th><th>規則 rule</th><th>參數 value</th><th>類型 type</th><th>出處 source</th><th>企劃目標 plan target</th><th>實驗參考 experimental ref</th><th>模擬量測 sim measured</th><th>判定 verdict</th></tr>" +
      rows.map((r) => `<tr><td>${esc(r.rule)}</td><td>${esc(r.name)}</td><td class="mono">${esc(typeof r.value === "number" ? fmt(r.value) : JSON.stringify(r.value))}</td><td>${esc(r.type)}</td><td>${esc(r.source)}</td><td>${esc(r.plan_target)}</td><td>${esc(r.experimental_ref)}</td><td>${esc(r.sim_measured)}</td><td class="${vclass(r.verdict)}">${esc(r.verdict)}${r.note ? `<br><span class="na">${esc(r.note)}</span>` : ""}</td></tr>`).join("") + "</table>";
  };
  $("plan-filter").onchange = draw; draw();
}
loadLife().catch((e) => { $("life-banner").textContent = "生命層載入錯誤 / life load error: " + e.message; console.error(e); });
