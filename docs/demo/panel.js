// The Interlock panel: an access request drawn as a railway route that the graph either sets or locks.
// Every number on it comes from Relate: the Python server (eidetic ui) or relate-wasm in this tab (the Pages build).
const $ = (id) => document.getElementById(id);
const NS = "http://www.w3.org/2000/svg";
function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null && v !== false) k === "text" ? (n.textContent = v) : k.startsWith("on") ? n.addEventListener(k.slice(2), v) : n.setAttribute(k, v === true ? "" : v);
  n.append(...kids.flat().filter((k) => k != null && k !== false));
  return n;
}
function sv(tag, attrs = {}, ...kids) {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null && v !== false) k === "text" ? (n.textContent = v) : k.startsWith("on") ? n.addEventListener(k.slice(2), v) : n.setAttribute(k, v);
  n.append(...kids.flat().filter((k) => k != null && k !== false));
  return n;
}
const fill = (node, ...kids) => node.replaceChildren(...kids.flat(Infinity).filter((k) => k != null && k !== false));
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const day = (iso) => iso ? `${+iso.slice(8, 10)} ${MONTHS[+iso.slice(5, 7) - 1]} ${iso.slice(0, 4)}` : "";
const money = (n) => "$" + Math.round(n).toLocaleString("en-US");
const addDays = (iso, n) => { const d = new Date(iso + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const dnum = (iso) => Date.parse(iso + "T00:00:00Z") / 864e5;
const clip = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);
const clipMid = (s, n) => (s.length > n ? s.slice(0, Math.ceil(n * 0.4)) + "…" + s.slice(s.length - Math.floor(n * 0.6) + 1) : s);  // long IAM names differ at the end
const fmtMs = (ms) => (ms == null ? "–" : ms < 10 ? `${ms.toFixed(2)} ms` : `${Math.round(ms)} ms`);
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

// ---- state, kept in the address so every view can be linked to (the tour, JUDGES.md and the video recorder use it)
const url = new URLSearchParams(location.search);
const S = {
  world: url.get("world") || "harbourline", ticket: url.get("ticket"), asOf: url.get("as_of"), step: url.get("step"),
  tab: url.get("tab"), info: null, worlds: [], inbox: [], check: null, view: null, taint: [], timeline: null,
  proof: null, pulled: null, explain: null, decided: null, cover: null, scan: null,
};
window.eideticState = S;  // read by video/record.mjs to find dates on the strip
function remember() {
  const q = new URLSearchParams();
  if (S.world !== "harbourline") q.set("world", S.world);
  if (S.ticket) q.set("ticket", S.ticket);
  if (S.asOf && S.asOf !== S.today) q.set("as_of", S.asOf);
  if (S.tab) q.set("tab", S.tab);
  if (S.step) q.set("step", S.step);
  history.replaceState(null, "", "?" + q.toString());
}

let local = null;  // an org dropped into this tab: its own relate-wasm database
async function api(path, body) {
  const engine = local ?? window.EIDETIC_API;
  if (engine) {  // the Pages build, or a dropped-in org: Relate runs in this tab (api.js)
    await new Promise(requestAnimationFrame);
    return (await engine)(path, body);
  }
  const sep = path.includes("?") ? "&" : "?";
  const res = await fetch(body ? path : path + (S.world !== "harbourline" ? `${sep}world=${S.world}` : ""),
    body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ world: S.world, ...body }) } : {});
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}
const q = (o) => Object.entries(o).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");

// ---- boot
async function boot() {
  try {
    [S.info, S.worlds] = await Promise.all([api("/api/info"), api("/api/worlds")]);
  } catch (e) {
    $("loading").textContent = "Could not load: " + e.message;
    return;
  }
  const w = S.info.world;
  S.world = w.name; S.today = w.as_of; S.asOf ||= w.as_of;
  document.title = `Eidetic · ${w.title}`;
  fill($("world"), ...S.worlds.map((x) => el("option", { value: x.name, selected: x.name === w.name, text: `${x.title}${x.invented ? " · invented" : x.invented === false ? " · real, public" : ""}` })),
    ...(local ? [el("option", { value: w.name, selected: true, text: w.title + " · dropped in" })] : []));
  $("date").value = S.asOf;
  await Promise.all([loadInbox(), loadTimeline()]);
  $("loading").classList.add("gone");
  const first = S.inbox.find((r) => r.ticket === S.ticket) ?? S.inbox.find((r) => r.risks.length && !r.decision) ?? S.inbox[0];
  if (first) await select(first.ticket, { animate: !S.step });
  else showEmpty("No requests are waiting in this world. Open the line survey, or drop your own org's CSVs here.");
  if (S.tab) openTab(S.tab);
  if (S.step != null) tour(+S.step);
}

async function loadInbox() {
  S.inbox = (await api(`/api/inbox?${q({ as_of: S.asOf })}`)).requests;
  fill($("describer"), ...S.inbox.map((r) => {
    const lamp = r.decision ? "done" : r.severity === "high" ? "red" : r.risks.length ? "amber" : "clear";
    const state = r.decision ? r.decision.outcome : r.risks.length ? `${r.risks.length} lock${r.risks.length > 1 ? "s" : ""}` : "clear";
    return el("button", { class: "berth", role: "tab", "data-ticket": r.ticket, "aria-current": String(r.ticket === S.ticket),
      title: `${r.person.name} asks for ${r.role.name}: ${state}`, onclick: () => select(r.ticket, { animate: true }) },
      el("i", { class: lamp }), r.ticket);
  }));
}

async function loadTimeline() {
  [S.timeline, S.taint] = await Promise.all([api("/api/timeline"), api(`/api/taint?${q({ as_of: S.asOf })}`)]);
}

