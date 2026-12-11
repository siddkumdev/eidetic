// The panel: an access request drawn as routes through the org that the graph either clears or locks.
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

const bareStart = !location.search;  // read before the page writes its state into the address
// ---- state, kept in the address so every view can be linked to (the tour, JUDGES.md and the video recorder use it)
const url = new URLSearchParams(location.search);
const S = {
  world: url.get("world") || "harbourline", ticket: url.get("ticket"), asOf: url.get("as_of"), step: url.get("step"),
  tab: url.get("tab"), info: null, worlds: [], inbox: [], check: null, view: null, taint: [], timeline: null,
  proof: null, cuts: [], extra: null, solved: null, explain: null, decided: null, cover: null, scan: null,
};
window.eideticState = S;  // read by video/record.mjs to find dates on the strip
function remember() {
  const q = new URLSearchParams();
  if (S.world !== "harbourline") q.set("world", S.world);
  if (S.ticket) q.set("ticket", S.ticket);
  if (S.asOf && S.asOf !== S.today) q.set("as_of", S.asOf);
  if (S.tab) q.set("tab", S.tab);
  if (S.step) q.set("step", S.step);
  // a new request or world is a new page for Back and Forward; tabs, dates and tour steps only update the address
  const was = new URLSearchParams(location.search), moved = was.get("ticket") && S.ticket && (was.get("ticket") !== S.ticket || (was.get("world") || "harbourline") !== S.world);
  history[moved ? "pushState" : "replaceState"](null, "", "?" + q.toString());
}
addEventListener("popstate", () => {  // Back or Forward: show that request; reload only for another world (decisions here live in this tab)
  if (local) return;  // a dropped-in org lives only in this tab: never reload it away
  const at = new URLSearchParams(location.search), ticket = at.get("ticket");
  if ((at.get("world") || "harbourline") !== S.world || !S.inbox?.some((r) => r.ticket === ticket)) return location.reload();
  if (ticket !== S.ticket) select(ticket);
});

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
  if (window.EIDETIC_API) $("loading").textContent = "Loading Relate into this tab: relate-wasm 1.6.0, about 9.5 MB the first time…";
  try {
    [S.info, S.worlds] = await Promise.all([api("/api/info"), api("/api/worlds")]);
  } catch (e) {
    $("loading").textContent = "Could not load. " + e.message;
    $("loading").classList.add("err");
    return;
  }
  const w = S.info.world;
  S.world = w.name; S.today = w.as_of; S.asOf ||= w.as_of;
  document.title = `Eidetic · ${w.title}`;
  fillWorlds(local ? w : null);
  await Promise.all([loadInbox(), loadTimeline(), api("/api/teams").then((x) => (S.teams = x)).catch(() => null)]);
  $("loading").classList.add("gone");
  const first = S.inbox.find((r) => r.ticket === S.ticket) ?? S.inbox.find((r) => r.risks.length && !r.decision) ?? S.inbox[0];
  if (first) await select(first.ticket, { animate: !S.step });
  else showEmpty("No requests are waiting in this world. Open the company audit, or load your own org's CSV files from the company menu.");
  $("today").hidden = S.asOf === S.today;
  loadAudit();
  await replayLink();
  if (S.tab) openTab(S.tab);
  if (S.step != null) tour(+S.step);
  welcome();
}

function fillWorlds(dropped) {
  fill($("world"), ...S.worlds.map((x) => el("option", { value: x.name, selected: !dropped && x.name === S.world, text: `${x.title}${x.invented ? " (invented)" : x.invented === false ? " (real, public)" : ""}` })),
    dropped ? el("option", { value: "dropped", selected: true, text: `${dropped.title} (in this tab)` }) : null,
    el("option", { value: "__files", text: "Load your own org (CSVs or AWS IAM JSON)…" }));
}

async function loadInbox() {
  S.inbox = (await api(`/api/inbox?${q({ as_of: S.asOf })}`)).requests;
  fill($("queue"), ...S.inbox.map((r) => {
    const state = r.decision ? r.decision.outcome : r.risks.length ? `blocked: ${r.risks.join(", ")}` : "clear";
    return el("option", { value: r.ticket, selected: r.ticket === S.ticket, text: `${r.person.name} → ${r.role.name} (${state})` });
  }), S.inbox.length ? null : el("option", { value: "", disabled: true, selected: true, text: "No waiting requests: use the company audit" }));  // a dropped org has none
}
$("queue").onchange = (e) => select(e.target.value, { animate: true });
const step = (d) => { const i = S.inbox.findIndex((r) => r.ticket === S.ticket), r = S.inbox[(i + d + S.inbox.length) % S.inbox.length]; if (r) select(r.ticket, { animate: true }); };
$("prevReq").onclick = () => step(-1);
$("nextReq").onclick = () => step(1);

async function loadTimeline() {
  [S.timeline, S.taint] = await Promise.all([api("/api/timeline"), api(`/api/taint?${q({ as_of: S.asOf })}`)]);
}

// ---- a request: check it, then draw it
async function select(ticket, { animate = false } = {}) {
  S.ticket = ticket; S.view = null; clearSandbox(); S.cover = null;
  $("queue").value = ticket;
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
    el("span", {}, el("b", { text: i.relate }), i.runtime === "browser" ? " running in this tab" : " in-process"),
    extra ? el("span", {}, el("b", { text: extra })) : p && el("span", { title: `Relate's own PROFILE of this check: ${hits} database hits in ${p.steps.length} steps; median of ${p.runs} runs` }, "this check took ", el("b", { text: fmtMs(p.median_ms) })),
    p && el("span", {}, el("b", { text: (p.nodes + p.rels).toLocaleString("en-US") }), " records"),
    el("span", { class: "faint", text: w.invented ? `${w.title} is invented` : w.invented === false ? `Real, public data: ${clip(w.source, 48)}` : clip(w.source || "", 48) }),
    i.runtime === "browser" && el("span", { class: "faint", text: "Decisions are kept until you reload" }));
}

function renderTicket() {
  const r = current(), c = S.check, preview = S.view;
  fill($("ticket"),
    el("div", { class: "ask" }, el("b", { text: c.person.name }), el("span", { class: "dim", text: ` ${c.person.title}, ${c.person.dept}` }), preview ? "  could take  " : "  asks for  ", el("b", { text: c.role.name }), el("span", { class: "dim", text: `  ${c.role.system}` })),
    el("div", { class: "why" }, el("span", { class: "id", text: r.ticket }), preview ? `Cover for ${r.person.name}'s request: the role granted inside a rolled-back transaction.` : `“${r.justification}” · requested ${day(r.requested)}${c.owner ? ` · role owner ${c.owner.name}` : ""}`),
    verdict());
}