// ---- a request: check it, then draw it
async function select(ticket, { animate = false } = {}) {
  S.ticket = ticket; S.view = null; S.pulled = null; S.proof = null; S.cover = null;
  for (const b of document.querySelectorAll(".berth")) b.setAttribute("aria-current", String(b.dataset.ticket === ticket));
  document.querySelector(`.berth[data-ticket="${ticket}"]`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
  remember();
  await refresh({ animate });
}

const current = () => S.inbox.find((r) => r.ticket === S.ticket);
async function refresh({ animate = false } = {}) {
  const r = current();
  if (!r) return;
  const person = S.view?.person ?? r.person, role = S.view?.role ?? r.role;
  S.check = await api(`/api/check?${q({ person: person.id, role: role.id, as_of: S.asOf })}`);
  renderTicket();
  drawTracks(layout(S.check), { animate });
  renderActions();
  renderReadout();
  drawGraph();
  if ($("drawer").classList.contains("open")) openTab(S.tab, { quiet: true });
  explain(person, role);
}

async function explain(person, role) {
  try {
    S.explain = await api(`/api/explain?${q({ person: person.id, role: role.id, as_of: S.asOf })}`);
  } catch { S.explain = null; }
  hud();
}

function hud(extra) {
  const i = S.info, p = S.explain, w = i.world;
  const hits = p ? p.steps.reduce((a, s) => a + (s.db_hits || 0), 0) : null;
  fill($("hud"), 
    el("span", {}, el("b", { text: i.relate }), ` · ${i.runtime === "browser" ? "in this tab" : "in-process"}`),
    p && el("span", { title: "Relate's own PROFILE of the check, median of 5 runs" }, "check ", el("b", { text: fmtMs(p.median_ms) }), ` · ${hits} db hits · ${p.steps.length} steps`),
    p && el("span", {}, el("b", { text: (p.nodes + p.rels).toLocaleString("en-US") }), " records"),
    extra && el("span", {}, extra),
    el("span", { class: "faint", text: w.invented ? `${w.title} is invented` : w.invented === false ? `Real, public data: ${clip(w.source, 60)}` : (w.source || "") }),
    i.runtime === "browser" && el("span", { class: "faint", text: "Decisions last until you reload" }));
}

function renderTicket() {
  const r = current(), c = S.check, preview = S.view;
  const stamps = [];
  if (c.holds_role) stamps.push(el("span", { class: "stamp plain", text: "Already holds this role" }));
  if (c.risks.length) stamps.push(el("span", { class: "stamp red", text: `Locked · ${c.risks.map((x) => x.risk).join(" · ")}` }));
  else stamps.push(el("span", { class: "stamp green", text: preview ? "Safe route · no lock" : "Clear · no lock" }));
  if (taintedIn(c).size) stamps.push(el("span", { class: "stamp red", text: "Precedent tainted" }));
  const decision = S.decided?.ticket === r.ticket ? S.decided.decision : r.decision;
  if (decision && !preview) stamps.push(el("span", { class: "stamp plain", text: `Signed · ${decision.outcome}` }));
  fill($("ticket"), 
    el("span", { class: "id", text: preview ? "PREVIEW" : r.ticket }),
    el("div", {},
      el("div", { class: "ask" }, el("b", { text: c.person.name }), el("span", { class: "dim", text: ` ${c.person.title}, ${c.person.dept}` }), "  asks for  ", el("b", { text: c.role.name }), el("span", { class: "dim", text: `  ${c.role.system}` })),
      el("div", { class: "why", text: preview ? `Safe cover for ${r.person.name}'s request (${r.ticket}): granted inside a rolled-back transaction, no new lock.` : `“${r.justification}” · requested ${day(r.requested)}${c.owner ? ` · role owner ${c.owner.name}` : ""}` })),
    el("div", { id: "stamps" }, stamps, preview && el("button", { class: "small", onclick: () => { S.view = null; refresh({ animate: true }); }, text: "Back to the request" })));
}

function showEmpty(text) {
  fill($("tracks"), );
  $("stage").querySelector(".empty")?.remove();
  $("stage").append(el("div", { class: "empty", text }));
}

// ---- the track layout: person on the left, each route its own lane, permissions in one column, locks at the right
function tracksOf(check) {
  const out = [];
  const person = check.person, role = check.role;
  for (const k of check.risks) {
    for (const r of k.routes) out.push({ kind: "held", risk: k.risk, ids: r.ids, names: r.route, decision: r.decision });
    for (const g of k.would_gain) out.push({ kind: "ask", risk: k.risk, ids: [person.id, role.id, g], names: [person.name, role.name, g] });
  }
  if (!check.risks.length) out.push({ kind: "ask", risk: null, ids: [person.id, role.id], names: [person.name, role.name] });
  return out;
}

function layout(check, size = $("stage").getBoundingClientRect()) {
  const zoom = Math.max(1, size.width / 1280);  // lay out at 1280 wide at most: a bigger stage scales the drawing up, not out
  const W = Math.max(size.width / zoom, 640), H = Math.max(size.height / zoom, 260);
  const tracks = tracksOf(check);
  const risks = [...new Set(tracks.map((t) => t.risk))];
  // lanes: grouped by risk, held routes before the request, routes that share a start kept together
  tracks.sort((a, b) => risks.indexOf(a.risk) - risks.indexOf(b.risk) || (a.kind === "ask") - (b.kind === "ask") || a.ids.join(">").localeCompare(b.ids.join(">")));
  const top = 70, bottom = 74, gaps = risks.length - 1;
  const lane = Math.min(72, (H - top - bottom) / Math.max(1, tracks.length - 1 + gaps * 0.6));
  let y = top + Math.max(0, (H - top - bottom - lane * (tracks.length - 1 + gaps * 0.6)) / 2), prev = null;
  for (const t of tracks) { if (prev != null && t.risk !== prev) y += lane * 0.6; t.y = y; y += lane; prev = t.risk; }
  const right = Math.min(W - 230, W * 0.8), x0 = 70, xP = right - 120, xL = right;
  const mids = Math.max(1, ...tracks.map((t) => t.ids.length - (t.risk ? 2 : 1)));
  const step = (xP - x0) / (mids + (tracks.some((t) => t.risk) ? 1 : 0.6));
  const nodes = new Map(), segs = new Map(), locks = new Map();
  const yPerson = tracks.reduce((a, t) => a + t.y, 0) / tracks.length;
  const node = (key, n) => (nodes.has(key) ? nodes.get(key) : (nodes.set(key, n), n));
  const permissions = check.permissions || {};
  for (const t of tracks) {
    const pts = t.ids.map((id, i) => {
      const last = i === t.ids.length - 1 && t.risk;
      if (i === 0) return node("P:" + id, { id, name: t.names[0], kind: "person", x: x0, y: yPerson });
      if (last) return node(`G:${t.risk}:${id}`, { id, name: permissions[id]?.name ?? id, code: id, kind: "permission", x: xP, y: t.y, risk: t.risk });
      const kind = i === t.ids.length - (t.risk ? 2 : 1) ? "role" : "team";
      return node("N:" + t.ids.slice(0, i + 1).join(">"), { id, name: t.names[i], kind, x: x0 + step * i, y: t.y, asked: t.kind === "ask" && kind === "role" });
    });
    for (let i = 1; i < pts.length; i++) {
      const key = pts[i - 1].x + "," + pts[i - 1].y + ">" + pts[i].x + "," + pts[i].y;
      const s = segs.get(key) ?? { a: pts[i - 1], b: pts[i], kinds: new Set(), risks: new Set(), order: segs.size };
      s.kinds.add(t.kind); s.risks.add(t.risk); segs.set(key, s);
    }
    if (t.risk) {
      const lock = locks.get(t.risk) ?? { risk: t.risk, x: xL, ys: [], from: [] };
      lock.ys.push(t.y); lock.from.push(pts[pts.length - 1]); locks.set(t.risk, lock);
    }
  }
  for (const l of locks.values()) {
    l.y = l.ys.reduce((a, b) => a + b, 0) / l.ys.length;
    const k = check.risks.find((x) => x.risk === l.risk);
    Object.assign(l, { name: k.name, why: k.why, severity: k.severity, toxic: k.toxic_role, exists: k.already_exists });
  }
  return { W, H, lane, check, tracks, nodes: [...nodes.values()], segs: [...segs.values()], locks: [...locks.values()], step };
}

// 45° and 90° only, like a signal-box diagram: run level, cross over at 45°, run level into the next node
function railPath(a, b) {
  const dy = b.y - a.y, dx = b.x - a.x;
  if (Math.abs(dy) < 0.5) return `M${a.x},${a.y} H${b.x}`;
  const run = Math.min(Math.abs(dy), dx * 0.8), lead = (dx - run) / 2;
  return `M${a.x},${a.y} H${a.x + lead} L${a.x + lead + run},${b.y} H${b.x}`;
}

function drawTracks(L, { animate = false } = {}) {
  S.layout = L; S.layoutCheck = L.check;
  $("stage").querySelector(".empty")?.remove();
  const svg = $("tracks");
  svg.setAttribute("viewBox", `0 0 ${L.W} ${L.H}`);
  const cut = S.pulled, after = S.proof?.after?.risks;
  const isCut = (s) => cut && ((s.a.id === cut.key[1] && s.b.id === cut.key[2]));
  const g = [];
  const paths = [];
  for (const s of L.segs.sort((a, b) => (a.kinds.has("ask") - b.kinds.has("ask")) || a.order - b.order)) {
    const cls = isCut(s) ? "cut" : s.kinds.has("ask") ? "ask" : "held";
    const p = sv("path", { class: `seg ${cls}`, d: railPath(s.a, s.b), "data-from": s.a.id, "data-to": s.b.id });
    g.push(p); paths.push(p);
  }
  const leads = [];
  for (const l of L.locks) for (const f of l.from) {
    const p = sv("path", { class: "seg " + (L.tracks.some((t) => t.kind === "ask" && t.risk === l.risk && t.ids.at(-1) === f.id) ? "ask" : "held"), d: railPath(f, l) });
    g.push(p); leads.push(p);
  }
  // nodes and labels
  for (const n of L.nodes) {
    const label = clipMid(n.name, n.kind === "permission" ? 26 : 24);
    if (n.kind === "person") {
      g.push(sv("circle", { class: "btn", cx: n.x, cy: n.y, r: 11, stroke: "var(--engrave)" }), sv("circle", { cx: n.x, cy: n.y, r: 4, fill: "var(--engrave)" }),
        sv("text", { x: Math.max(8, n.x - 12), y: n.y - 20, "font-size": 13, "font-weight": 700, text: label }, sv("title", { text: n.name })),
        sv("text", { class: "kind", x: Math.max(8, n.x - 12), y: n.y + 26, text: "ENTRANCE" }));
    } else if (n.asked) {
      g.push(sv("circle", { class: "btn", cx: n.x, cy: n.y, r: 11, stroke: "var(--amber)" }), sv("circle", { cx: n.x, cy: n.y, r: 4, fill: "var(--amber)" }),
        sv("text", { x: n.x, y: n.y - 19, "text-anchor": "middle", "font-size": 12.5, "font-weight": 700, fill: "var(--amber)", style: "fill:var(--amber)", text: label }, sv("title", { text: n.name })),
        sv("text", { class: "kind", x: n.x, y: n.y + 25, "text-anchor": "middle", text: "EXIT · REQUESTED ROLE" }));
    } else {
      // permission labels end at the node, so they stay clear of the 45° spur into the lock on their right
      const at = n.kind === "permission" ? { x: n.x + 6, "text-anchor": "end" } : { x: n.x, "text-anchor": "middle" };
      g.push(sv("rect", { class: "node", x: n.x - 5, y: n.y - 7, width: 10, height: 14 }),
        sv("text", { ...at, y: n.y - 15, "font-size": 12, text: label }, sv("title", { text: n.code ? `${n.code}: ${n.name}` : n.name })),
        sv("text", { class: "kind", ...at, y: n.y + 22, text: n.kind === "permission" ? (n.code !== n.name ? n.code : "PERMISSION").toUpperCase().slice(0, 28) : n.kind.toUpperCase() }));
    }
  }
  // locks: a red diamond where two routes meet; green once a pulled lever is proved to clear it
  const lockEls = [];
  for (const l of L.locks) {
    const proved = after && !after.includes(l.risk), still = after && after.includes(l.risk);
    const colour = proved ? "var(--green)" : "var(--red)";
    const word = proved ? "PROVED CLEAR" : l.exists ? "ALREADY BOTH" : "LOCKED";
    const lg = sv("g", { class: "lock", "data-risk": l.risk },
      sv("rect", { x: l.x - 13, y: l.y - 13, width: 26, height: 26, transform: `rotate(45 ${l.x} ${l.y})`, fill: colour }),
      sv("text", { x: l.x + 26, y: l.y - 6, "font-size": 12, "font-weight": 700, style: `fill:${colour}`, text: `${word} · ${l.risk}` }),
      sv("text", { x: l.x + 26, y: l.y + 10, "font-size": 12, text: clip(l.name, 30) }),
      sv("text", { class: "kind", x: l.x + 26, y: l.y + 24, text: still ? "STILL LOCKED AFTER THE CUT" : l.toxic ? "THE ROLE HOLDS BOTH HALVES" : (l.severity || "").toUpperCase() + " · FORBIDDEN PAIR" }),
      sv("title", { text: `${l.risk} ${l.name}: ${l.why}` }));
    g.push(lg); lockEls.push(lg);
  }
  if (!L.locks.length) {
    const end = L.nodes.find((n) => n.asked);
    if (end) g.push(sv("circle", { cx: end.x + 60, cy: end.y, r: 9, fill: "var(--green)" }),
      sv("text", { x: end.x + 76, y: end.y + 4, "font-size": 12, "font-weight": 700, style: "fill:var(--green)", text: S.view ? "SAFE ROUTE · NO LOCK" : "CLEAR · NO FORBIDDEN PAIR" }));
  }
  // levers: one on each link a proved fix would cut
  const fixes = L.check.risks.flatMap((k) => k.fixes.map((f) => ({ ...f, risk: k.risk })));
  const placed = new Set();
  for (const f of fixes) {
    const [kind, a, b] = f.key;
    const s = L.segs.find((x) => x.a.id === a && x.b.id === b);
    const id = f.key.join("|");
    if (!s || placed.has(id)) continue;
    placed.add(id);
    const dy = Math.abs(s.b.y - s.a.y), dx = s.b.x - s.a.x, run = Math.min(dy, dx * 0.8);
    const start = dy < 0.5 ? s.a.x : s.a.x + (dx - run) / 2 + run;  // where the track runs level into b
    const mx = (start + s.b.x) / 2, my = s.b.y + 10 + Math.min(20, L.lane * 0.3);  // below the track, midway between nodes, clear of the next lane
    const pulled = S.pulled && S.pulled.key.join("|") === id;
    const lever = sv("g", { class: "lever" + (pulled ? " pulled" : ""), tabindex: 0, role: "button", "data-lever": id,
      "aria-label": `Pull lever: ${f.change}. ${f.effect}`, transform: `translate(${mx},${my - 30})`,
      onclick: () => pull(f), onkeydown: (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), pull(f)) },
      sv("rect", { class: "body", x: -9, y: -9, width: 18, height: 18 }),
      sv("line", { x1: 0, y1: 4, x2: pulled ? 7 : -7, y2: -8 }),
      sv("title", { text: `${f.change}\n${f.effect}\nProved in a rolled-back transaction: ${f.removes ? `removes ${f.risk}` : `does not clear ${f.risk} alone`}` }));
    g.push(lever);
  }
  fill(svg, ...g);
  if (animate && !reduced) {
    let t = 0;
    for (const p of [...paths, ...leads]) {
      const len = p.getTotalLength();
      p.style.strokeDasharray = `${len}`; p.style.strokeDashoffset = `${len}`;
      p.getBoundingClientRect();
      p.style.transition = `stroke-dashoffset 260ms linear ${t}ms`;
      p.style.strokeDashoffset = "0";
      t += 110;
      p.addEventListener("transitionend", () => { p.style.strokeDasharray = ""; p.style.transition = ""; }, { once: true });
    }
    for (const l of lockEls) { l.style.opacity = 0; l.style.transition = `opacity 120ms ${t + 80}ms`; l.getBoundingClientRect(); l.style.opacity = 1; }
  }
}
// redraw whenever the stage changes size (the drawer opening, the window): the layout is in real pixels
let lastSize = "";
new ResizeObserver(([e]) => {
  const size = `${Math.round(e.contentRect.width)}x${Math.round(e.contentRect.height)}`;
  if (size !== lastSize && S.layout) { lastSize = size; drawTracks(layout(S.layoutCheck ?? S.check)); }
}).observe($("stage"));

// ---- levers: the cut runs inside a Relate transaction that is always rolled back
async function pull(fix) {
  const r = current(), c = S.check;
  if (S.pulled && S.pulled.key.join("|") === fix.key.join("|")) { S.pulled = null; S.proof = null; drawTracks(S.layout); renderReadout(); return; }
  S.pulled = fix;
  S.proof = await api("/api/whatif", { person: c.person.id, role: c.role.id, as_of: S.asOf, cuts: [fix.key] });
  S.proof.fix = fix;
  drawTracks(layout(c));
  renderReadout();
  hud(`what-if ${fmtMs(S.proof.ms)} · rolled back`);
}

function renderReadout() {
  const p = S.proof, box = [];
  if (p) {
    const cleared = p.before.risks.filter((x) => !p.after.risks.includes(x));
    const lost = p.lost.reduce((a, x) => a + 1, 0);
    box.push(el("div", { class: "proof " + (p.after.risks.length ? "red" : "green") },
      el("b", { text: p.after.risks.length ? `STILL LOCKED: ${p.after.risks.join(", ")}` : `PROVED: THE CUT CLEARS ${cleared.join(", ")}` }),
      el("button", { onclick: () => pull(p.fix), text: "Reset lever" }),
      el("div", { text: `${p.fix.change}. ${lost} ${lost === 1 ? "person loses" : "people lose"} access: ${p.lost.slice(0, 4).map((x) => `${x.name} (${x.roles.join(", ") || x.perms.join(", ")})`).join("; ")}${lost > 4 ? ` and ${lost - 4} more` : ""}.` }),
      el("div", { class: "dim", text: `Company-wide conflicts ${p.before.conflicts} → ${p.after.conflicts}. Run in a Relate transaction in ${fmtMs(p.ms)}, then ${p.rolled_back ? "rolled back: nothing was saved" : "NOT rolled back"}.` })));
  } else if (S.check?.risks.some((k) => k.fixes.length)) {
    box.push(el("div", { class: "proof dim" }, "Pull a lever on any link to rehearse cutting it. Relate makes the change in a transaction, re-runs the check, and rolls back."));
  }
  fill($("readout"), ...box);
}