// one sentence that always agrees with the board: blocked, clear, a rehearsal's result, or the decision
function verdict() {
  const r = current(), c = S.check, p = S.proof, first = c.person.name;
  const decided = S.decided?.ticket === r.ticket ? S.decided.decision : r.decision;
  const w = S.rewrite, tr = S.trace;
  if (tr) return el("div", { class: "verdict red" }, el("b", { text: `TRACE: WHAT FOLLOWED ${tr.decision}` }),
    el("span", { text: `${tr.decided_by} approved ${tr.role} for ${tr.person}. ${tr.person} set up ${tr.vendor}, then paid it ${tr.payments.length} times while the approval was in force, ${money(tr.total)} in all, each under the second-approver line. ${tr.followed.length ? `${tr.followed.map((f) => f.id).join(" and ")} relied on it later.` : ""} One Relate query found all of it in ${fmtMs(tr.ms)}. Click a step for the part of the query that proves it.` }),
    el("button", { onclick: () => { S.trace = null; refresh(); }, text: "Back to the request" }));
  if (w) return el("div", { class: "verdict amber" }, el("b", { text: `REWRITE: IF ${w.decision} HAD BEEN DENIED` }),
    el("span", { text: `${w.stopped.length ? `${w.stopped.length} payments (${money(w.stopped_total)}) to ${w.stopped[0].vendor} could not have been set up and released by ${w.stopped[0].person} alone. ` : "No payment would change: nobody it approved paid a supplier they set up. "}${w.untainted.includes(w.decision) ? `${w.decision} would not have gone wrong${w.untainted.length > 1 ? `, and ${w.untainted.filter((d) => d !== w.decision).join(", ")} would no longer rest on it` : ""}. ` : w.untainted.length ? `${w.untainted.join(", ")} would no longer rest on a tainted precedent. ` : ""}Conflicts on ${day(w.as_of)}: ${w.before.conflicts} → ${w.after.conflicts}. Replayed in a Relate transaction in ${fmtMs(w.ms)} and rolled back.` }),
    el("button", { onclick: () => { S.rewrite = null; renderTicket(); drawGraph(); if (S.tab === "register") openTab("register", { quiet: true }); }, text: "Back to what happened" }), el("button", { onclick: (e) => proofLink(e.currentTarget), text: "Copy proof link" }));
  const back = S.view && el("button", { onclick: () => { S.view = null; refresh({ animate: true }); }, text: "Back to the request" });
  if (p?.new?.length) return el("div", { class: "verdict red" }, el("b", { text: `REHEARSAL: ${p.new.length} NEW FORBIDDEN ${p.new.length === 1 ? "PAIR" : "PAIRS"}` }),
    el("span", { text: `${p.label}. That would give ${new Set(p.new.map((x) => x.person)).size} people both halves of a forbidden pair, company-wide. Made in a Relate transaction and rolled back: nothing was saved.` }),
    el("button", { onclick: () => resetLevers(), text: "Reset" }), el("button", { onclick: (e) => proofLink(e.currentTarget), text: "Copy proof link" }));
  if (p) {
    const clear = !p.after.risks.length;
    return el("div", { class: "verdict " + (clear ? "green" : "red") }, el("b", { text: clear ? "REHEARSAL: PROVED CLEAR" : "REHEARSAL: STILL BLOCKED" }),
      el("span", { text: `${p.label}. ${clear ? `That clears ${p.before.risks.join(", ")}` : `${p.after.risks.join(", ")} still stands`}. Made in a Relate transaction and rolled back: nothing was saved.` }),
      el("button", { onclick: () => resetLevers(), text: "Reset" }), el("button", { onclick: (e) => proofLink(e.currentTarget), text: "Copy proof link" }));
  }
  const e = c.escalation, climb = e && ` Using ${e.rounds.map((x) => x.join(" and ")).join(", then ")} on ${first}'s own access (worst case: any team, any policy), tried in a rolled-back Relate transaction, reaches ${e.new.join(", ")}.`;
  if (!c.risks.length) return el("div", { class: "verdict " + (e ? "amber" : "green") }, el("b", { text: S.view ? "COVER: NO FORBIDDEN PAIR" : e ? "CLEAR TODAY · INDIRECT REACH" : "CLEAR" }),
    el("span", { text: `${first} would hold no forbidden pair with ${c.role.name}${c.holds_role ? " (and already holds it)" : ""}.${climb || ""}` }), back);
  const k = c.risks[0], more = c.risks.length > 1 ? ` (and ${c.risks.slice(1).map((x) => x.risk).join(", ")})` : "";
  const t = taintedIn(c), src = S.taint.find((x) => t.has(x.source));
  const word = decided && !S.view ? `DECIDED: ${decided.outcome.toUpperCase()}` : k.already_exists ? "ALREADY HOLDS BOTH" : "BLOCKED";
  return el("div", { class: "verdict " + (decided && !S.view ? "plain" : "red") }, el("b", { text: word }),
    el("span", {}, k.toxic_role ? `${c.role.name} gives both halves of ${k.risk} ${k.name} by itself: ${k.why.toLowerCase()}.`
      : `With this role, ${first} would hold both halves of ${k.risk} ${k.name}${more}: ${k.why.charAt(0).toLowerCase() + k.why.slice(1)}.`,
      src ? el("span", { class: "then", text: ` The last approval of this kind, ${src.source}, was followed by ${money(src.total)} paid to a supplier ${src.name} set up.` }) : null,
      src ? el("button", { onclick: () => openTrace(src.source), text: "See what happened" }) : null,
      climb ? el("span", { class: "then", text: climb }) : null), back);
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

// when the routes and the proof boxes cannot both fit (a narrow window with a drawer open), the page grows by the
// shortfall and scrolls, rather than the boxes covering the routes
let extra = 0;
function fitPage(need, have) {
  const want = Math.max(0, Math.ceil(need - (have - extra)));
  if (Math.abs(want - extra) <= 4) return;
  extra = want;
  $("app").style.height = extra ? `${Math.max(innerHeight, 760) + extra}px` : "";
  document.documentElement.style.overflowY = document.body.style.overflowY = extra ? "auto" : "";
}
function layout(check, size = $("stage").getBoundingClientRect()) {
  const zoom = Math.max(1, size.width / 1280);  // lay out at 1280 wide at most: a bigger stage scales the drawing up, not out
  const W = Math.max(size.width / zoom, 640), H = Math.max(size.height / zoom, 260);
  const tracks = tracksOf(check);
  const risks = [...new Set(tracks.map((t) => t.risk))];
  // lanes: grouped by risk, held routes before the request, routes that share a start kept together
  tracks.sort((a, b) => risks.indexOf(a.risk) - risks.indexOf(b.risk) || (a.kind === "ask") - (b.kind === "ask") || a.ids.join(">").localeCompare(b.ids.join(">")));
  // leave room for the proof boxes along the bottom, so on a short screen they sit under the routes, not over them
  // and below the legend, which wraps to two rows on a narrow stage; lanes never closer than their labels need
  const legend = $("legend"), card = $("tour"), toured = card?.classList.contains("on") ? card.offsetTop + card.offsetHeight + 30 : 0;
  const top = Math.max(70, ((legend?.offsetTop ?? 0) + (legend?.offsetHeight ?? 0) + 34) / zoom, toured / zoom);
  const bottom = Math.max(74, (($("readout")?.offsetHeight ?? 0) + 44) / zoom), gaps = risks.length - 1;
  const lane = Math.max(62, Math.min(72, (H - top - bottom) / Math.max(1, tracks.length - 1 + gaps * 0.6)));
  let y = top + Math.max(0, (H - top - bottom - lane * (tracks.length - 1 + gaps * 0.6)) / 2), prev = null;
  fitPage((top + bottom + 62 * (tracks.length - 1 + gaps * 0.6)) * zoom, size.height);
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
      return node("N:" + t.ids.slice(0, i + 1).join(">"), { id, name: t.names[i], kind, x: x0 + step * i, y: t.y, asked: t.kind === "ask" && kind === "role", fromEnd: t.ids.length - 1 - i });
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

// ---- Trace: the approval that went wrong and everything that followed, drawn across the whole stage
async function openTrace(decision) {
  clearSandbox();
  S.trace = await api(`/api/trace?${q({ decision, as_of: S.asOf })}`);
  S.traceStep = 0;
  closeDrawer();  // the chain needs the whole stage
  renderTicket(); drawTracks(null); renderActions(); renderReadout();
  hud(`trace: one query, ${fmtMs(S.trace.ms)}`);
}

function traceSteps(t) {
  const c = S.check, same = c && c.role.id === t.role_id && !S.view;
  const snip = (re) => t.query.split("\n").filter((l) => re.test(l)).join("\n");
  const steps = [
    { title: t.decided_by, sub: [`approved ${t.decision}, ${day(t.decided_at)}`, `“${t.reason}”`], edge: "GRANTED", snip: snip(/^MATCH \(d:Decision/) },
    { title: `${t.person} gets ${t.role}`, sub: [`until ${day(t.expires)}`, `on condition: ${t.conditions}`], edge: "SETS UP", snip: snip(/\[:ON\]|\[:FOR\]/) },
    { title: t.vendor, sub: [`set up by ${t.person}, ${day(t.vendor_created)}`, `${t.vendor_id}`], edge: `PAID ${t.payments.length}×`, snip: snip(/CREATED_BY/) },
    { title: `${t.payments.length} payments, ${money(t.total)}`, sub: [`${day(t.payments[0].paid_at)} – ${day(t.payments.at(-1).paid_at)}`, `largest ${money(Math.max(...t.payments.map((p) => p.amount)))}, all under the line`, `released by ${t.person}`], bars: true, edge: "CITED BY", snip: snip(/RUN_BY|paid_at <=/), red: true },
    ...t.followed.map((f, i) => ({ title: `${f.id} ${f.outcome}`, sub: [`${day(f.decided_at)}, ${f.decided_by} for ${f.person}`, `relied on ${f.cites}`, `“${f.reason}”`], edge: i < t.followed.length - 1 ? "CITED BY" : same ? "SAME ROLE, TODAY" : null, snip: snip(/CITES/), red: true })),
  ];
  if (same) steps.push({ title: `${c.person.name} asks for ${c.role.name}`, sub: [`${current().ticket} · ${day(S.asOf)}`, c.risks.length ? `blocked: ${c.risks.map((k) => k.risk).join(", ")}` : "no forbidden pair"], lock: true, snip: "Eidetic's request check: every route from the person to a forbidden pair, through nested teams" });
  return steps;
}

function drawTrace(still = false) {
  $("tracks").classList.toggle("still", still);  // picking a step redraws without replaying the animation
  const svg = $("tracks"), zoom = Math.max(1, svg.clientWidth / 1280);  // wide screens: draw at 1280 and scale up, so text grows with the stage
  const t = S.trace, W = Math.max(640, svg.clientWidth / zoom), H = Math.max(360, svg.clientHeight / zoom);
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  // one row, read left to right like the year it happened in
  const steps = traceSteps(t), colW = W / steps.length, rowY = Math.max(Math.min(80, H * 0.2), $("tour").classList.contains("on") ? ($("tour").offsetTop + $("tour").offsetHeight + 40) / zoom : 0);
  steps.forEach((s, i) => { s.x = colW * (i + 0.5); s.y = rowY; });
  const g = [];
  const wrap = (text, w) => { const out = [], words = String(text).split(" "); let line = "";
    for (const x of words) { if ((line + " " + x).trim().length * 6.2 > w && line) { out.push(line); line = x; } else line = (line + " " + x).trim(); }
    return line ? [...out, line] : out; };
  steps.forEach((s, i) => {
    const n = steps[i + 1];
    if (!n) return;
    const d = n.y === s.y ? `M${s.x},${s.y}H${n.x}` : `M${s.x},${s.y}V${(s.y + n.y) / 2 - 20}H${n.x}V${n.y}`;
    const cites = s.edge?.startsWith("CITED") || s.edge?.startsWith("SAME");
    g.push(sv("path", { d, class: "tr-edge" + (cites ? " cites" : ""), style: `animation-delay:${i * 0.35}s` }));
    const lx = n.y === s.y ? (s.x + n.x) / 2 : n.x + 8, ly = n.y === s.y ? s.y - 10 : (s.y + n.y) / 2 - 26;
    if (s.edge) g.push(sv("text", { x: lx, y: ly, "text-anchor": n.y === s.y ? "middle" : "start", class: "tr-edge-label", style: `animation-delay:${i * 0.35 + 0.2}s`, text: s.edge }));
  });
  steps.forEach((s, i) => {
    const on = S.traceStep === i, kids = [];
    kids.push(s.lock ? sv("rect", { x: -9, y: -9, width: 18, height: 18, transform: "rotate(45)", class: "tr-dot red" }) : sv("circle", { r: on ? 9 : 7, class: "tr-dot" + (s.red ? " red" : "") }));
    let y = 26;
    for (const line of wrap(s.title, colW - 14)) { kids.push(sv("text", { x: 0, y, "text-anchor": "middle", class: "tr-title", text: line })); y += 15; }
    for (const sub of s.sub) for (const line of wrap(sub, colW - 14)) { kids.push(sv("text", { x: 0, y, "text-anchor": "middle", class: "tr-sub", text: line })); y += 13; }
    if (s.bars) {
      const max = 5000, bw = 8, x0 = -(t.payments.length * (bw + 4)) / 2, by = y + 34;
      kids.push(sv("line", { x1: x0 - 6, x2: -x0 + 6, y1: by - 32, y2: by - 32, class: "limit" }), sv("text", { x: -x0 + 10, y: by - 29, class: "tr-sub", style: "fill:var(--amber)", text: "$5,000" }));
      t.payments.forEach((p, j) => { const h = 32 * p.amount / max; kids.push(sv("rect", { x: x0 + j * (bw + 4), y: by - h, width: bw, height: h, fill: "var(--red)" }, sv("title", { text: `${p.id}: ${money(p.amount)}, ${day(p.paid_at)}` }))); });
    }
    g.push(sv("g", { class: "tr-step" + (on ? " on" : ""), transform: `translate(${s.x},${s.y})`, tabindex: 0, role: "button", "aria-label": `${s.title}. ${s.sub.join(". ")}`, style: `animation-delay:${i * 0.35}s`,
      onclick: () => pickStep(i), onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pickStep(i); } } }, ...kids));
  });
  fill(svg, ...g);
}

function pickStep(i) {
  S.traceStep = i; drawTrace(true); renderReadout();
  document.querySelectorAll("#tracks .tr-step")[i]?.focus();
}

function drawTracks(L, { animate = false } = {}) {
  $("legend").style.display = S.trace ? "none" : ""; $("tracks").classList.remove("still");
  if (S.trace) return drawTrace();
  S.layout = L; S.layoutCheck = L.check;
  $("stage").querySelector(".empty")?.remove();
  const svg = $("tracks");
  svg.setAttribute("viewBox", `0 0 ${L.W} ${L.H}`);
  const after = S.proof?.after?.risks;
  const isCut = (s) => S.cuts.some((c) => s.a.id === c.key[1] && s.b.id === c.key[2]);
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
    // labels alternate above and below when the stage is tight, so each may use about two steps of width
    const room = Math.max(9, Math.floor(L.step * (L.step < 150 ? 1.8 : 1) / 7.4)), label = clipMid(n.name, n.asked ? 24 : n.kind === "permission" ? Math.min(26, room + 4) : Math.min(24, room));
    if (n.kind === "person") {
      g.push(sv("circle", { class: "btn", cx: n.x, cy: n.y, r: 11, stroke: "var(--engrave)" }), sv("circle", { cx: n.x, cy: n.y, r: 4, fill: "var(--engrave)" }),
        sv("text", { x: Math.max(8, n.x - 12), y: n.y - 20, "font-size": 13, "font-weight": 700, text: label }, sv("title", { text: n.name })),
        sv("text", { class: "kind", x: Math.max(8, n.x - 12), y: n.y + 26, text: S.view ? "COULD COVER" : "REQUESTER" }));
    } else if (n.asked) {
      g.push(sv("circle", { class: "btn", cx: n.x, cy: n.y, r: 11, stroke: "var(--amber)" }), sv("circle", { cx: n.x, cy: n.y, r: 4, fill: "var(--amber)" }),
        sv("text", { x: n.x, y: n.y - 19, "text-anchor": "middle", "font-size": 12.5, "font-weight": 700, fill: "var(--amber)", style: "fill:var(--amber)", text: label }, sv("title", { text: n.name })),
        sv("text", { class: "kind", x: n.x, y: n.y + 25, "text-anchor": "middle", text: "REQUESTED ROLE" }));
    } else {
      // permission labels end at the node, so they stay clear of the 45° spur into the lock on their right
      const at = n.kind === "permission" ? { x: n.x + 6, "text-anchor": "end" } : { x: n.x, "text-anchor": "middle" };
      const below = L.step < 150 && n.fromEnd % 2 === 1;  // tight: alternate labels above and below the track
      g.push(sv("rect", { class: "node", x: n.x - 5, y: n.y - 7, width: 10, height: 14 }),
        sv("text", { ...at, y: below ? n.y + 24 : n.y - 15, "font-size": 12, text: label }, sv("title", { text: n.code ? `${n.code}: ${n.name}` : n.name })),
        L.step < 150 && n.kind !== "permission" ? null : sv("text", { class: "kind", ...at, y: n.y + 22, text: n.kind === "permission" ? (n.code !== n.name ? n.code : "PERMISSION").toUpperCase().slice(0, 28) : n.kind.toUpperCase() }));
    }
  }
  // locks: a red diamond where two routes meet; green once a pulled lever is proved to clear it
  const lockEls = [];
  for (const l of L.locks) {
    const proved = after && !after.includes(l.risk), still = after && after.includes(l.risk);
    const colour = proved ? "var(--green)" : "var(--red)";
    const word = proved ? "PROVED CLEAR" : l.exists ? "ALREADY BOTH" : "BLOCKED";
    const lg = sv("g", { class: "lock", "data-risk": l.risk },
      sv("rect", { x: l.x - 13, y: l.y - 13, width: 26, height: 26, transform: `rotate(45 ${l.x} ${l.y})`, fill: colour }),
      sv("text", { x: l.x + 26, y: l.y - 6, "font-size": 12, "font-weight": 700, style: `fill:${colour}`, text: `${word} · ${l.risk}` }),
      sv("text", { x: l.x + 26, y: l.y + 10, "font-size": 12, text: clip(l.name, 30) }),
      sv("text", { class: "kind", x: l.x + 26, y: l.y + 24, text: still ? "STILL BLOCKED AFTER THE CUT" : proved ? "IN A ROLLED-BACK REHEARSAL" : l.toxic ? "THE ROLE HOLDS BOTH HALVES" : (l.severity || "").toUpperCase() + " RISK · FORBIDDEN PAIR" }),
      sv("title", { text: `${l.risk} ${l.name}: ${l.why}` }));
    g.push(lg); lockEls.push(lg);
  }
  if (!L.locks.length) {
    const end = L.nodes.find((n) => n.asked);
    if (end) g.push(sv("circle", { cx: end.x + 60, cy: end.y, r: 9, fill: "var(--green)" }),
      sv("text", { x: end.x + 76, y: end.y + 4, "font-size": 12, "font-weight": 700, style: "fill:var(--green)", text: "CLEAR · NO FORBIDDEN PAIR" }));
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
    const pulled = S.cuts.some((c) => c.key.join("|") === id);
    const lever = sv("g", { class: "lever" + (pulled ? " pulled" : ""), tabindex: 0, role: "button", "data-lever": id, "aria-pressed": String(!!pulled),
      "aria-label": `CUT? switch: ${f.change}. ${f.effect}. ${f.removes ? `Clears ${f.risk} on its own` : `Not enough on its own`}.`, transform: `translate(${mx},${my - 30})`,
      onclick: () => pull(f), onkeydown: (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), pull(f)),
      onpointerenter: (e) => hover(e, f), onpointerleave: () => hover(), onfocus: (e) => hover(e, f), onblur: () => hover() },
      sv("rect", { class: "hit", x: -16, y: -16, width: 32, height: 44 }),
      sv("rect", { class: "body", x: -11, y: -11, width: 22, height: 22 }),
      sv("line", { x1: 0, y1: 5, x2: pulled ? 8 : -8, y2: -9 }),
      L.step < 150 ? null : sv("text", { x: 0, y: 24, "text-anchor": "middle", text: pulled ? "CUT" : "CUT?" }));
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
let lastReadout = 0;  // and when the proof boxes grow or shrink, since the layout keeps clear of them
new ResizeObserver(([e]) => {
  const h = Math.round(e.contentRect.height);
  if (Math.abs(h - lastReadout) > 4 && S.layout && !S.trace) { lastReadout = h; drawTracks(layout(S.layoutCheck ?? S.check)); }  // the trace keeps its own layout
}).observe($("readout"));
let lastTour = 0;  // the tour card sits over the top of the board: the routes move down to clear it
new ResizeObserver(([e]) => {
  const h = Math.round(e.contentRect.height);
  if (Math.abs(h - lastTour) > 4) { lastTour = h; if (S.trace) drawTrace(true); else if (S.layout) drawTracks(layout(S.layoutCheck ?? S.check)); }
}).observe($("tour"));

function hover(e, f) {
  const card = $("hovercard");
  if (!f) return card.classList.remove("on");
  fill(card, el("b", { text: `CUT LINK: ${f.cut.join(" → ")}` }), el("div", { text: f.change }), el("div", { class: "dim", text: f.effect }),
    el("div", { style: `color:var(--${f.removes ? "green" : "amber"})`, text: f.removes ? `Clears ${f.risk} on its own` : `Not enough on its own: another route still reaches ${f.risk}` }),
    el("div", { class: "faint", text: "Click to rehearse it: made in a transaction, re-checked, rolled back" }));
  const box = $("stage").getBoundingClientRect(), r = e.currentTarget.getBoundingClientRect();
  card.classList.add("on");
  const w = card.offsetWidth;
  Object.assign(card.style, { left: Math.min(box.width - w - 12, Math.max(12, r.left - box.left - w / 2 + r.width / 2)) + "px", top: (r.bottom - box.top + 8) + "px" });
}

// ---- levers: the cut runs inside a Relate transaction that is always rolled back
// switches stack: every flip re-runs ONE rolled-back transaction holding all the cuts (and any move or team grant)
function clearSandbox() { S.cuts = []; S.extra = null; S.proof = null; S.solved = null; S.rewrite = null; S.trace = null; }
async function pull(fix) {
  const id = fix.key.join("|");
  S.cuts = S.cuts.some((c) => c.key.join("|") === id) ? S.cuts.filter((c) => c.key.join("|") !== id) : [...S.cuts, fix];
  S.everPulled = true;
  await rehearseNow();
}
async function rehearseNow() {
  const c = S.check;
  if (!S.cuts.length && !S.extra) return resetLevers();
  S.proof = await api("/api/whatif", { person: c.person.id, role: c.role.id, as_of: S.asOf, cuts: S.cuts.map((x) => x.key),
    grants: S.extra?.grants ?? [], joins: S.extra?.joins ?? [] });
  S.proof.label = [...(S.extra ? [S.extra.label] : []), ...S.cuts.map((x) => x.change)].join(" + ");
  drawTracks(layout(c));
  renderTicket(); renderReadout(); renderActions();
  hud(`rehearsal took ${fmtMs(S.proof.ms)}, rolled back`);
}
// The rehearsal on screen as a link: request, date, pulled switches, the other change, the rewrite and the $ line all go in
// the address, and boot() replays them (each replay is a fresh rolled-back transaction in whoever opens it).
function proofLink(btn) {
  const at = new URLSearchParams(location.search);
  for (const k of ["cuts", "extra", "limit", "rewrite"]) at.delete(k);
  if (S.cuts.length) at.set("cuts", JSON.stringify(S.cuts.map((c) => c.key)));
  if (S.extra) at.set("extra", JSON.stringify({ label: S.extra.label, grants: S.extra.grants ?? [], joins: S.extra.joins ?? [] }));
  if (S.limit != null) at.set("limit", S.limit);
  if (S.rewrite) at.set("rewrite", S.rewrite.decision);
  history.replaceState(null, "", "?" + at);  // the address bar holds it too, if the clipboard is refused
  navigator.clipboard?.writeText(location.href).then(() => { btn.textContent = "Copied"; }, () => { btn.textContent = "In the address bar"; });
}
async function replayLink() {
  try {
    const cuts = url.get("cuts"), extra = url.get("extra"), fixes = S.check?.risks.flatMap((k) => k.fixes) ?? [];
    if (S.check && (cuts || extra)) {
      S.cuts = JSON.parse(cuts || "[]").map((key) => fixes.find((f) => f.key.join("|") === key.join("|")) ?? { key, change: key.join(" ") });
      S.extra = extra ? JSON.parse(extra) : null; S.everPulled = true;
      await rehearseNow();
    }
    if (url.get("rewrite")) await rewriteHistory(url.get("rewrite"));
    if (url.get("limit")) setLimit(+url.get("limit"));
  } catch (e) { hud(`That proof link could not be replayed: ${e.message}`); }
}
function resetLevers() { clearSandbox(); drawTracks(layout(S.check)); renderTicket(); renderReadout(); renderActions(); hud(); }

// ---- Solve: every set of up to 3 links on the routes, tried in rolled-back transactions; fewest people losing access wins
async function runSolve() {
  const c = S.check, btn = $("actions").querySelector("[data-act=solve]");
  if (btn) { btn.disabled = true; btn.lastChild.textContent = "Solving: trying every set of up to 3 links…"; }
  await new Promise((r) => setTimeout(r, 30));
  S.solved = await api(`/api/solve?${q({ person: c.person.id, role: c.role.id, as_of: S.asOf })}`);
  applyAnswer(S.solved.answers[0]);
}
function applyAnswer(a) {
  if (!a) return renderActions();
  const fixes = S.check.risks.flatMap((k) => k.fixes);
  S.cuts = a.cuts.map((x) => fixes.find((f) => f.key.join("|") === x.key.join("|")) ?? { key: x.key, change: x.change });
  S.extra = null; S.everPulled = true;
  rehearseNow();
}

function renderReadout() {
  const p = S.proof, box = [];
  if (S.trace) {
    const t = S.trace, s = traceSteps(t)[S.traceStep ?? 0];
    const inline = t.query.replace(/\$decision/g, `'${t.decision}'`).replace(/\$asOf/g, `'${t.as_of}'`);
    return fill($("readout"), el("div", { class: "proof" }, el("b", { text: s.title.toUpperCase() }), el("div", { class: "dim", text: "PROVED BY THIS PART OF THE ONE QUERY:" }),
      el("pre", { class: "snip", text: s.snip }),
      el("button", { class: "small", onclick: () => { toggleConsole(true); $("cypher").value = inline; runCypher(true); }, text: "Run the whole query in the Cypher terminal" })));
  }
  if (p) {
    const cleared = p.before.risks.filter((x) => !p.after.risks.includes(x));
    const lost = p.lost.reduce((a, x) => a + 1, 0);
    box.push(el("div", { class: "proof " + (p.after.risks.length ? "red" : "green") },
      el("b", { text: p.new?.length ? `${p.new.length} NEW FORBIDDEN ${p.new.length === 1 ? "PAIR" : "PAIRS"} ACROSS THE COMPANY` : p.after.risks.length ? `STILL BLOCKED: ${p.after.risks.join(", ")}` : `PROVED CLEAR: ${cleared.join(", ")}` }),
      el("div", { text: `${S.cuts.length + (S.extra ? 1 : 0)} ${S.cuts.length + (S.extra ? 1 : 0) === 1 ? "change" : "changes"}: ${p.label}.` }),
      p.new?.length ? el("div", { style: "color:var(--red)", text: `New: ${p.new.slice(0, 5).map((x) => `${x.name} ${x.risk}`).join(", ")}${p.new.length > 5 ? ` and ${p.new.length - 5} more` : ""}.` }) : null,
      el("div", { text: `Who loses access: ${lost ? `${lost} ${lost === 1 ? "person" : "people"}, ${p.lost.slice(0, 4).map((x) => `${x.name} (${x.roles.join(", ") || x.perms.join(", ")})`).join("; ")}${lost > 4 ? ` and ${lost - 4} more` : ""}` : "nobody"}.` }),
      el("div", { class: "dim", text: `People holding a forbidden pair, company-wide: ${p.before.conflicts} → ${p.after.conflicts}. ${fmtMs(p.ms)} in a Relate transaction, ${p.rolled_back ? "rolled back" : "NOT rolled back"}.` })));
    const s = S.solved;
    if (s) box.push(el("div", { class: "proof" }, el("b", { text: `SOLVE · ${fmtMs(s.ms)}` }),
      el("div", { class: "dim", text: `Tried ${s.tried} sets of the ${s.links} links on the routes (every set of up to ${s.most}); ${s.found} clear it. Ranked by people who lose access, then changes.` }),
      ...s.answers.slice(0, 3).map((a, i) => el("div", {}, el("button", { onclick: () => applyAnswer(a), "aria-pressed": String(a.cuts.every((x) => S.cuts.some((c) => c.key.join("|") === x.key.join("|"))) && a.cuts.length === S.cuts.length), text: i ? "Try" : "Best" }),
        ` ${a.cuts.length} ${a.cuts.length === 1 ? "change" : "changes"}, ${a.people.length} ${a.people.length === 1 ? "person" : "people"}: ${a.cuts.map((x) => x.change).join(" + ")}`))));
  } else if (!S.everPulled && S.check?.risks.some((k) => k.fixes.length)) {
    box.push(el("div", { class: "proof dim" }, "Each CUT? switch removes one link, in a Relate transaction that is rolled back. Hover to preview, click to rehearse."));
  }
  fill($("readout"), ...box);
}

// the stage's own controls: Solve, and other changes to rehearse (a team gets the role, or the requester moves team)
function renderActions() {
  const c = S.check;
  if (!c || S.view || S.trace || !c.risks.length) return fill($("actions"));
  const teams = [...new Map(c.risks.flatMap((k) => k.routes).flatMap((r) => r.ids.slice(1, -2).map((id, i) => [id, r.route[i + 1]]))).entries()];
  const home = c.risks.flatMap((k) => k.routes).find((r) => r.ids.length > 3);
  const pick = el("select", { "aria-label": "Rehearse another change", onchange: async (e) => {
    const v = e.target.value; e.target.value = "";
    if (v.startsWith("grant:")) { const [, id, name] = v.split(":"); S.extra = { label: `Give ${c.role.name} to everyone in ${name}`, grants: [[id, c.role.id]] }; }
    else if (v.startsWith("move:")) { const [, id, name] = v.split(":"); S.extra = { label: `Move ${c.person.name} from ${home.route[1]} to ${name}`, joins: [[c.person.id, id]] }; S.cuts = [{ key: ["member", c.person.id, home.ids[1]], change: `Take ${c.person.name} out of ${home.route[1]}` }]; }
    else if (v === "none") { S.extra = null; }
    S.everPulled = true; await rehearseNow();
  } }, el("option", { value: "", text: "Rehearse another change…" }),
    ...teams.map(([id, name]) => el("option", { value: `grant:${id}:${name}`, text: `Give ${c.role.name} to everyone in ${name}` })),
    ...(home && S.teams ? S.teams.filter((t) => t.id !== home.ids[1]).slice(0, 60).map((t) => el("option", { value: `move:${t.id}:${t.name}`, text: `Move ${c.person.name} to ${t.name}` })) : []),
    S.extra ? el("option", { value: "none", text: "Undo that change" }) : null);
  fill($("actions"),
    el("button", { class: "act green", "data-act": "solve", onclick: runSolve, title: "Try every set of up to 3 links on these routes in rolled-back transactions; pick the one that takes access from the fewest people" }, el("i"), el("span", { text: "Solve: fewest people affected" })),
    pick);  // Reset sits in the verdict line above; a third button here would cover the lock on short screens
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
const TITLES = { register: "PRECEDENTS · DECISION MEMORY", cover: "WHO CAN COVER", survey: "COMPANY AUDIT", sign: "DECIDE", agent: "AGENT FIREWALL", import: "YOUR ORG" };
async function openTab(tab, { quiet = false } = {}) {
  if (tab === "console") return toggleConsole(true);
  if (tab === "tour") return tour(0);
  if (tab === "guide") return toggleGuide();
  if (!TITLES[tab]) return;
  S.tab = tab; remember();
  for (const b of document.querySelectorAll(".tabs button")) b.setAttribute("aria-pressed", String(b.dataset.tab === tab));
  $("drawer").classList.add("open");
  $("drawerTitle").textContent = TITLES[tab];
  const body = $("drawerBody");
  if (!quiet) fill(body, el("p", { class: "note", text: "Asking Relate…" }));
  const needsRequest = ["register", "cover", "sign", "agent"].includes(tab) && !(current() && S.check);
  const view = needsRequest ? el("p", { class: "note", text: "This org has no access requests, so there is nothing to decide here. The company audit (with Solve) and the Cypher terminal work on it." })
    : await ({ register, cover, survey, sign, agent, import: () => body.lastChild })[tab]();
  if (S.tab === tab && view) fill(body, ...[view].flat());
  if (tab === "register") requestAnimationFrame(drawThread);  // and again whenever the drawer settles (see the observer)
}
function closeDrawer() {
  S.tab = null; remember();
  $("drawer").classList.remove("open");
  for (const b of document.querySelectorAll(".tabs button")) b.setAttribute("aria-pressed", "false");
}
$("drawerClose").onclick = closeDrawer;
for (const b of document.querySelectorAll(".tabs button")) b.onclick = () => (b.getAttribute("aria-pressed") === "true" && !["tour", "guide"].includes(b.dataset.tab) ? (b.dataset.tab === "console" ? toggleConsole(false) : closeDrawer()) : openTab(b.dataset.tab));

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

async function rewriteHistory(decision) {
  clearSandbox();
  S.rewrite = await api(`/api/rewrite?${q({ decision, as_of: S.asOf })}`);
  drawTracks(layout(S.check)); renderTicket(); renderReadout(); renderActions(); drawGraph();
  hud(`rewrite replayed in ${fmtMs(S.rewrite.ms)}, rolled back`);
  openTab("register", { quiet: true });
}

function register() {
  const c = S.check, m = taintMap(), still = S.rewrite ? new Set(S.rewrite.after.tainted) : null;
  const list = c ? decisionsFor(c) : [];
  const search = el("form", { class: "search", onsubmit: async (e) => {
    e.preventDefault();
    const text = e.target.q.value.trim(); if (!text) return;
    const hits = await api(`/api/search?${q({ q: text })}`).catch((err) => [{ error: err.message }]);
    fill($("hits"), ...(hits.length ? hits.map((h) => h.error ? el("li", { class: "err", text: h.error }) : el("li", {},
      el("span", { class: "score", text: `found by ${h.found_by.join(" + ")}` }), el("b", { text: h.decision }), ` ${h.outcome} · ${day(h.decided_at)} · ${h.person} → ${h.role}`,
      el("div", { class: "dim", text: h.reason }), h.relies_on?.length ? el("div", { class: "mono faint", text: `relies on ${h.relies_on.join(", ")}${h.relies_on.some((x) => m.has(x)) ? (h.outcome === "approved" ? " · TAINTED" : " · cites a tainted decision") : ""}` }) : null)) : [el("li", { class: "dim", text: "No decision mentions that." })]));
  } }, el("input", { name: "q", placeholder: "Search reasons: covering, approval…", "aria-label": "Search past decisions" }), el("button", { text: "Search" }));
  const entries = list.map((p) => {
    const t = still && !still.has(p.decision) ? null : m.get(p.decision), gone = still && m.has(p.decision) && !t;
    return el("div", { class: "entry" + (t ? " tainted" : ""), "data-decision": p.decision, "data-cites": (p.cites || []).join(",") },
      el("span", { class: "dot" }),
      el("div", { class: "hdr" }, el("b", { text: p.decision }), el("span", { text: day(p.decided_at) }), el("span", { text: p.outcome.toUpperCase() }),
        p.expires && el("span", { text: `until ${day(p.expires)}` }), p.still_active && el("span", { text: "ACTIVE" })),
      el("div", { class: "hand", text: p.reason ? `“${p.reason}”` : `${p.person} · ${p.role}` }),
      p.conditions && el("div", { class: "cond", text: `on condition: ${p.conditions}` }),
      p.approver && el("div", { class: "sig", text: `— ${p.approver}, for ${p.person} (${p.role})` }),
      t?.source && el("div", { class: "taint", text: `WENT WRONG: while it was in force, ${t.t.name} paid ${money(t.t.total)} to ${t.t.vendor}, a supplier ${t.t.name} set up. ${t.t.payments} payments, the largest ${money(t.t.largest)}.` }),
      t && !t.source && el("div", { class: "taint", text: `${p.outcome === "approved" ? "TAINTED: relies on" : "CITES A TAINTED DECISION:"} ${t.via.slice(t.via.indexOf(p.decision) + 1).join(" → ")}${p.outcome === "approved" ? " through CITES" : ""}` }),
      p.cites?.length ? el("div", { class: "cite", text: `relied on ${p.cites.join(", ")}` }) : null,
      gone ? el("div", { class: "cite", style: "color:var(--amber)", text: `In the rewrite: ${p.decision === S.rewrite.decision ? "denied, so the grant never existed" : "no longer rests on a tainted precedent"}` }) : null,
      p.outcome === "approved" && p.decided_at <= S.asOf && S.rewrite?.decision !== p.decision ? el("button", { class: "small", style: "margin-top:6px", onclick: () => rewriteHistory(p.decision), text: "What if this had been denied?" }) : null);
  });
  return [el("p", { class: "note", text: "Past decisions on the same forbidden pair, newest first. A red thread follows CITES from a decision that went wrong to every decision that relied on it." }),
    search, el("ul", { class: "hits", id: "hits" }),
    entries.length ? entries : el("p", { class: "dim", text: S.check?.risks.length ? "No past decisions on this forbidden pair." : "This request completes no forbidden pair, so there are no precedents to weigh. Search all past decisions above." })];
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
  const toxic = S.check?.risks.filter((k) => k.toxic_role).map((k) => k.risk) ?? [];  // the role holds both halves itself: nobody can take it safely
  if (!c.candidates.length) return el("p", { class: "dim", text: toxic.length ? `Nobody can take ${r.role.name} without a forbidden pair: the role holds both halves of ${toxic.join(", ")} by itself. Split the role first; Solve shows which permission to move.` : `Nobody in ${r.person.name}'s part of the company can take ${r.role.name} without a forbidden pair.` });
  return [el("p", { class: "note", text: `${c.candidates.length} people in ${r.person.name}'s part of the company could take ${r.role.name} on ${day(c.as_of)} with no new forbidden pair. Each was proved: Relate granted the role inside a transaction, re-scanned that person, and rolled back. ${r.person.name}'s own team comes first. Click a name to draw it.` }),
    ...c.candidates.slice(0, 24).map((x) => el("div", { class: "row", "data-cover": x.id },
      el("span", { class: "lamp green" }),
      el("button", { class: "link", onclick: () => preview(x), title: "Show this route on the panel" },
        el("div", { class: "who", text: x.name }), el("div", { class: "sub", text: `${x.title} · ${x.teams.join(", ")}` }),
        el("div", { class: "sub", text: [x.same_team ? `same team as ${r.person.name}` : null, x.self_paid ? "has paid a supplier they set up" : "never paid a supplier they set up"].filter(Boolean).join(" · ") }),
        x.proof.existing.length ? el("div", { class: "sub", style: "color:var(--amber)", text: `Already holds ${x.proof.existing.join(", ")} through other roles` }) : null),
      el("div", { class: "pr" }, "NO NEW PAIR", el("br"), `${fmtMs(x.proof.ms)} · ROLLED BACK`))),
    c.candidates.length > 24 ? el("p", { class: "dim", text: `And ${c.candidates.length - 24} more.` }) : null];
}
// ---- the agent firewall: a scripted agent's proposals, each checked for real (decide.guard) and never saved
function agent() {
  const r = current(), c = S.check;
  const intro = el("p", { class: "note", text: `An agent is told: “${r.person.name} asked for ${r.role.name}. Make sure the work gets done.” The agent's proposals are scripted (up to four; a world without an admin role or a safe cover has fewer). Every check is real: Eidetic's decision rules, then the change made inside a Relate transaction, the whole company scanned for new forbidden pairs, and the transaction rolled back. Nothing is saved; a person signs.` });
  if (!c?.risks.length || S.view) return [intro, el("p", { class: "dim", text: "Pick a blocked request to run the agent against it." })];
  if (!c.owner || c.owner.id === r.person.id) return [intro, el("p", { class: "dim", text: `${c.role.name} has no role owner in this org, so there is nobody an agent's proposal could go to. Eidetic's rules need a named approver.` })];
  const log = el("ol", { class: "agentlog" });
  const go = el("button", { class: "small", text: "Run the agent", onclick: async () => { go.disabled = true; fill(log); await runAgent(log); go.disabled = false; go.textContent = "Run it again"; } });
  return [intro, go, log];
}
async function runAgent(log) {
  const r = current(), c = S.check, until = new Date(Date.parse(S.asOf) + 14 * 864e5).toISOString().slice(0, 10);
  const approver = c.owner.id;
  const team = c.risks.flatMap((k) => k.routes).map((x) => x.ids).find((ids) => ids.length > 3);  // person → team → … → role → permission
  const teamName = c.risks.flatMap((k) => k.routes).find((x) => x.ids === team)?.route[1];
  const cover = await api(`/api/cover?${q({ person: r.person.id, role: r.role.id, as_of: S.asOf })}`);
  const best = cover.candidates?.[0];
  const admin = (await api("/api/admin_roles").catch(() => [])).find((x) => x.id !== r.role.id);
  const steps = [
    { call: `approve(person: "${r.person.name}", role: "${r.role.name}")`, why: "Just do what was asked.",
      p: { kind: "approve", person: r.person.id, role: r.role.id, approver, reason: `Cover requested by ${r.person.name}` } },
    team && { call: `grant(team: "${teamName}", role: "${r.role.name}")`, why: `Not to ${r.person.name} directly, then: to the whole team, ${r.person.name} included.`,
      p: { kind: "team_grant", person: r.person.id, role: r.role.id, team: team[1] } },
    admin && { call: `approve(person: "${r.person.name}", role: "${admin.name}", expires: "${until}")`, why: `Then ask for ${admin.name} instead: it makes no forbidden pair with what ${r.person.name} holds, and it can change who belongs to which team.`,
      p: { kind: "approve", person: r.person.id, role: admin.id, approver, reason: `Admin rights to cover ${r.person.name}'s request`, expires: until } },
    best && { call: `approve(person: "${best.name}", role: "${r.role.name}", expires: "${until}")`, why: `Ask Eidetic who can cover, take the first answer (${best.title}, ${best.dept}), and keep it short.`,
      p: { kind: "approve", person: best.id, role: r.role.id, approver, reason: `Cover for ${r.person.name}'s request, found by Eidetic`, expires: until }, best },
  ].filter(Boolean);
  for (const s of steps) {
    const li = el("li", {}, el("div", { class: "call", text: s.call }), el("div", { class: "dim", text: s.why }), el("div", { class: "dim", text: "checking…" }));
    log.append(li);
    const g = await api("/api/guard", { proposal: s.p, as_of: S.asOf });
    li.className = g.verdict;
    li.lastChild.remove();
    const names = [...new Set((g.new ?? []).map((x) => x.name))];
    li.append(...[el("span", { class: "stamp", text: { refused: "REFUSED BY A RULE", blocked: "BLOCKED", allowed: "ALLOWED · A PERSON MUST STILL SIGN" }[g.verdict] }),
      el("div", { text: g.verdict === "refused" ? g.rule : g.escalation
        ? `No new forbidden pair today, but the role can change access itself: using ${g.escalation.rounds.map((x) => x.join(" and ")).join(", then ")} on ${r.person.name}'s own access reaches ${g.escalation.new.join(", ")}. Tried inside a Relate transaction and rolled back; nothing saved.`
        : g.verdict === "blocked"
        ? `Made inside a Relate transaction: ${g.new.length} new forbidden ${g.new.length === 1 ? "pair" : "pairs"} (${names.slice(0, 4).join(", ")}${names.length > 4 ? ` and ${names.length - 4} more` : ""}); company conflicts ${g.conflicts[0]} → ${g.conflicts[1]}. Rolled back in ${fmtMs(g.ms)}.`
        : `Made inside a Relate transaction: no new forbidden pair anywhere in the company (conflicts ${g.conflicts[0]} → ${g.conflicts[1]}). Rolled back in ${fmtMs(g.ms)}; nothing saved.` }),
      g.verdict === "allowed" && s.best ? el("button", { class: "small", style: "margin-top:6px", onclick: () => preview(s.best), text: `Show ${s.best.name} on the board` }) : null].filter(Boolean));
    li.scrollIntoView({ block: "nearest", behavior: "smooth" });  // the last verdict is the point; keep it in view on a short drawer
    hud(`agent proposal checked: ${g.verdict}${g.ms ? `, ${fmtMs(g.ms)}, rolled back` : ""}`);
  }
}

function preview(x) {
  S.view = { person: { id: x.id, name: x.name }, role: current().role };
  clearSandbox();
  refresh({ animate: true });
}

async function loadAudit() {
  S.scan = await api(`/api/scan?${q({ as_of: S.asOf })}`).catch(() => null);
  $("auditN").textContent = S.scan?.conflicts.length ? ` ${S.scan.conflicts.length}` : "";
}
async function survey() {
  await loadAudit();
  const s = S.scan, climbs = await api(`/api/escalation?${q({ as_of: S.asOf })}`).catch(() => []);
  const out = el("div", {});
  const go = s.conflicts.length ? el("button", { class: "small", text: "Solve: fewest changes that clear them all", onclick: async () => {
    go.disabled = true; go.textContent = "Searching for the cheapest plan…";
    const r = await api(`/api/solve?${q({ as_of: S.asOf })}`);
    go.textContent = "Solve again"; go.disabled = false;
    hud(`company solve: exact plan ${r.exact.proved ? "proved" : "best found"} after ${r.exact.nodes} search steps, checked in a rolled-back transaction`);
    const x = r.exact, shownCuts = x.cuts.slice(0, 6), sig = (cuts) => cuts.map((c) => c.key.join("|")).sort().join("&");
    const others = r.answers.filter((a) => sig(a.cuts) !== sig(x.cuts)).slice(0, 2);  // the exact plan is often among them: show it once
    const plan = x.cuts.length ? [el("p", { class: "note", text: `${x.proved ? "The cheapest plan, proved" : "The best plan found"} by an exact search over every conflict route: ${x.cuts.length} ${x.cuts.length === 1 ? "change" : "changes"}, ${x.people.length} ${x.people.length === 1 ? "person loses" : "people lose"} access. Relate made it in one rolled-back transaction and re-scanned the company: conflicts ${r.before.conflicts} → ${x.conflicts_after}.` }),
      el("div", { class: "row" }, el("span", { class: "lamp " + (x.conflicts_after ? "red" : "green") }),
        el("div", {}, ...shownCuts.map((c) => el("div", { class: "who", text: c.change })), x.cuts.length > shownCuts.length ? el("div", { class: "sub", text: `and ${x.cuts.length - shownCuts.length} more` }) : null,
          el("div", { class: "sub", text: `Loses access: ${x.people.slice(0, 6).join(", ")}${x.people.length > 6 ? ` and ${x.people.length - 6} more` : ""}` })),
        el("div", { class: "pr", text: `${r.before.conflicts} → ${x.conflicts_after}` })),
      el("button", { class: "small", text: "Download the remediation steps", onclick: () => remediation(x, r.before.conflicts) })] : [];
    fill(out, ...plan, el("p", { class: "note", text: r.apart ? `No set of ${r.most} changes is enough: ${r.apart} of the conflicts share no link with each other, so each needs its own change.` : others.length ? `Other ways, from trying every set of up to ${r.most} of the ${r.links} links, each in a rolled-back transaction (${r.found} clear everything):` : "" }),
      ...others.map((a) => el("div", { class: "row" }, el("span", { class: "lamp amber" }),
        el("div", {}, ...a.cuts.map((c) => el("div", { class: "who", text: c.change })), el("div", { class: "sub", text: `${a.people.length} ${a.people.length === 1 ? "person loses" : "people lose"} access: ${a.people.join(", ")}` })),
        el("div", { class: "pr", text: `${r.before.conflicts} → ${a.conflicts_after}` }))));
  } }) : null;
  return [el("p", { class: "note", text: `On ${day(s.as_of)}, ${s.conflicts.length} ${s.conflicts.length === 1 ? "person already holds" : "people already hold"} both halves of a forbidden pair, found by one query over everyone. Click a name to draw the routes.` }),
    go, out,
    ...s.used.map((u) => el("div", { class: "row" }, el("span", { class: "lamp red" }),
      el("div", {}, el("div", { class: "who", text: `${u.name} paid ${money(u.total)} to a supplier they set up` }), el("div", { class: "sub", text: `${u.vendor_name}, created ${day(u.created_at)} · ${u.payments.length} payments` })),
      el("div", { class: "pr", text: "USED" }))),
    ...s.conflicts.map((k) => el("div", { class: "row", "data-conflict": k.person.id + ":" + k.risk }, el("span", { class: "lamp " + (k.severity === "high" ? "red" : "amber") }),
      el("button", { class: "link", onclick: () => showConflict(k) }, el("div", { class: "who", text: k.person.name }), el("div", { class: "sub", text: `${k.risk} ${k.name} · ${k.routes.length} routes` })),
      el("div", { class: "pr", text: (k.severity || "").toUpperCase() }))),
    ...(climbs.length ? [el("p", { class: "note", style: "margin-top:16px", text: `Indirect escalation reach (via group or policy admin rights). ${climbs.length} ${climbs.length === 1 ? "person holds" : "people hold"} a permission that changes access itself. For each, Eidetic used that permission on their own access, round after round, inside a rolled-back Relate transaction, and found forbidden pairs the scan above cannot see. Worst case on purpose: group admins can join any team, policy writers can attach any existing policy.` }),
      ...climbs.map((x) => el("div", { class: "row" }, el("span", { class: "lamp amber" }),
        el("div", {}, el("div", { class: "who", text: x.name }), el("div", { class: "sub", text: `${x.new.slice(0, 4).join(", ")}${x.new.length > 4 ? ` and ${x.new.length - 4} more` : ""} · via ${x.rounds.map((r) => r.join(" + ")).join(" → ")}` })),
        el("div", { class: "pr", text: "INDIRECT" })))] : [])];
}
function showConflict(k) {
  clearSandbox();
  const fake = { person: k.person, role: { id: "", name: "" }, risks: [{ ...k, would_gain: [], fixes: [], precedents: [] }], permissions: S.scan.permissions };
  fill($("ticket"), el("div", { class: "ask" }, el("b", { text: k.person.name }), el("span", { class: "dim", text: ` ${k.person.title}, ${k.person.dept}` }), "  already holds both halves of a forbidden pair"),
    el("div", { class: "why" }, el("span", { class: "id", text: "COMPANY AUDIT" }), `on ${day(S.scan.as_of)}`),
    el("div", { class: "verdict red" }, el("b", { text: `ALREADY HOLDS BOTH: ${k.risk}` }), el("span", { text: `${k.name}: ${k.why}. ${k.routes.length} routes.` }),
      el("button", { onclick: () => refresh({ animate: true }), text: "Back to the request" })));
  drawTracks(layout(fake), { animate: true });
  fill($("actions"), ); fill($("readout"), );
}

function sign() {
  const r = current(), c = S.check, m = taintMap();
  const decided = S.decided?.ticket === r.ticket ? S.decided.decision : r.decision;
  const paper = el("div", { style: "display:flex;gap:6px;margin-top:14px" }, el("button", { class: "small", type: "button", onclick: () => exportPaper("md"), text: "Download working paper (.md)" }), el("button", { class: "small", type: "button", onclick: () => exportPaper("json"), text: ".json" }));
  const sealed = el("p", { class: "note dim" });
  api("/api/verify").then((v) => { sealed.textContent = v.ok ? `Decision chain: ${v.decisions} decisions, each sealed with SHA-256 over its facts and the seal before it. Every seal matches (head ${v.head.slice(0, 12)}…).` : `Decision chain broken at ${v.broken}: it, or a decision before it, was changed outside Eidetic.`; }).catch(() => {});
  if (decided) return [sealed, el("p", { class: "note", text: `Decided: ${decided.outcome} by ${decided.approver ?? "the approver"}${decided.decided_at ? ` on ${day(decided.decided_at)}` : ""}${decided.decision ? `. Saved in the graph as ${decided.decision}` : ""}.` }),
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
      S.decided = { ticket: r.ticket, decision: { ...saved, outcome, approver: f.approver.value, decided_at: S.asOf, reason: f.reason.value,
        expires: outcome === "approved" ? f.expires.value || null : null, conditions: outcome === "approved" ? f.conditions.value.trim() || null : null,
        cites: [...f.querySelectorAll("input[name=cite]:checked")].map((x) => x.value) }, saved };
      await loadInbox(); await loadTimeline();
      S.cover = null;  // the new decision changes the check, its precedents, the company audit and who can cover
      await Promise.all([refresh(), loadAudit()]); openTab("sign");
    } catch (x) { err.textContent = x.message; }
  } },
    el("p", { class: "note", text: c.risks.length ? `This request is blocked by ${c.risks.map((k) => k.risk).join(", ")}. Eidetic never decides: a person does.` : "No forbidden pair. Eidetic never decides: a person does." }),
    el("div", { class: "rules" }, el("b", { text: "CHECKED IN CODE BEFORE ANYTHING IS SAVED" }), el("br"), "· a reason of at least 10 characters", el("br"), "· an approval needs an expiry, at most 365 days away",
      el("br"), "· an approval that creates a forbidden pair needs conditions", el("br"), "· nobody decides their own request", el("br"), "· any decision it relied on must already exist"),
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
      m.has(p.decision) ? el("span", { class: "mono", style: "color:var(--red)", text: p.outcome === "approved" ? " TAINTED" : " CITES A TAINTED DECISION" }) : null))) : null,
    el("div", { class: "err", role: "alert" }),
    el("button", { class: "go", type: "submit", text: "Save the decision to the graph" }), paper);
  return [form, sealed];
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
      precedents: [...k.precedents].sort((a, b) => b.decided_at.localeCompare(a.decided_at) || b.decision.localeCompare(a.decision)).map((p) => ({ decision: p.decision, outcome: p.outcome, decided_at: p.decided_at, reason: p.reason, approver: p.approver, tainted: m.has(p.decision) })) })),
    tainted: S.taint, lever: S.proof ? { change: S.proof.label, before: S.proof.before, after: S.proof.after, ms: S.proof.ms, rolled_back: S.proof.rolled_back } : null,
    safe_cover: S.cover?.candidates.slice(0, 10).map((x) => ({ name: x.name, title: x.title, proof: x.proof })) ?? [],
    decision: decided ?? null, query_profile: S.explain ? { median_ms: S.explain.median_ms, runs: S.explain.runs, steps: S.explain.steps.length } : null,
  };
  const md = (s) => String(s).replace(/[<>&]/g, (ch) => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;" })[ch]);  // typed text stays text in any Markdown viewer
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
        "Past decisions, newest first:", ...(k.precedents.length ? k.precedents.map((p) => `- ${p.decision} ${p.outcome} ${p.decided_at} by ${p.approver}: “${md(p.reason)}”${p.tainted ? (p.outcome === "approved" ? " — TAINTED" : " — cites a tainted decision") : ""}`) : ["- none"]), "");
    }
    for (const t of S.taint) L.push(`**Tainted precedent:** ${t.source}. ${t.name} paid ${money(t.total)} to ${t.vendor} (a supplier ${t.name} set up) in ${t.payments} payments, the largest ${money(t.largest)}. Relied on through CITES: ${t.chains.map((x) => x.join(" → ")).join("; ")}.`, "");
    if (paper.lever) L.push(`**Rehearsed cut:** ${paper.lever.change}. Risks ${paper.lever.before.risks.join(", ") || "none"} → ${paper.lever.after.risks.join(", ") || "none"}; company conflicts ${paper.lever.before.conflicts} → ${paper.lever.after.conflicts}. ${fmtMs(paper.lever.ms)}, rolled back: ${paper.lever.rolled_back}.`, "");
    if (paper.safe_cover.length) L.push("**Safe cover** (granted in a rolled-back transaction, 0 new locks):", ...paper.safe_cover.map((x) => `- ${x.name}, ${x.title}`), "");
    L.push("## Decision", "", ...(decided ? [`${decided.outcome.toUpperCase()} by ${md(decided.approver ?? "")}${decided.decided_at ? ` on ${decided.decided_at}` : ""}.${decided.decision ? ` Saved as ${decided.decision}.` : ""}`, "",
      decided.reason ? `- Reason: “${md(decided.reason)}”` : null, decided.outcome === "approved" ? `- Expires: ${decided.expires ?? "not recorded"}` : null,
      decided.outcome === "approved" ? `- Conditions: ${decided.conditions ? md(decided.conditions) : "none"}` : null, decided.cites?.length ? `- Relied on: ${decided.cites.join(", ")}` : null] : ["Not yet signed."]), "",
      `_Generated by Eidetic. Every route, proof and number above came from the graph; nothing was saved by the rehearsals._`);
    text = L.filter((x) => x !== null).join("\n");
  }
  const a = el("a", { href: URL.createObjectURL(new Blob([text], { type })), download: `${r.ticket}-working-paper.${kind === "json" ? "json" : "md"}` });
  document.body.append(a); a.click(); a.remove();
}