function renderActions() {
  const r = current(), c = S.check, decided = (S.decided?.ticket === r.ticket ? S.decided.decision : r.decision);
  fill($("actions"), 
    !S.view && c.risks.length ? el("button", { class: "act green", "data-act": "cover", onclick: () => openTab("cover") }, el("i"), "Offer a safe route") : null,
    !S.view ? el("button", { class: "act", "data-act": "sign", onclick: () => openTab("sign"), disabled: !!decided }, el("i"), decided ? `Signed: ${decided.outcome}` : "Sign the register") : null,
    !S.view ? el("button", { class: "act", "data-act": "paper", onclick: () => exportPaper("md") }, el("i"), "Working paper ↓") : null);
}

// ---- tainted precedents: decisions whose grantee later paid a supplier they set up, and every decision citing them
function taintMap() {
  const m = new Map();
  for (const t of S.taint) {
    m.set(t.source, { source: true, t });
    for (const chain of t.chains) for (const d of chain) if (!m.has(d)) m.set(d, { source: false, t, via: chain });
  }
  return m;
}
function taintedIn(check) {
  const m = taintMap(), out = new Set();
  for (const k of check?.risks ?? []) for (const p of k.precedents) if (m.has(p.decision)) out.add(p.decision);
  return out;
}

// ---- the drawer: register, safe cover, line survey, sign
const TITLES = { register: "TRAIN REGISTER · PAST DECISIONS", cover: "SAFE COVER · WHO CAN TAKE IT", survey: "LINE SURVEY · WHOLE COMPANY", sign: "SIGN THE REGISTER", import: "DROPPED-IN ORG" };
async function openTab(tab, { quiet = false } = {}) {
  if (tab === "console") return toggleConsole(true);
  if (tab === "tour") return tour(0);
  if (!TITLES[tab]) return;
  S.tab = tab; remember();
  for (const b of document.querySelectorAll(".tabs button")) b.setAttribute("aria-pressed", String(b.dataset.tab === tab));
  $("drawer").classList.add("open");
  $("drawerTitle").textContent = TITLES[tab];
  const body = $("drawerBody");
  if (!quiet) fill(body, el("p", { class: "note", text: "Asking Relate…" }));
  const view = await ({ register, cover, survey, sign, import: () => body.lastChild })[tab]();
  if (S.tab === tab && view) fill(body, ...[view].flat());
  if (tab === "register") requestAnimationFrame(drawThread);  // and again whenever the drawer settles (see the observer)
}
function closeDrawer() {
  S.tab = null; remember();
  $("drawer").classList.remove("open");
  for (const b of document.querySelectorAll(".tabs button")) b.setAttribute("aria-pressed", "false");
}
$("drawerClose").onclick = closeDrawer;
for (const b of document.querySelectorAll(".tabs button")) b.onclick = () => (b.getAttribute("aria-pressed") === "true" && b.dataset.tab !== "tour" ? (b.dataset.tab === "console" ? toggleConsole(false) : closeDrawer()) : openTab(b.dataset.tab));

function decisionsFor(check) {
  // the check's precedents, plus every decision in a tainted chain that touches them
  const m = taintMap(), byId = new Map();
  for (const k of check.risks) for (const p of k.precedents) byId.set(p.decision, { ...p, risk: k.risk });
  const known = new Map((S.timeline?.decisions ?? []).map((d) => [d.id, d]));
  for (const id of [...byId.keys()]) {
    const t = m.get(id);
    if (!t) continue;
    for (const chain of t.t.chains) if (chain.includes(id) || chain.some((x) => byId.has(x))) for (const d of chain) if (!byId.has(d) && known.has(d)) {
      const k = known.get(d);
      byId.set(d, { decision: d, outcome: k.outcome, decided_at: k.decided_at, expires: k.expires, person: k.person, role: k.role, cites: k.cites, reason: null, approver: null });
    }
  }
  return [...byId.values()].sort((a, b) => b.decided_at.localeCompare(a.decided_at));
}

function register() {
  const c = S.check, m = taintMap();
  const list = c ? decisionsFor(c) : [];
  const search = el("form", { class: "search", onsubmit: async (e) => {
    e.preventDefault();
    const text = e.target.q.value.trim(); if (!text) return;
    const hits = await api(`/api/search?${q({ q: text })}`).catch((err) => [{ error: err.message }]);
    fill($("hits"), ...(hits.length ? hits.map((h) => h.error ? el("li", { class: "err", text: h.error }) : el("li", {},
      el("span", { class: "score", text: `score ${h.score.toFixed(2)}` }), el("b", { text: h.decision }), ` ${h.outcome} · ${day(h.decided_at)} · ${h.person} → ${h.role}`,
      el("div", { class: "dim", text: h.reason }), h.relies_on?.length ? el("div", { class: "mono faint", text: `relies on ${h.relies_on.join(", ")}${h.relies_on.some((x) => m.has(x)) ? " · TAINTED" : ""}` }) : null)) : [el("li", { class: "dim", text: "No decision mentions that." })]));
  } }, el("input", { name: "q", placeholder: "Search reasons: cover during leave…", "aria-label": "Search past decisions" }), el("button", { text: "Search" }));
  const entries = list.map((p) => {
    const t = m.get(p.decision);
    return el("div", { class: "entry" + (t ? " tainted" : ""), "data-decision": p.decision, "data-cites": (p.cites || []).join(",") },
      el("span", { class: "dot" }),
      el("div", { class: "hdr" }, el("b", { text: p.decision }), el("span", { text: day(p.decided_at) }), el("span", { text: p.outcome.toUpperCase() }),
        p.expires && el("span", { text: `until ${day(p.expires)}` }), p.still_active && el("span", { text: "ACTIVE" })),
      el("div", { class: "hand", text: p.reason ? `“${p.reason}”` : `${p.person} · ${p.role}` }),
      p.conditions && el("div", { class: "cond", text: `on condition: ${p.conditions}` }),
      p.approver && el("div", { class: "sig", text: `— ${p.approver}, for ${p.person} (${p.role})` }),
      t?.source && el("div", { class: "taint", text: `WENT WRONG: while it was in force, ${t.t.name} paid ${money(t.t.total)} to ${t.t.vendor}, a supplier ${t.t.name} set up. ${t.t.payments} payments, the largest ${money(t.t.largest)}.` }),
      t && !t.source && el("div", { class: "taint", text: `TAINTED: relies on ${t.via.slice(t.via.indexOf(p.decision) + 1).join(" → ")} through CITES` }),
      p.cites?.length ? el("div", { class: "cite", text: `relied on ${p.cites.join(", ")}` }) : null);
  });
  return [el("p", { class: "note", text: "Past decisions on the same forbidden pair, newest first. A red thread follows CITES from a decision that went wrong to every decision that relied on it." }),
    search, el("ul", { class: "hits", id: "hits" }),
    entries.length ? entries : el("p", { class: "dim", text: "No past decisions on this risk." })];
}

new ResizeObserver(() => S.tab === "register" && drawThread()).observe($("drawerBody"));
function drawThread() {
  const body = $("drawerBody");
  body.querySelector("#thread")?.remove();
  const entries = [...body.querySelectorAll(".entry.tainted")];
  if (entries.length < 2) return;
  const box = body.getBoundingClientRect(), pos = new Map(entries.map((e) => { const d = e.querySelector(".dot").getBoundingClientRect(); return [e.dataset.decision, { x: d.left - box.left + 5 + body.scrollLeft, y: d.top - box.top + 5 + body.scrollTop }]; }));
  const paths = [];
  for (const e of entries) for (const c of e.dataset.cites.split(",").filter(Boolean)) {
    const a = pos.get(e.dataset.decision), b = pos.get(c);
    if (a && b) paths.push(sv("path", { d: `M${a.x},${a.y} C${a.x - 14},${a.y + (b.y - a.y) / 3} ${b.x - 14},${b.y - (b.y - a.y) / 3} ${b.x},${b.y}` }));
  }
  body.prepend(sv("svg", { id: "thread", width: 1, height: 1 }, ...paths));
}

async function cover() {
  const r = current();
  S.cover ??= await api(`/api/cover?${q({ person: r.person.id, role: r.role.id, as_of: S.asOf })}`);
  const c = S.cover;
  if (!c.candidates.length) return el("p", { class: "dim", text: `Nobody in ${r.person.name}'s part of the company can take ${r.role.name} without a lock.` });
  return [el("p", { class: "note", text: `${c.candidates.length} people near ${r.person.name} could take ${r.role.name} on ${day(c.as_of)} with no new forbidden pair. Each was proved by granting the role inside a Relate transaction, scanning that person, and rolling back.` }),
    ...c.candidates.slice(0, 24).map((x) => el("div", { class: "row", "data-cover": x.id },
      el("span", { class: "lamp green" }),
      el("button", { class: "link", onclick: () => preview(x), title: "Show this route on the panel" },
        el("div", { class: "who", text: x.name }), el("div", { class: "sub", text: `${x.title} · ${x.teams.join(", ")}${x.same_team ? " · same team" : ""}` }),
        x.proof.existing.length ? el("div", { class: "sub", text: `Already has ${x.proof.existing.join(", ")} (not from this role)` }) : null),
      el("div", { class: "pr" }, "0 NEW LOCKS", el("br"), `${fmtMs(x.proof.ms)} · ROLLED BACK`))),
    c.candidates.length > 24 ? el("p", { class: "dim", text: `And ${c.candidates.length - 24} more.` }) : null];
}
function preview(x) {
  S.view = { person: { id: x.id, name: x.name }, role: current().role };
  S.pulled = null; S.proof = null;
  refresh({ animate: true });
}

async function survey() {
  S.scan = await api(`/api/scan?${q({ as_of: S.asOf })}`);
  const s = S.scan;
  return [el("p", { class: "note", text: `On ${day(s.as_of)}, ${s.conflicts.length} ${s.conflicts.length === 1 ? "person holds" : "people hold"} both halves of a forbidden pair. One query over everyone.` }),
    ...s.used.map((u) => el("div", { class: "row" }, el("span", { class: "lamp red" }),
      el("div", {}, el("div", { class: "who", text: `${u.name} paid ${money(u.total)} to a supplier they set up` }), el("div", { class: "sub", text: `${u.vendor_name}, created ${day(u.created_at)} · ${u.payments.length} payments` })),
      el("div", { class: "pr", text: "USED" }))),
    ...s.conflicts.map((k) => el("div", { class: "row", "data-conflict": k.person.id + ":" + k.risk }, el("span", { class: "lamp " + (k.severity === "high" ? "red" : "amber") }),
      el("button", { class: "link", onclick: () => showConflict(k) }, el("div", { class: "who", text: k.person.name }), el("div", { class: "sub", text: `${k.risk} ${k.name} · ${k.routes.length} routes` })),
      el("div", { class: "pr", text: (k.severity || "").toUpperCase() })))];
}
function showConflict(k) {
  S.pulled = null; S.proof = null;
  const fake = { person: k.person, role: { id: "", name: "" }, risks: [{ ...k, would_gain: [], fixes: [], precedents: [] }], permissions: S.scan.permissions };
  fill($("ticket"), el("span", { class: "id", text: "SURVEY" }),
    el("div", {}, el("div", { class: "ask" }, el("b", { text: k.person.name }), el("span", { class: "dim", text: ` ${k.person.title}, ${k.person.dept}` }), "  already holds both halves"),
      el("div", { class: "why", text: `${k.risk} ${k.name}: ${k.why}` })),
    el("div", { id: "stamps" }, el("span", { class: "stamp red", text: `Both halves · ${k.risk}` }), el("button", { class: "small", onclick: () => refresh({ animate: true }), text: "Back to the request" })));
  drawTracks(layout(fake), { animate: true });
  fill($("actions"), ); fill($("readout"), );
}

function sign() {
  const r = current(), c = S.check, m = taintMap();
  const decided = S.decided?.ticket === r.ticket ? S.decided.decision : r.decision;
  if (decided) return [el("p", { class: "note", text: `Signed: ${decided.outcome} by ${decided.approver ?? "the approver"}${decided.decided_at ? ` on ${day(decided.decided_at)}` : ""}${decided.decision ? `. Saved in the graph as ${decided.decision}` : ""}.` }),
    el("button", { class: "go", onclick: () => exportPaper("md"), text: "Download the working paper (Markdown)" }),
    el("button", { class: "go", style: "background:var(--panel2);color:var(--engrave);border:1px solid var(--rule2)", onclick: () => exportPaper("json"), text: "Download it as JSON" })];
  const precedents = c.risks.flatMap((k) => k.precedents);
  let outcome = null;
  const form = el("form", { class: "sign", onsubmit: async (e) => {
    e.preventDefault();
    const f = e.target, err = f.querySelector(".err");
    err.textContent = "";
    if (!outcome) { err.textContent = "Choose approve or deny."; return; }
    try {
      const saved = await api("/api/decide", { person: c.person.id, role: c.role.id, outcome, reason: f.reason.value, approver: f.approver.value,
        as_of: S.asOf, expires: outcome === "approved" ? f.expires.value || null : null, conditions: outcome === "approved" ? f.conditions.value || null : null,
        cites: [...f.querySelectorAll("input[name=cite]:checked")].map((x) => x.value), note: r.ticket });
      S.decided = { ticket: r.ticket, decision: { ...saved, outcome, approver: f.approver.value, decided_at: S.asOf, reason: f.reason.value }, saved };
      await loadInbox(); await loadTimeline();
      renderTicket(); renderActions(); openTab("sign");
    } catch (x) { err.textContent = x.message; }
  } },
    el("p", { class: "note", text: c.risks.length ? `This request sets off ${c.risks.map((k) => k.risk).join(", ")}. Eidetic never decides: you do. An approval needs an expiry and conditions.` : "No forbidden pair. Eidetic never decides: you do." }),
    el("label", { text: "Outcome" }),
    el("div", { class: "outcome" }, ...["approved", "denied"].map((v) => el("button", { type: "button", "data-v": v, "aria-pressed": "false", onclick: (e) => {
      outcome = v;
      for (const b of form.querySelectorAll(".outcome button")) b.setAttribute("aria-pressed", String(b.dataset.v === v));
      form.querySelector(".ifapproved").hidden = v !== "approved";
    }, text: v === "approved" ? "APPROVE" : "DENY" }))),
    el("label", { for: "reason", text: "Reason" }), el("textarea", { id: "reason", name: "reason", required: true, placeholder: "In your own words" }),
    el("label", { for: "approver", text: "Signed by" }), el("input", { id: "approver", name: "approver", required: true, value: c.owner?.name ?? "" }),
    el("div", { class: "ifapproved", hidden: true },
      el("label", { for: "expires", text: "Expires" }), el("input", { id: "expires", name: "expires", type: "date", value: addDays(S.asOf, 14) }),
      el("label", { for: "conditions", text: "Conditions" }), el("input", { id: "conditions", name: "conditions", placeholder: "e.g. second approver on every payment" })),
    precedents.length ? el("div", { class: "cites" }, el("label", { text: "Relied on" }), ...precedents.map((p) => el("label", {},
      el("input", { type: "checkbox", name: "cite", value: p.decision }), `${p.decision} · ${p.outcome} · ${day(p.decided_at)}`,
      m.has(p.decision) ? el("span", { class: "mono", style: "color:var(--red)", text: " TAINTED" }) : null))) : null,
    el("div", { class: "err", role: "alert" }),
    el("button", { class: "go", type: "submit", text: "Sign and save to the graph" }));
  return form;
}