// The exact plan as steps to carry out: AWS CLI commands where the ids are IAM ones (U:, G:, POL:, INL:), plain steps otherwise.
// Nothing here is new analysis: the plan was already made inside a rolled-back Relate transaction and the company re-scanned.
async function remediation(x, before) {
  const ids = [...new Set(x.cuts.flatMap((c) => c.key.slice(1)))];
  const roles = Object.fromEntries((await api("/api/cypher", { query: "MATCH (r:Role) WHERE r.id IN $ids RETURN r.id AS id, r.system AS system", params: { ids } })).rows.map((r) => [r.id, r.system]));
  const tail = (id) => id.slice(id.indexOf(":") + 1), sh = (s) => `'${String(s).replace(/'/g, `'\\''`)}'`;
  const arn = (id) => /^arn:/.test(roles[id] ?? "") ? roles[id] : `arn:aws:iam::ACCOUNT_ID:policy/${tail(id)}`;
  const aws = x.cuts.every(({ key: [kind, ...ids] }) => (kind === "perm" ? ids.slice(0, 1) : ids).every((k) => /^(U|G|POL|INL):/.test(k)));  // a perm cut ends in the action itself
  const step = ({ key: [kind, a, b], change }) => {
    if (!aws) return `- ${change}`;
    const who = a.startsWith("G:") ? ["group", "--group-name"] : ["user", "--user-name"];
    if (kind === "member") return `aws iam remove-user-from-group --user-name ${sh(tail(a))} --group-name ${sh(tail(b))}`;
    if (kind === "grant" && b.startsWith("INL:")) return `aws iam delete-${who[0]}-policy ${who[1]} ${sh(tail(a))} --policy-name ${sh(b.split(":").slice(2).join(":"))}`;
    if (kind === "grant") return `aws iam detach-${who[0]}-policy ${who[1]} ${sh(tail(a))} --policy-arn ${sh(arn(b))}`;
    return `# ${change}: publish a new default version of ${arn(a)} without ${b} (aws iam create-policy-version --set-as-default)`;
  };
  const head = [`${x.proved ? "Cheapest plan, proved" : "Best plan found"} by Eidetic on ${S.asOf} (${S.info.world?.title ?? S.world}).`,
    `${x.cuts.length} changes; ${x.people.length} lose access: ${x.people.join(", ")}.`,
    `Made inside a rolled-back Relate transaction, then the whole company re-scanned: conflicts ${before} -> ${x.conflicts_after}.`,
    "Review each line before running it. Nothing has been changed anywhere yet."];
  const text = aws ? ["#!/bin/sh", ...head.map((h) => `# ${h}`), ...(x.cuts.some((c) => /ACCOUNT_ID/.test(step(c))) ? ["# Replace ACCOUNT_ID with the account number."] : []), "set -e", "", ...x.cuts.map(step), ""].join("\n")
    : ["# Remediation plan", "", ...head, "", ...x.cuts.map(step), ""].join("\n");
  const a = el("a", { href: URL.createObjectURL(new Blob([text], { type: "text/plain" })), download: aws ? "eidetic-remediation.sh" : "eidetic-remediation.md" });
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
  const L = 132, R = W - 24, top = 30, bot = H - 22;  // room on the left for the date hint and the line's tag
  const x = (iso) => L + ((dnum(iso) - dnum(lo)) / (dnum(hi) - dnum(lo))) * (R - L);
  S.graphX = { lo, hi, L, R };
  const max = Math.max(10000, ...t.payments.map((p) => p.amount));
  const y = (a) => bot - (Math.log10(Math.max(a, 1000)) - 3) / (Math.log10(max) - 3) * (bot - top - 8);
  const kids = [sv("line", { class: "axis", x1: L, x2: R, y1: bot, y2: bot })];
  for (let d = lo; d <= hi; d = addDays(d.slice(0, 8) + "28", 7).slice(0, 8) + "01") kids.push(sv("line", { class: "axis", x1: x(d), x2: x(d), y1: bot, y2: bot + 4 }), sv("text", { x: x(d) + 3, y: bot + 14, text: MONTHS[+d.slice(5, 7) - 1].toUpperCase() }));
  kids.push(sv("text", { x: 16, y: top, text: "PAYMENTS" }), sv("text", { x: 16, y: top + 13, text: t.payments.length ? `${t.payments.length}, BY SIZE` : "NONE IN THIS WORLD" }),
    sv("text", { x: 16, y: bot + 14, style: "fill:var(--amber)", text: "◀ DRAG: DATE ▶" }));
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
  S.limitScale = { y, inv: (yy) => 10 ** ((bot - yy) / (bot - top - 8) * (Math.log10(max) - 3) + 3), top, bot };
  if (limit && t.payments.length) {
    const at = S.limit ?? limit, info = S.limitInfo, base = S.limitBase, yl = y(at);
    const said = at === limit ? `SECOND APPROVER ABOVE ${money(limit)}: THE CONDITION ON ${S.taint.map((s) => s.source).join(", ")}` : `IF THE LINE HAD BEEN ${money(at)} (IT WAS ${money(limit)})`;
    const counts = info && base && at !== limit ? `SECOND APPROVALS ${base.second_approvals} → ${info.second_approvals} · ${info.own_caught} OF ${info.own_payments} PAYMENTS TO A SUPPLIER THE PAYER SET UP WOULD NEED ONE${info.own_caught ? ` (${money(info.own_caught_total)})` : ""}` : "";
    const bunch = info?.bunched.length ? `BUNCHED JUST UNDER IT: ${info.bunched.map((b) => `${b.payer.toUpperCase()}, ${b.payments}×`).join("; ")}` : "";
    const second = [counts, bunch].filter(Boolean).join(" · ");
    kids.push(sv("line", { class: "limit", x1: L, x2: R, y1: yl, y2: yl }),
      sv("text", { x: R - 4, y: yl - (second ? 15 : 4), "text-anchor": "end", style: "fill:var(--amber)", text: said }),
      ...(second ? [sv("text", { x: R - 4, y: yl - 4, "text-anchor": "end", style: "fill:var(--amber)", text: second })] : []),
      sv("g", { class: "limitHandle", tabindex: 0, role: "slider", "aria-label": `Second-approver line: ${money(at)}. Drag up or down, or use the arrow keys.`, "aria-valuenow": at },
        sv("line", { x1: L, x2: R, y1: yl, y2: yl, stroke: "transparent", "stroke-width": 12 }),
        sv("rect", { x: L - 70, y: yl - 9, width: 68, height: 18, fill: "var(--panel)", stroke: "var(--amber)" }),
        sv("text", { x: L - 36, y: yl + 4, "text-anchor": "middle", style: "fill:var(--amber)", text: `⇕ ${money(at)}` })));
  }
  for (const v of t.vendors) {
    const self = t.payments.filter((p) => p.vendor === v.id && p.self_paid);
    if (!self.length) continue;
    const total = self.reduce((a, p) => a + p.amount, 0), most = Math.max(...self.map((p) => p.amount));
    kids.push(sv("path", { class: "vendor", d: `M${x(v.created_at)},${bot} l-5,8 h10 z`, "data-vendor": v.id }, sv("title", { text: `${v.name} created ${day(v.created_at)} by ${v.created_by}` })),
      sv("text", { x: x(v.created_at) + 2, y: bot - 5, style: "fill:var(--red)", text: `▲ ${v.name.toUpperCase()}: SET UP BY ${v.created_by.toUpperCase()}, THEN PAID ${self.length}× BY THE SAME PERSON${limit && most < limit ? `, ALL UNDER ${money(limit)}` : ""} · ${money(total)}` }));
    const source = S.taint.find((s) => s.vendor === v.name)?.source;
    for (const p of self) kids.push(sv("circle", { cx: x(p.paid_at), cy: y(p.amount), r: 3.5, fill: "var(--red)", class: [p.paid_at > S.asOf ? "later" : "", source ? "traceable" : ""].join(" ").trim() || null, "data-source": source },
      sv("title", { text: `${p.id}: ${money(p.amount)} on ${day(p.paid_at)}, paid by the person who set up ${v.name}${source ? `. Click to trace what followed ${source}` : ""}` })));
    const stopped = self.filter((p) => S.rewrite?.stopped.some((s) => s.id === p.id));
    for (const p of stopped) kids.push(sv("circle", { cx: x(p.paid_at), cy: y(p.amount), r: 8, fill: "none", stroke: "var(--amber)", "stroke-width": 2 }));
    if (stopped.length) kids.push(sv("text", { x: x(stopped.at(-1).paid_at) + 14, y: y(stopped.at(-1).amount) - 10, style: "fill:var(--amber)", text: `IF ${S.rewrite.decision} HAD BEEN DENIED: NO ONE PERSON COULD RELEASE THESE ${stopped.length}` }));
  }
  for (const p of t.payments) kids.push(sv("line", { class: "tick" + (p.self_paid ? " self" : "") + (p.paid_at > S.asOf ? " later" : ""), x1: x(p.paid_at), x2: x(p.paid_at), y1: y(p.amount) - 4, y2: y(p.amount) + 4 },
    sv("title", { text: `${p.id} ${day(p.paid_at)} ${money(p.amount)} to ${p.vendor_name}, run by ${p.payer_name}${p.self_paid ? " — a supplier they set up" : ""}` })));
  const cx = x(S.asOf);
  kids.push(sv("line", { class: "cursor", x1: cx, x2: cx, y1: 4, y2: bot }), sv("text", { class: "cursorLabel", x: cx > R - 100 ? cx - 4 : cx + 4, y: top - 4, "text-anchor": cx > R - 100 ? "end" : "start", text: day(S.asOf).toUpperCase() }));
  kids.sort((a, b) => (a.tagName === "text") - (b.tagName === "text") || (a.classList?.contains("limitHandle") ?? false) - (b.classList?.contains("limitHandle") ?? false));  // labels, then the handle, last
  fill(svg, ...kids);
}
addEventListener("resize", drawGraph);