// ---- the working paper: what was checked, what was proved, and what was decided, for the ticket
async function exportPaper(kind) {
  const r = current(), c = S.check, i = S.info, w = i.world, m = taintMap();
  const decided = S.decided?.ticket === r.ticket ? S.decided.decision : r.decision;
  S.cover ??= c.risks.length ? await api(`/api/cover?${q({ person: r.person.id, role: r.role.id, as_of: S.asOf })}`).catch(() => null) : null;
  const paper = {
    ticket: r.ticket, world: { name: w.name, title: w.title, invented: w.invented, source: w.source }, engine: i.relate, runtime: i.runtime,
    as_of: S.asOf, request: { person: c.person, role: c.role, justification: r.justification, requested: r.requested, owner: c.owner },
    risks: c.risks.map((k) => ({ risk: k.risk, name: k.name, why: k.why, severity: k.severity, routes: k.routes.map((x) => x.route), would_gain: k.would_gain,
      fixes: k.fixes.map((f) => ({ change: f.change, effect: f.effect, removes: f.removes, proof: f.proof })),
      precedents: k.precedents.map((p) => ({ decision: p.decision, outcome: p.outcome, decided_at: p.decided_at, reason: p.reason, approver: p.approver, tainted: m.has(p.decision) })) })),
    tainted: S.taint, lever: S.proof ? { change: S.proof.fix.change, before: S.proof.before, after: S.proof.after, ms: S.proof.ms, rolled_back: S.proof.rolled_back } : null,
    safe_cover: S.cover?.candidates.slice(0, 10).map((x) => ({ name: x.name, title: x.title, proof: x.proof })) ?? [],
    decision: decided ?? null, query_profile: S.explain ? { median_ms: S.explain.median_ms, runs: S.explain.runs, steps: S.explain.steps.length } : null,
  };
  let text, type = "text/markdown";
  if (kind === "json") { text = JSON.stringify(paper, null, 2); type = "application/json"; }
  else {
    const L = [`# Working paper: ${r.ticket}`, "", `${c.person.name} (${c.person.title}, ${c.person.dept}) asks for **${c.role.name}** (${c.role.system}).`, "",
      `- Checked on: ${day(S.asOf)}, by ${i.relate} (${i.runtime === "browser" ? "in the browser" : "in-process"})`,
      `- Data: ${w.title}. ${w.invented ? "Invented data; no real people or companies." : w.source || ""}`,
      `- Justification: “${r.justification}”`, ""];
    if (!c.risks.length) L.push("No forbidden pair would be created.", "");
    for (const k of paper.risks) {
      L.push(`## ${k.risk} ${k.name} (${k.severity})`, "", k.why, "", "Routes found in the graph:", ...k.routes.map((x) => `- ${x.join(" → ")}`),
        k.would_gain.length ? `- The role would add: ${k.would_gain.join(", ")}` : "", "", "Fixes, each proved in a rolled-back Relate transaction:",
        ...k.fixes.map((f) => `- ${f.removes ? "Removes it" : "Not alone"}: ${f.change}. ${f.effect} (${fmtMs(f.proof.ms)}, rolled back: ${f.proof.rolled_back})`), "",
        "Past decisions:", ...(k.precedents.length ? k.precedents.map((p) => `- ${p.decision} ${p.outcome} ${p.decided_at} by ${p.approver}: “${p.reason}”${p.tainted ? " — TAINTED" : ""}`) : ["- none"]), "");
    }
    for (const t of S.taint) L.push(`**Tainted precedent:** ${t.source}. ${t.name} paid ${money(t.total)} to ${t.vendor} (a supplier ${t.name} set up) in ${t.payments} payments, the largest ${money(t.largest)}. Relied on through CITES: ${t.chains.map((x) => x.join(" → ")).join("; ")}.`, "");
    if (paper.lever) L.push(`**Rehearsed cut:** ${paper.lever.change}. Risks ${paper.lever.before.risks.join(", ") || "none"} → ${paper.lever.after.risks.join(", ") || "none"}; company conflicts ${paper.lever.before.conflicts} → ${paper.lever.after.conflicts}. ${fmtMs(paper.lever.ms)}, rolled back: ${paper.lever.rolled_back}.`, "");
    if (paper.safe_cover.length) L.push("**Safe cover** (granted in a rolled-back transaction, 0 new locks):", ...paper.safe_cover.map((x) => `- ${x.name}, ${x.title}`), "");
    L.push("## Decision", "", decided ? `${decided.outcome.toUpperCase()} by ${decided.approver ?? ""}${decided.decided_at ? ` on ${decided.decided_at}` : ""}. ${decided.reason ? `“${decided.reason}”` : ""}${decided.decision ? ` Saved as ${decided.decision}.` : ""}` : "Not yet signed.", "",
      `_Generated by Eidetic. Every route, proof and number above came from the graph; nothing was saved by the rehearsals._`);
    text = L.filter((x) => x !== null).join("\n");
  }
  const a = el("a", { href: URL.createObjectURL(new Blob([text], { type })), download: `${r.ticket}-working-paper.${kind === "json" ? "json" : "md"}` });
  document.body.append(a); a.click(); a.remove();
}

// ---- the train graph: every payment as a tick against time; drag to move the panel's date
function drawGraph() {
  const svg = $("graph"), box = $("strip").getBoundingClientRect();
  const W = Math.max(box.width, 600), H = box.height;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const t = S.timeline ?? { payments: [], decisions: [], vendors: [], grants: [] };
  const dates = [S.today, S.asOf, ...t.payments.map((p) => p.paid_at), ...t.decisions.map((d) => d.decided_at)].filter(Boolean).sort();
  const lo = addDays(dates[0].slice(0, 8) + "01", 0), hi = addDays(S.today, 21);
  const L = 120, R = W - 24, top = 30, bot = H - 22;
  const x = (iso) => L + ((dnum(iso) - dnum(lo)) / (dnum(hi) - dnum(lo))) * (R - L);
  S.graphX = { lo, hi, L, R };
  const max = Math.max(10000, ...t.payments.map((p) => p.amount));
  const y = (a) => bot - (Math.log10(Math.max(a, 1000)) - 3) / (Math.log10(max) - 3) * (bot - top - 8);
  const kids = [sv("line", { class: "axis", x1: L, x2: R, y1: bot, y2: bot })];
  for (let d = lo; d <= hi; d = addDays(d.slice(0, 8) + "28", 7).slice(0, 8) + "01") kids.push(sv("line", { class: "axis", x1: x(d), x2: x(d), y1: bot, y2: bot + 4 }), sv("text", { x: x(d) + 3, y: bot + 14, text: MONTHS[+d.slice(5, 7) - 1].toUpperCase() }));
  kids.push(sv("text", { x: 16, y: top + 4, text: "PAYMENTS" }), sv("text", { x: 16, y: top + 17, class: "faint", text: t.payments.length ? `${t.payments.length} · LOG $` : "NONE IN THIS WORLD" }));
  // the decisions relevant to this request, as the windows they were in force
  const relevant = new Set(S.check ? decisionsFor(S.check).map((d) => d.decision) : []), m = taintMap();
  let row = 0;
  for (const d of t.decisions.filter((d) => relevant.has(d.id) && d.outcome === "approved" && d.expires)) {
    const yy = 10 + row++ * 9;
    kids.push(sv("path", { class: "window" + (m.has(d.id) ? " tainted" : ""), d: `M${x(d.decided_at)},${yy + 4} V${yy} H${x(d.expires)} V${yy + 4}` }),
      sv("text", { x: x(d.expires) + 4, y: yy + 4, text: `${d.id} ${d.person}` }));
  }
  // the second-approver line written into the tainted decision's conditions
  const cond = S.taint.map((s) => (S.check?.risks ?? []).flatMap((k) => k.precedents).find((p) => p.decision === s.source)?.conditions ?? "").join(" ");
  const limit = +(cond.match(/over \$?([\d,]+)/)?.[1] ?? "").replace(/,/g, "");
  if (limit && t.payments.length) kids.push(sv("line", { class: "limit", x1: L, x2: R, y1: y(limit), y2: y(limit) }), sv("text", { x: R - 4, y: y(limit) - 4, "text-anchor": "end", style: "fill:var(--amber)", text: `SECOND APPROVER ABOVE ${money(limit)}: THE CONDITION ON ${S.taint.map((s) => s.source).join(", ")}` }));
  for (const v of t.vendors) {
    const self = t.payments.filter((p) => p.vendor === v.id && p.self_paid);
    if (!self.length) continue;
    const total = self.reduce((a, p) => a + p.amount, 0), most = Math.max(...self.map((p) => p.amount));
    kids.push(sv("path", { class: "vendor", d: `M${x(v.created_at)},${bot} l-5,8 h10 z`, "data-vendor": v.id }, sv("title", { text: `${v.name} created ${day(v.created_at)} by ${v.created_by}` })),
      sv("text", { x: x(v.created_at) + 2, y: bot - 5, style: "fill:var(--red)", text: `▲ ${clip(v.name, 18).toUpperCase()} SET UP BY ${v.created_by.toUpperCase()} · PAID BY THEM ${self.length}×${limit && most < limit ? `, ALL UNDER ${money(limit)}` : ""} · ${money(total)}` }));
    for (const p of self) kids.push(sv("circle", { cx: x(p.paid_at), cy: y(p.amount), r: 3.5, fill: "var(--red)", class: p.paid_at > S.asOf ? "later" : null }));
  }
  for (const p of t.payments) kids.push(sv("line", { class: "tick" + (p.self_paid ? " self" : "") + (p.paid_at > S.asOf ? " later" : ""), x1: x(p.paid_at), x2: x(p.paid_at), y1: y(p.amount) - 4, y2: y(p.amount) + 4 },
    sv("title", { text: `${p.id} ${day(p.paid_at)} ${money(p.amount)} to ${p.vendor_name}, run by ${p.payer_name}${p.self_paid ? " — a supplier they set up" : ""}` })));
  const cx = x(S.asOf);
  kids.push(sv("line", { class: "cursor", x1: cx, x2: cx, y1: 4, y2: bot }), sv("text", { class: "cursorLabel", x: cx + 4, y: top - 4, text: day(S.asOf).toUpperCase() }));
  kids.sort((a, b) => (a.tagName === "text") - (b.tagName === "text"));  // labels last, so their halo sits over the ticks
  fill(svg, ...kids);
}
addEventListener("resize", drawGraph);

let scrubTimer;
function setDate(iso, { now = false } = {}) {
  if (!iso || iso === S.asOf) return;
  S.asOf = iso; $("date").value = iso; remember();
  S.pulled = null; S.proof = null; S.cover = null;
  drawGraph();
  clearTimeout(scrubTimer);
  scrubTimer = setTimeout(async () => { await Promise.all([loadInbox(), api(`/api/taint?${q({ as_of: S.asOf })}`).then((x) => (S.taint = x))]); refresh(); }, now ? 0 : 180);
}
{
  const svg = $("graph");
  const at = (e) => {
    const b = svg.getBoundingClientRect(), g = S.graphX, px = (e.clientX - b.left) * (svg.viewBox.baseVal.width / b.width);
    const f = Math.min(1, Math.max(0, (px - g.L) / (g.R - g.L)));
    return addDays(g.lo, Math.round(f * (dnum(g.hi) - dnum(g.lo))));
  };
  svg.addEventListener("pointerdown", (e) => { svg.setPointerCapture(e.pointerId); setDate(at(e)); });
  svg.addEventListener("pointermove", (e) => svg.hasPointerCapture(e.pointerId) && setDate(at(e)));
}
$("date").onchange = (e) => setDate(e.target.value, { now: true });
$("prevDay").onclick = () => setDate(addDays(S.asOf, -7), { now: true });
$("nextDay").onclick = () => setDate(addDays(S.asOf, 7), { now: true });
$("today").onclick = () => setDate(S.today, { now: true });
$("world").onchange = (e) => { location.search = e.target.value === "harbourline" ? "" : `?world=${e.target.value}`; };

// ---- the maintenance terminal: read-only Cypher with Relate's timings
function toggleConsole(open) {
  $("console").classList.toggle("open", open);
  document.querySelector('.tabs [data-tab="console"]').setAttribute("aria-pressed", String(open));
  if (open && !$("presets").childElementCount) presets();
  if (open) $("cypher").focus();
}
async function presets() {
  const list = await api("/api/explore").catch(() => []);
  const own = [
    ["The graph's shape", "MATCH (n) RETURN labels(n)[0] AS kind, count(*) AS n ORDER BY n DESC"],
    ["This request's routes", `MATCH path = (p:Person {id: '${S.check?.person.id ?? ""}'})-[:MEMBER_OF]->{0,5}(:Person|Team)-[:HAS_ROLE]->(:Role)-[:GRANTS]->(:Permission)-[:PART_OF]->(:Risk)\nRETURN [n IN nodes(path) | coalesce(n.name, n.id)] AS route LIMIT 20`],
  ];
  fill($("presets"), el("div", { class: "h", text: "THIS PANEL" }), ...own.map(([t, c]) => el("button", { onclick: () => { $("cypher").value = c; runCypher(); }, text: t })),
    ...(S.world === "harbourline" && !local ? [list.length ? el("div", { class: "h", text: "DOCS/EXPLORE.MD · HARBOURLINE" }) : null, ...list.map((x) => el("button", { onclick: () => { $("cypher").value = x.query; runCypher(); }, text: x.title }))] : []));
  if (!$("cypher").value.trim()) { $("cypher").value = own[0][1]; runCypher(true); }  // opens with a result and its plan, not a blank box
}
async function runCypher(profile = false) {
  const text = $("cypher").value.trim();
  if (!text) return;
  $("cypherInfo").textContent = "Running…";
  try {
    const r = await api("/api/cypher", { query: (profile ? "PROFILE " : "") + text.replace(/^PROFILE\s+/i, ""), params: {} });
    const ms = r.ms || {};
    $("cypherInfo").textContent = `${r.rows.length}${r.more ? "+" : ""} rows · parse ${fmtMs(ms.parse_ms)} · plan ${fmtMs(ms.plan_ms)} · execute ${fmtMs(ms.execute_ms)} · ${S.info.relate}`;
    const cell = (v) => typeof v === "object" && v !== null ? JSON.stringify(v) : String(v);
    const plan = r.plan ? el("pre", { class: "dim", text: JSON.stringify(r.plan, null, 1).slice(0, 4000) }) : null;
    fill($("cypherOut"), el("table", {}, el("tr", {}, ...r.columns.map((c) => el("th", { text: c }))), ...r.rows.map((row) => el("tr", {}, ...r.columns.map((c) => el("td", { text: cell(row[c]) }))))), plan);
  } catch (e) {
    $("cypherInfo").textContent = "Refused";
    fill($("cypherOut"), el("p", { class: "err", text: e.message }));
  }
}
$("runCypher").onclick = () => runCypher();
$("profileCypher").onclick = () => runCypher(true);
$("cypher").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); runCypher(); } if (e.key === "Escape") toggleConsole(false); });