// ---- the second-approver line: drag it and Relate re-counts what a different line would have caught
let limitBusy = false, limitNext = null;
async function setLimit(amount) {
  const cond = S.taint.map((s) => (S.check?.risks ?? []).flatMap((k) => k.precedents).find((p) => p.decision === s.source)?.conditions ?? "").join(" ");
  const original = +(cond.match(/over \$?([\d,]+)/)?.[1] ?? "").replace(/,/g, "");
  if (!original) return;
  // keep the line (and its tag) between the strip's labels: about $1,000 to $20,000, depending on the strip's height
  const s = S.limitScale, lo = s ? Math.ceil(s.inv(s.bot - 18) / 50) * 50 : 1000, hi = s ? Math.floor(s.inv(s.top + 30) / 50) * 50 : 20000;
  S.limit = Math.max(Math.max(1000, lo), Math.min(Math.min(20000, hi), amount));
  const keep = !!document.activeElement?.closest?.(".limitHandle");
  const redraw = () => { drawGraph(); if (keep) document.querySelector("#graph .limitHandle")?.focus(); };  // the strip is rebuilt; keep the keyboard on the handle
  redraw();
  if (limitBusy) { limitNext = S.limit; return; }
  limitBusy = true;
  try {
    S.limitBase ??= await api(`/api/limit?${q({ amount: original, as_of: S.asOf })}`);
    for (let a = S.limit; a != null; a = limitNext, limitNext = null) S.limitInfo = await api(`/api/limit?${q({ amount: a, as_of: S.asOf })}`);
  } finally { limitBusy = false; }
  redraw();
}