// ---- the tour: the story, played on the live panel (each step is also a link: ?step=N)
const STEPS = [
  { text: "Priya Nair asks for Payment Approver, to cover Omar's leave. Eidetic asks Relate for every route from Priya to a forbidden pair, through nested teams.", go: async () => { closeDrawer(); await jump("AR-2051", "2026-12-10"); } },
  { text: "The route locks. Priya can already create suppliers: Vendor Admin comes down from Accounts Payable, the team above Priya's own. Payment Approver would let Priya pay them too.", go: async () => { document.querySelector(".lock")?.scrollIntoView(); } },
  { text: "The register: the same role was approved twice before. DEC-0001 went wrong, and the red thread follows CITES to every decision that relied on it.", go: async () => openTab("register") },
  { text: "Back to March, while DEC-0001 was in force. Lena held both halves: Lena set up Brightwater, then paid it six times, each just under the $5,000 second-approver line.", go: async () => {
    await jump("AR-2051", "2026-04-08"); await openTab("survey");
    const k = S.scan.conflicts.find((c) => c.person.name === "Lena Fischer"); if (k) showConflict(k); } },
  { text: "Pull a lever. Relate cuts the link inside a transaction, re-runs the check, and rolls back. Proved, and nothing saved.", go: async () => { setDate("2026-12-10", { now: true }); await new Promise((r) => setTimeout(r, 400)); const f = S.check.risks[0]?.fixes.find((x) => x.key[0] === "member"); if (f) await pull(f); } },
  { text: "Omar is still on leave. Who can cover? Each name was granted the role in a rolled-back transaction and re-scanned: no new lock.", go: async () => { if (S.pulled) await pull(S.pulled); openTab("cover"); } },
  { text: "Dana signs the register. The decision, its reasons and what it relied on go into the graph, and the working paper downloads for the ticket.", go: async () => openTab("sign") },
];
async function jump(ticket, asOf) {
  if (S.asOf !== asOf) { S.asOf = asOf; $("date").value = asOf; await Promise.all([loadInbox(), loadTimeline()]); }
  await select(ticket, { animate: true });
}
async function tour(n) {
  if (S.world !== "harbourline" || local) { location.search = `?step=${n}`; return; }
  const box = $("tour");
  if (n == null || n >= STEPS.length) { box.classList.remove("on"); S.step = null; remember(); return; }
  S.step = String(n); remember();
  box.classList.add("on");
  const row = $("ticket");
  Object.assign(box.style, { top: row.offsetTop + "px", minHeight: row.offsetHeight + "px" });
  fill(box, el("p", { text: STEPS[n].text }), el("div", { class: "ctl" },
    n > 0 ? el("button", { class: "ghost", onclick: () => tour(n - 1), text: "Back" }) : null,
    el("button", { onclick: () => tour(n + 1), "data-tour": "next", text: n === STEPS.length - 1 ? "Explore" : "Next" }),
    el("button", { class: "ghost", onclick: () => tour(null), text: "Skip" }), el("span", { class: "n", text: `${n + 1} / ${STEPS.length}` })));
  await STEPS[n].go();
}

// ---- drop your own org: checked, then loaded into a fresh Relate database in this tab
let dragDepth = 0;
addEventListener("dragenter", (e) => { if (e.dataTransfer?.types.includes("Files")) { dragDepth++; $("drop").classList.add("on"); } });
addEventListener("dragleave", () => { if (--dragDepth <= 0) { dragDepth = 0; $("drop").classList.remove("on"); } });
addEventListener("dragover", (e) => e.preventDefault());
addEventListener("drop", async (e) => {
  e.preventDefault(); dragDepth = 0; $("drop").classList.remove("on");
  const files = [...(e.dataTransfer?.files ?? [])].filter((f) => /\.csv$/i.test(f.name));
  if (!files.length) return;
  $("drawer").classList.add("open"); $("drawerTitle").textContent = TITLES.import; S.tab = "import";
  const body = $("drawerBody");
  fill(body, el("p", { class: "note", text: `Reading ${files.length} files…` }));
  try {
    if (!window.EIDETIC_API) globalThis.EIDETIC_NO_AUTOSTART = true;  // under the Python server: load the engine only, no world file
    const mod = await import("./api.js");
    const tables = Object.fromEntries(await Promise.all(files.map(async (f) => [f.name.replace(/\.csv$/i, "").toLowerCase(), mod.parseCsv(await f.text())])));
    const kit = await api("/api/kit");
    const found = mod.problems(tables, kit.columns);
    if (found.length) {
      fill(body, el("p", { class: "note", text: "These files cannot be loaded yet. Fix each line and drop them again:" }), el("ul", { class: "hits" }, ...found.map((x) => el("li", { class: "err", text: x }))));
      return;
    }
    const asOf = [...(tables.grants ?? []).map((g) => g.since)].sort().at(-1) || S.today;
    const meta = { name: "dropped", title: `Your org (${tables.people.length} people)`, as_of: asOf, invented: null, source: `Dropped in: ${files.map((f) => f.name).join(", ")}`, inbox: [] };
    const engine = await mod.open({ world: meta, worlds: S.worlds, as_of: asOf, inbox: [], queries: kit.queries, tables, steps: kit.steps });
    local = Promise.resolve(engine);
    S.ticket = null; S.asOf = asOf; S.decided = null; S.check = S.layout = S.layoutCheck = S.pulled = S.proof = null;  // or the stage redraws the old request
    for (const id of ["ticket", "actions", "readout"]) fill($(id));
    [S.info] = await Promise.all([api("/api/info")]);
    S.info.world = meta; S.today = asOf; $("date").value = asOf;
    await Promise.all([loadInbox(), loadTimeline()]);
    drawGraph(); hud();
    fill($("world"), ...S.worlds.map((x) => el("option", { value: x.name, text: x.title })), el("option", { value: "dropped", selected: true, text: meta.title + " · in this tab" }));
    S.tab = "survey"; await openTab("survey");
    showEmpty("Your org is loaded into Relate in this tab. The line survey lists everyone who already holds both halves of a forbidden pair; pick one to draw it.");
  } catch (x) {
    fill(body, el("p", { class: "err", text: x.message }));
  }
});

addEventListener("keydown", (e) => {
  if (e.target.closest("input, textarea, select")) return;
  if (e.key === "`") { e.preventDefault(); toggleConsole(!$("console").classList.contains("open")); }  // or the backtick lands in the query box it focuses
  if (e.key === "Escape") { toggleConsole(false); closeDrawer(); tour(null); }
});

boot();