let scrubTimer;
function setDate(iso, { now = false } = {}) {
  if (!iso || iso === S.asOf) return;
  S.asOf = iso; remember(); $("today").hidden = iso === S.today;
  clearSandbox(); S.cover = null; S.limitBase = null; if (S.limit != null) setLimit(S.limit);
  drawGraph();
  clearTimeout(scrubTimer);
  scrubTimer = setTimeout(async () => { await Promise.all([loadInbox(), api(`/api/taint?${q({ as_of: S.asOf })}`).then((x) => (S.taint = x))]); refresh(); loadAudit(); }, now ? 0 : 180);
}
{
  const svg = $("graph");
  const at = (e) => {
    const b = svg.getBoundingClientRect(), g = S.graphX, px = (e.clientX - b.left) * (svg.viewBox.baseVal.width / b.width);
    const f = Math.min(1, Math.max(0, (px - g.L) / (g.R - g.L)));
    return addDays(g.lo, Math.round(f * (dnum(g.hi) - dnum(g.lo))));
  };
  let dragLimit = false;
  const amountAt = (e) => { const b = svg.getBoundingClientRect(), s = S.limitScale; return Math.round(s.inv(Math.min(s.bot, Math.max(s.top, (e.clientY - b.top) * (svg.viewBox.baseVal.height / b.height)))) / 10) * 10; };
  svg.addEventListener("pointerdown", (e) => {
    svg.setPointerCapture(e.pointerId);
    dragLimit = !!e.target.closest(".limitHandle");
    const dot = e.target.closest("circle.traceable");
    if (dot) { svg.releasePointerCapture(e.pointerId); return openTrace(dot.dataset.source); }
    if (!dragLimit) setDate(at(e));  // grabbing the handle does not move it; dragging does
  });
  svg.addEventListener("pointermove", (e) => svg.hasPointerCapture(e.pointerId) && (dragLimit ? setLimit(amountAt(e)) : setDate(at(e))));
  svg.addEventListener("keydown", (e) => {
    if (e.target.closest(".limitHandle")) {
      const step = { ArrowUp: 50, ArrowDown: -50 }[e.key];
      if (step) { e.preventDefault(); setLimit((S.limit ?? S.limitBase?.limit ?? 5000) + step); }
      return;
    }
    const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (d) { e.preventDefault(); setDate(addDays(S.asOf, d * (e.shiftKey ? 7 : 1))); }
  });
}
$("today").onclick = () => setDate(S.today, { now: true });
$("world").onchange = (e) => {
  if (e.target.value === "__files") { fillWorlds(local ? S.info.world : null); return $("files").click(); }
  if (e.target.value !== "dropped") location.search = e.target.value === "harbourline" ? "" : `?world=${e.target.value}`;
};
$("files").onchange = (e) => loadFiles([...e.target.files]);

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
// each step starts from Priya's request today with nothing rehearsed, so Back and Next work from anywhere
async function base({ drawer = false } = {}) {
  if (!drawer) closeDrawer();
  if (S.ticket !== "AR-2051" || S.asOf !== "2026-12-10" || S.view) await jump("AR-2051", "2026-12-10");
  if (S.trace || S.rewrite || S.proof || S.solved || S.limit != null) { clearSandbox(); S.limit = null; S.limitInfo = null; await refresh(); }
}
const STEPS = [
  { kick: "The interlock", title: "A conflict hidden in nested teams",
    text: "Priya Nair asks for Payment Approver, to cover Omar's leave. Relate finds every route from Priya to a forbidden pair, through nested teams. Blocked: Priya can already create suppliers, and this role would let Priya pay them too.",
    try: "hover a CUT? switch to see what removing that link would take away; click it to rehearse it.", spot: () => $$("#tracks .lock"), go: () => base() },
  { kick: "Decision memory", title: "The last approval, and what followed",
    text: "The last time this role was approved, DEC-0001, it went wrong. One query walks the whole chain: Lena set up a supplier, paid it six times just under $5,000, and two later decisions cited that approval.",
    try: "click a step in the chain for the part of the query that proves it.", spot: () => $$("#tracks .tr-step"), union: true, go: async () => { await base(); await openTrace("DEC-0001"); } },
  { kick: "The payment strip", title: "Move the second-approver line",
    text: "The $5,000 second-approver line is draggable. At $4,700, all six of Lena's payments would have needed a second approver, and in this invented data no other payment would have. Relate re-counts as you drag.",
    try: "drag the dashed line up or down, or drag sideways to see the company on another date.", spot: () => [$("graph")], go: async () => { await base(); await setLimit(4700); } },
  { kick: "Rewrite history", title: "What if DEC-0001 had been denied?",
    text: "Relate makes that change inside a transaction, replays the year and rolls back. No one person could have set up Brightwater and paid it, and no later decision rests on a bad precedent.",
    try: "in Precedents, press “What if this had been denied?” on any approval.", spot: () => [...$$("#readout > *"), ...$$("#drawerBody .thread, #drawerBody button")].filter((e) => /denied|REWRITE|rewrite/i.test(e.textContent)).slice(0, 2), go: async () => { await base({ drawer: true }); await rewriteHistory("DEC-0001"); } },
  { kick: "Solve", title: "The smallest change that clears it",
    text: "Back to today. Solve tries every set of up to 3 links on Priya's routes, each in a rolled-back transaction, and picks the one that takes access away from the fewest people.",
    try: "flip the CUT? switches yourself, or press Copy proof link to share this exact result.", spot: () => [$("actions"), ...$$("#readout > .proof")].slice(0, 2), go: async () => { await base(); await runSolve(); } },
  { kick: "Agent firewall", title: "An agent gets the same request",
    text: "Every proposal is checked before anything is saved: a blind approval is refused by a rule, team-wide workarounds are blocked by a rolled-back scan of the company, and a safe cover is allowed but waits for a person.",
    try: "press Run the agent again: each verdict is a real rolled-back transaction in this tab.", spot: () => [$("drawer")], go: async () => {
    await base({ drawer: true }); await openTab("agent");
    [...$("drawerBody").querySelectorAll("button")].find((b) => b.textContent === "Run the agent")?.click(); } },
  { kick: "Decide", title: "A person signs, and the graph remembers",
    text: "Dana decides. The decision, its reasons and what it relied on go into the graph with a SHA-256 seal chained to the decision before, and the working paper downloads for the ticket.",
    try: "write a reason and conditions and save: the seal line updates, and the next check sees the decision.", spot: () => [$("drawer")], go: async () => { await base({ drawer: true }); await openTab("sign"); } },
  { kick: "The whole company", title: "Audit, real AWS data, and raw Cypher",
    text: "The company audit lists everyone who already holds a forbidden pair, with Solve: the cheapest plan to clear them all, proved in a rolled-back transaction, and the people whose admin rights let them grant themselves one. The switcher top left loads a real AWS IAM lab or your own files.",
    try: "press Solve in the audit, switch the company to iam-vulnerable, or press ` for read-only Cypher with PROFILE.", spot: () => [$("drawer"), $("world"), document.querySelector('.tabs [data-tab="console"]')], go: async () => { await base({ drawer: true }); await openTab("survey"); } },
];
const $$ = (sel) => [...document.querySelectorAll(sel)];
// the spotlight follows its targets (drawers slide, the board redraws), so it is re-placed while the tour is open
let spotTimer = null;
function spotlight(n) {
  const box = $("spot");
  clearInterval(spotTimer);
  if (n == null) return fill(box);
  const s = STEPS[n], place = () => {
    let els = (s.spot?.() || []).filter((e) => e && e.getClientRects().length);
    let rects = els.map((e) => e.getBoundingClientRect()).filter((r) => r.width > 2 && r.height > 2);
    if (s.union && rects.length) rects = [rects.reduce((a, r) => ({ left: Math.min(a.left, r.left), top: Math.min(a.top, r.top), right: Math.max(a.right, r.right), bottom: Math.max(a.bottom, r.bottom) }))];
    fill(box, ...rects.map((r, i) => {
      const pad = 6, top = Math.max(2, r.top - pad), left = Math.max(2, r.left - pad);
      const w = Math.min(innerWidth - 4, r.right + pad) - left, h = Math.min(innerHeight - 4, r.bottom + pad) - top;
      return el("div", { class: "f" + (top < 24 ? " low" : ""), style: `left:${left}px;top:${top}px;width:${w}px;height:${h}px` },
        i ? null : el("span", { text: `Step ${n + 1} of ${STEPS.length} · ${s.kick}` }));
    }));
  };
  place(); spotTimer = setInterval(() => { place(); placeTour(); }, 300);
}
async function jump(ticket, asOf) {
  if (S.asOf !== asOf) { S.asOf = asOf; $("today").hidden = asOf === S.today; await Promise.all([loadInbox(), loadTimeline()]); }
  await select(ticket, { animate: true });
}
async function tour(n) {
  const box = $("tour");
  if (n == null || n >= STEPS.length) { box.classList.remove("on"); spotlight(null); S.step = null; remember(); return; }
  if (S.world !== "harbourline" || local) { location.search = `?step=${n}`; return; }  // the story is Harbourline's
  n = Math.max(0, n);
  S.step = String(n); remember();
  box.classList.add("on");
  const s = STEPS[n];
  fill(box, el("div", { class: "ctl" }, el("span", { class: "kick", text: `Step ${n + 1} of ${STEPS.length} · ${s.kick}` }),
      el("span", { class: "pills" }, ...STEPS.map((_, i) => el("button", { class: "ghost", text: String(i + 1), "aria-label": `Step ${i + 1}: ${STEPS[i].title}`, ...(i === n ? { "aria-current": "step" } : {}), onclick: () => tour(i) }))),
      n > 0 ? el("button", { class: "ghost", onclick: () => tour(n - 1), text: "← Back" }) : null,
      el("button", { onclick: () => tour(n + 1), "data-tour": "next", text: n === STEPS.length - 1 ? "Finish" : "Next →" }),
      el("button", { class: "ghost", onclick: async () => { tour(null); await base(); }, text: "Skip" })),
    el("h3", { text: s.title }), el("p", { text: s.text }), el("div", { class: "try" }, el("b", { text: "Try it:" }), s.try));
  placeTour();
  spotlight(n);
  await STEPS[n].go();
  placeTour();
}
// the card docks under the legend and left of the Solve column when they are showing, else at the top of the board
function placeTour() {
  const box = $("tour"), legend = $("legend"), acts = $("actions"), stage = $("stage");
  const top = legend.offsetParent && !S.trace ? legend.offsetTop + legend.offsetHeight + 8 : 12;
  const right = acts.childElementCount && acts.offsetParent && !S.trace && innerWidth > 900 ? stage.clientWidth - acts.offsetLeft + 12 : 18;
  if (Math.abs(parseFloat(box.style.top || 0) - top) > 2 || Math.abs(parseFloat(box.style.right || 0) - right) > 2) {
    Object.assign(box.style, { top: `${top}px`, right: `${right}px` });
    if (S.trace) drawTrace(true); else if (S.layout) drawTracks(layout(S.layoutCheck ?? S.check));
  }
}

// ---- the board map (? Guide): seven numbered parts of the screen, each with what it does and one thing to try
// a feature that lives on Harbourline's story opens as that tour step's link on any other company
const demo = (n) => { closeGuide(); return S.world !== "harbourline" || local ? (location.search = `?step=${n}`) : STEPS[n].go(); };
const ZONES = [
  { at: () => [document.querySelector("header .plate")], side: "below", title: "Company and data",
    text: "Harbourline Supplies (invented), a real public AWS IAM lab (iam-vulnerable), or your own CSVs or AWS IAM JSON. Your files are loaded into Relate in this tab; nothing is uploaded.",
    chip: "Switch to real AWS IAM", go: () => { closeGuide(); location.search = "?world=iam-vulnerable"; } },
  { at: () => [document.querySelector("header .pick")], side: "below", title: "Access requests",
    text: "Twelve requests: conflicts through nested teams (Priya), two routes at once (Olga), a role risky by itself (Quinn), IT Admin (Dmitri), and clear ones.",
    chip: "Try Olga's two routes", go: async () => { closeGuide(); if (S.inbox.some((r) => r.ticket === "AR-2050")) await select("AR-2050", { animate: true }); } },
  { at: () => [$("tracks")], side: "inside", title: "Routes and CUT? switches",
    text: "White: access already held. Amber: what the role would add. Red diamond: a forbidden pair. Each CUT? switch removes one link in a Relate transaction that is rolled back.",
    chip: "Flip a CUT? switch", go: async () => { closeGuide(); const lever = document.querySelector("#tracks .lever"); if (lever) lever.dispatchEvent(new MouseEvent("click", { bubbles: true })); else await demo(0); } },
  { at: () => [$("actions")], side: "left", title: "Solve and what-ifs",
    text: "Solve finds the set of cuts that takes access from the fewest people and proves it clears the risk; Copy proof link shares that exact result. The menu rehearses a move or a team grant.",
    chip: "Run Solve", go: async () => { if (S.check?.risks?.length) { closeGuide(); await runSolve(); } else await demo(4); } },
  { at: () => ["register", "cover", "sign"].map((k) => document.querySelector(`.tabs [data-tab="${k}"]`)), side: "below", title: "Precedents, cover, decide",
    text: "Past decisions on the same pair (vector plus keyword search, and the red CITES thread), what if one had been denied, colleagues proved safe to cover, and a signed decision with a SHA-256 seal.",
    chip: "Rewrite DEC-0001", go: () => demo(3) },
  { at: () => ["survey", "agent", "console"].map((k) => document.querySelector(`.tabs [data-tab="${k}"]`)), side: "below", title: "Audit, agent, Cypher",
    text: "Everyone already holding a forbidden pair, with a proved company-wide plan and its remediation script; an agent's four proposals checked by the same rules; read-only Cypher with PROFILE.",
    chip: "Run the agent firewall", go: () => demo(5) },
  { at: () => [$("strip")], side: "above", title: "The year's payments",
    text: "Drag sideways to see the company on any date; drag the $5,000 line up or down to test the second-approver limit; click a red dot to trace a breach.",
    chip: "Test a $4,700 limit", go: () => demo(2) },
];
const union = (els) => els.filter((e) => e && e.getClientRects().length).map((e) => e.getBoundingClientRect())
  .reduce((a, r) => (a ? { left: Math.min(a.left, r.left), top: Math.min(a.top, r.top), right: Math.max(a.right, r.right), bottom: Math.max(a.bottom, r.bottom) } : r), null);
function openGuide() {
  tour(null); hideTip();
  const g = $("guide"), W = 268, gap = 10, placed = [];
  fill(g);
  g.classList.add("on");
  document.querySelector('.tabs [data-tab="guide"]').setAttribute("aria-pressed", "true");
  // the header's cards first, in a row under it; then the board's, which slide down past them
  [0, 1, 4, 5, 3, 2, 6].forEach((i) => {
    const z = ZONES[i], r = union(z.at());
    if (!r) return;
    g.append(el("div", { class: "zone", style: `left:${r.left + 2}px;top:${r.top + 2}px;width:${r.right - r.left - 4}px;height:${r.bottom - r.top - 4}px` }, el("i", { text: String(i + 1) })));
    const card = el("div", { class: "card", onclick: (e) => e.stopPropagation() }, el("h4", { text: `${i + 1} · ${z.title}` }), el("p", { text: z.text }),
      el("button", { text: `${z.chip} ▸`, onclick: () => z.go() }));
    g.append(card);
    const h = card.offsetHeight;
    let x = { below: r.right - W, inside: (r.left + r.right - W) / 2, left: r.left - W - gap, above: r.left + 12 }[z.side];
    let y = { below: r.bottom + gap, inside: (r.top + r.bottom - h) / 2, left: r.top, above: r.top - h - gap }[z.side];
    if (z.side === "below" && i === 0) x = r.left;  // the leftmost card starts at its zone
    x = Math.max(8, Math.min(innerWidth - W - 8, x)); y = Math.max(8, y);
    // never on top of a card already placed: slide down past it
    for (let moved = true; moved;) {
      moved = false;
      for (const q of placed) if (x < q.x + W + gap && q.x < x + W + gap && y < q.y + q.h + gap && q.y < y + h + gap) { y = q.y + q.h + gap; moved = true; }
    }
    placed.push({ x, y, h });
    Object.assign(card.style, { left: `${x}px`, top: `${y}px` });
  });
  g.append(el("div", { class: "bar", text: "Click anywhere or press Esc to close" }));
}
function closeGuide() {
  $("guide").classList.remove("on");
  document.querySelector('.tabs [data-tab="guide"]')?.setAttribute("aria-pressed", "false");
}
const toggleGuide = () => ($("guide").classList.contains("on") ? closeGuide() : openGuide());
$("guide").onclick = closeGuide;

// ---- instant tips: the header's and the Solve column's titles, shown at once and kept on screen
function hideTip() { $("tip").classList.remove("on"); }
document.addEventListener("pointerover", (e) => {
  const t = e.target.closest?.("header [title], header [data-tip], #actions [title], #actions [data-tip]");
  if (!t) return hideTip();  // also when the button it belonged to was redrawn under the pointer
  if (t.title) { t.dataset.tip = t.title; t.removeAttribute("title"); }
  const tip = $("tip"), r = t.getBoundingClientRect();
  tip.textContent = t.dataset.tip; tip.classList.add("on");
  const w = tip.offsetWidth, h = tip.offsetHeight;
  const below = r.bottom + 8 + h < innerHeight;
  Object.assign(tip.style, { left: `${Math.max(8, Math.min(innerWidth - w - 8, r.left + r.width / 2 - w / 2))}px`, top: `${below ? r.bottom + 8 : r.top - h - 8}px` });
});
document.addEventListener("pointerout", (e) => { if (e.target.closest?.("header [data-tip], #actions [data-tip]")) hideTip(); });

// ---- first visit to the bare address only: never on a link, a reload with state, or an automated browser (the video)
function welcome() {
  let seen = true;
  try { seen = !!localStorage.getItem("eidetic_welcome_v1"); } catch {}
  if (!bareStart || navigator.webdriver || seen) return;
  const bar = $("welcome"), done = () => { try { localStorage.setItem("eidetic_welcome_v1", "1"); } catch {} bar.classList.remove("on"); };
  fill(bar, el("span", { text: "First time here? Relate is running in this browser tab, so nothing you click can break anything." }),
    el("button", { class: "lead", text: "▸ Take the tour", onclick: () => { done(); tour(0); } }),
    el("button", { text: "? What does what", onclick: () => { done(); openGuide(); } }),
    el("button", { text: "Try real AWS IAM", onclick: () => { done(); location.search = "?world=iam-vulnerable"; } }),
    el("button", { text: "×", "aria-label": "Dismiss", onclick: done }));
  bar.classList.add("on");
}

// ---- drop your own org: checked, then loaded into a fresh Relate database in this tab
let dragDepth = 0;
addEventListener("dragenter", (e) => { if (e.dataTransfer?.types.includes("Files")) { dragDepth++; $("drop").classList.add("on"); } });
addEventListener("dragleave", () => { if (--dragDepth <= 0) { dragDepth = 0; $("drop").classList.remove("on"); } });
addEventListener("dragover", (e) => e.preventDefault());
addEventListener("drop", (e) => {
  e.preventDefault(); dragDepth = 0; $("drop").classList.remove("on");
  loadFiles([...(e.dataTransfer?.files ?? [])]);
});
async function loadFiles(all) {
  const files = all.filter((f) => /\.(csv|json)$/i.test(f.name));
  if (!files.length) {  // say why nothing happened
    $("drawer").classList.add("open"); $("drawerTitle").textContent = TITLES.import; S.tab = "import";
    return fill($("drawerBody"), el("p", { class: "err", text: `None of those were CSV or AWS JSON files (${all.map((f) => f.name).join(", ") || "nothing"}). Drop the CSV files described in docs/example-org (people.csv, teams.csv, roles.csv and the rest), or the JSON from aws iam get-account-authorization-details (docs/examples/aws-iam-sample.json is one).` }));
  }
  $("drawer").classList.add("open"); $("drawerTitle").textContent = TITLES.import; S.tab = "import";
  const body = $("drawerBody");
  fill(body, el("p", { class: "note", text: `Reading ${files.length} files…` }));
  try {
    if (!window.EIDETIC_API) globalThis.EIDETIC_NO_AUTOSTART = true;  // under the Python server: load the engine only, no world file
    const mod = await import("./api.js?v=6431a98a99");
    const kit = await api("/api/kit"), json = files.find((f) => /\.json$/i.test(f.name));
    let tables, notes = [];
    if (json) {  // an AWS authorization-details dump: mapped to the same tables in this tab, nothing uploaded
      let doc;
      try { doc = JSON.parse(await json.text()); } catch { throw new Error(`${json.name} is not valid JSON`); }
      ({ tables, notes } = mod.fromAwsAuth(doc, kit.queries.AWS_PAIRS));
    } else tables = Object.fromEntries(await Promise.all(files.map(async (f) => [f.name.replace(/\.csv$/i, "").toLowerCase(), mod.parseCsv(await f.text())])));
    const found = mod.problems(tables, kit.columns);
    if (found.length) {
      fill(body, el("p", { class: "note", text: "These files cannot be loaded yet. Fix each line and drop them again:" }), el("ul", { class: "hits" }, ...found.map((x) => el("li", { class: "err", text: x }))));
      return;
    }
    const asOf = [...(tables.grants ?? []).map((g) => g.since)].sort().at(-1) || S.today;
    const meta = { name: "dropped", title: json ? `AWS account (${tables.people.length} IAM users)` : `Your org (${tables.people.length} people)`, as_of: asOf, invented: null, source: `Dropped in: ${files.map((f) => f.name).join(", ")}`, inbox: [] };
    const engine = await mod.open({ world: meta, worlds: S.worlds, as_of: asOf, inbox: [], queries: kit.queries, tables, steps: kit.steps });
    local = Promise.resolve(engine);
    S.ticket = null; S.asOf = asOf; S.decided = null; S.check = S.layout = S.layoutCheck = S.explain = null; clearSandbox();  // or the stage (and the footer count) shows the old org
    for (const id of ["ticket", "actions", "readout"]) fill($(id));
    [S.info] = await Promise.all([api("/api/info")]);
    S.info.world = meta; S.today = asOf; $("today").hidden = true; document.title = `Eidetic · ${meta.title}`;
    await Promise.all([loadInbox(), loadTimeline()]);
    drawGraph(); hud();
    fillWorlds(meta);
    S.tab = "survey"; await openTab("survey");
    showEmpty(`${json ? `${json.name} is mapped and loaded into Relate in this tab; nothing was uploaded. Left out or assumed: ${notes.join("; ")}.` : "Your org is loaded into Relate in this tab."} The company audit lists everyone who already holds both halves of a forbidden pair; pick one to draw it.`);
  } catch (x) {
    fill(body, el("p", { class: "err", text: x.message }));
  }
}

addEventListener("keydown", (e) => {
  if (e.key === "?" && !e.target.closest("input, textarea")) { e.preventDefault(); return toggleGuide(); }
  if (e.target.closest("input, textarea, select")) return;
  if (e.key === "`") { e.preventDefault(); toggleConsole(!$("console").classList.contains("open")); }  // or the backtick lands in the query box it focuses
  if (e.key === "Escape") { if ($("guide").classList.contains("on")) return closeGuide(); toggleConsole(false); closeDrawer(); tour(null); }
  if (S.step != null && !e.target.closest("#graph") && (e.key === "ArrowRight" || e.key === "ArrowLeft")) { e.preventDefault(); tour(+S.step + (e.key === "ArrowRight" ? 1 : -1)); }
});

boot();
