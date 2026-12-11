// The browser-only Eidetic: the same Cypher as the Python server (eidetic/queries.py), run on Relate compiled to
// WebAssembly. `python -m eidetic site` writes docs/demo with one JSON file per world: its graph, queries and inbox.
// Node tests set globalThis.EIDETIC_RELATE (a local relate.js) and EIDETIC_WASM (its .wasm bytes).
export const RELATE = "relate-wasm 1.6.0";
const CDN = "https://cdn.jsdelivr.net/npm/@relate/relate-wasm@1.6.0/relate.js";

class BadInput extends Error {}
const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);  // Python's string order, not the locale's
let engine;
const loadEngine = () => (engine ??= import(globalThis.EIDETIC_RELATE ?? CDN).catch(() => {
  throw new Error("Relate (relate-wasm 1.6.0, about 9.5 MB) could not be downloaded from cdn.jsdelivr.net. Check the connection or any blocker and reload, or run Eidetic locally: pip install -r requirements.txt, then python -m eidetic ui.");
}).then(async (m) => {
  await m.default(globalThis.EIDETIC_WASM ? { module_or_path: globalThis.EIDETIC_WASM } : undefined);
  return m.RelateDb;
}));

// One world: a fresh in-memory Relate database loaded from `source` (a URL or the parsed JSON).
export async function open(source) {
  const [data, RelateDb] = await Promise.all([typeof source === "string" ? fetch(source).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`No world called '${named()}' on this site. Open the page without ?world= for Harbourline Supplies.`)))) : source, loadEngine()]);
  const db = new RelateDb();
  const Q = data.queries;
  const envelope = (query, params) => {
    const out = JSON.parse(db.execute(query, params ? JSON.stringify(params) : null));
    if (out.error) throw new Error(out.error);
    return out;
  };
  const rows = (query, params) => envelope(query, params).rows;

  // Load: one CREATE per label or link type, turning ISO strings back into dates.
  const started = performance.now();
  const dated = (keys, v) => keys.map((k) => `, ${v}.${k} = date(x.p.${k})`).join("");
  const groups = (items, key) => items.reduce((g, x) => ((g[key(x)] ??= []).push(x), g), {});
  if (data.tables) {  // a dropped-in org: the same load statements as `python -m eidetic import` (build.STEPS)
    const prepared = prepare(data.tables);
    for (const [name, query] of data.steps) if (prepared[name].length) rows("UNWIND $rows AS r " + query, { rows: prepared[name] });
  } else {
    for (const ns of Object.values(groups(data.graph.nodes, (n) => n.l.join(":") + "|" + n.d))) {
      rows(`UNWIND $xs AS x CREATE (n:${ns[0].l.join(":")}) SET n = x.p, n._k = x.k${dated(ns[0].d, "n")}`, { xs: ns });
    }
    for (const rs of Object.values(groups(data.graph.rels, (r) => r.t + "|" + r.d))) {
      rows(`UNWIND $xs AS x MATCH (a {_k: x.a}), (b {_k: x.b}) CREATE (a)-[r:${rs[0].t}]->(b) SET r = x.p${dated(rs[0].d, "r")}`, { xs: rs });
    }
    rows("MATCH (n) REMOVE n._k");
  }
  rows(Q.SEARCH_INDEX);
  const loadMs = Math.round(performance.now() - started);

  const perms = () => Object.fromEntries(rows(Q.PERMISSIONS).map((p) => [p.id, { name: p.name, system: p.system }]));
  const namesById = () => Object.fromEntries(rows(Q.ALL_NAMES_IDS).map((p) => [p.id, p.name]));

  function find(kind, text) {
    const matches = rows(kind === "person" ? Q.Q6_PERSON : Q.Q6_ROLE, { text });
    if (matches.length === 1) return matches[0];
    if (matches.length) throw new BadInput(`'${text}' matches several ${kind}s; use an id: ${matches.map((m) => m.id).join(", ")}`);
    const t = text.toLowerCase();
    const close = rows(Q.ALL_NAMES[kind]).map((r) => r.name).filter((n) => n.toLowerCase().includes(t) || t.includes(n.toLowerCase().split(" ")[0])).slice(0, 3);
    throw new BadInput(`No ${kind} '${text}'.${close.length ? ` Did you mean: ${close.join(", ")}?` : ""}`);
  }

  // --- What-if: changes inside a transaction that is always rolled back (check.whatif) ---
  let inTransaction = false;
  const holdings = (asOf) => new Map(rows(Q.HOLDS, { asOf }).map((r) => [r.person, [new Set(r.roles), new Set(r.perms)]]));
  function whatif(asOf, { cuts = [], grants = [], probe = null, before = null, diff: compare = true, joins = [] } = {}) {
    if (inTransaction) throw new Error("A what-if cannot start inside another transaction");
    if (compare) before ??= holdings(asOf);  // the whole company's holdings: skipped when only the probe matters
    const t0 = performance.now();
    let after, seen;
    db.begin();
    inTransaction = true;
    try {
      for (const [a, b] of joins) {  // first, so a move never passes through the root team
        if (rows(Q.ADD_MEMBER, { a, b })[0].n !== 1) throw new BadInput(`Cannot put ${a} in team ${b}`);
      }
      for (const [kind, a, b] of cuts) {
        if (!Q.CUT[kind]) throw new BadInput(`Unknown change '${kind}'`);
        if (rows(Q.CUT[kind], { a, b })[0].n === 0) throw new BadInput(`Nothing to change: ${kind} ${a} -> ${b}`);
      }
      for (const [holder, role] of grants) {
        if (rows(Q.ADD_GRANT, { a: holder, b: role, asOf })[0].n !== 1) throw new BadInput(`Cannot grant ${role} to ${holder}`);
      }
      after = compare ? holdings(asOf) : null;
      seen = probe ? probe() : null;
    } finally {
      db.rollback();
      inTransaction = false;
    }
    const ms = Math.round((performance.now() - t0) * 100) / 100;
    const none = [new Set(), new Set()];
    const diff = (x, y) => Object.fromEntries([...x].flatMap(([p, [roles, ps]]) => {
      const [r2, p2] = y.get(p) ?? none;
      const lr = [...roles].filter((r) => !r2.has(r)).sort(cmp), lp = [...ps].filter((q) => !p2.has(q)).sort(cmp);
      return lr.length || lp.length ? [[p, [lr, lp]]] : [];
    }));
    return { lost: compare ? diff(before, after) : {}, gained: compare ? diff(after, before) : {}, probe: seen, ms, rolled_back: true };
  }

  function check(personText, roleText, asOf, fixes = true) {
    const person = find("person", personText), role = find("role", roleText);
    const ask = { person: person.id, role: role.id, asOf };
    const risks = {};
    const entry = (row) => (risks[row.risk] ??= { risk: row.risk, name: row.name, why: row.why, severity: row.severity,
      toxic_role: false, already_exists: false, would_gain: [], routes: [] });
    for (const row of rows(Q.Q2_TOXIC_ROLE, { role: role.id })) {
      const risk = entry(row);
      risk.toxic_role = true;
      risk.would_gain = [row.perm_a, row.perm_b];
    }
    for (const row of rows(Q.Q1_RISKS, ask)) {
      const risk = entry(row);
      risk.already_exists = risk.already_exists || row.already_exists;
      if (!risk.would_gain.includes(row.would_gain)) risk.would_gain.push(row.would_gain);
      risk.routes.push({ already_has: row.already_has, route: row.route, since: row.existing_since, expires: row.existing_expires,
        decision: row.granted_by_decision, reason: row.existing_reason, conditions: row.existing_conditions, ids: row.route_ids });
    }
    const list = Object.keys(risks).sort(cmp).map((k) => risks[k]);
    for (const risk of list) {
      risk.precedents = rows(Q.Q4_PRECEDENTS, { ...ask, risk: risk.risk, dept: person.dept });
      for (const past of risk.precedents) { past.cites.sort(cmp); past.cited_by.sort(cmp); }
    }
    if (list.length && fixes) addFixes(list, role, ask);
    const holds = rows(Q.Q3_HOLDS_ROLE, ask), owner = rows(Q.Q5_OWNER, { role: role.id });
    return { person, role, as_of: asOf, owner: owner[0] ?? null,
      holds_role: holds.length ? { route: holds[0].route, expires: holds[0].expires } : null,
      risks: list, permissions: perms() };
  }

  // The single changes that would remove each risk, each tried in Relate and rolled back (as check.add_fixes).
  function addFixes(risks, role, ask) {
    const names = namesById(), before = holdings(ask.asOf), tried = new Map();
    const still = () => new Set(rows(Q.RISK_IDS, ask)[0].risks);
    const people = (ids) => {
      const shown = [...ids].sort((a, b) => cmp(names[a], names[b])).slice(0, 3).map((i) => names[i]);
      const more = ids.length - shown.length;
      return shown.join(", ") + (more ? ` and ${more} more` : "");
    };
    const loseText = (lose, what, nobody) => !lose.length ? nobody
      : `${lose.length} ${lose.length === 1 ? "person loses" : "people lose"} ${what}: ${people(lose)}`;
    for (const risk of risks) {
      const keys = risk.toxic_role ? risk.would_gain.map((perm) => ["perm", role.id, perm]) : [];  // the role itself only when risky by itself
      for (const route of risk.routes) {
        const ids = route.ids;  // person, teams..., role, permission
        if (ids.length > 3) keys.push(["member", ids[0], ids[1]]);
        keys.push(["grant", ids.at(-3), ids.at(-2)], ["perm", ids.at(-2), ids.at(-1)]);
      }
      const fixes = [];
      for (const key of new Map(keys.map((k) => [k.join("|"), k])).values()) {
        const k = key.join("|");
        if (!tried.has(k)) tried.set(k, whatif(ask.asOf, { cuts: [key], probe: still, before }));
        const run = tried.get(k), [kind, a, b] = key;
        const label = a === role.id ? role.name : names[a] ?? a;
        let fix;
        if (kind === "member") {
          const lost = [...(run.lost[a]?.[0] ?? [])].sort((x, y) => cmp(names[x], names[y]));
          fix = { cut: [names[a], names[b]], change: `Take ${names[a]} out of ${names[b]}`, count: 1,
            effect: lost.length ? `Only ${names[a]}, who loses every role that comes through ${names[b]}: ` + lost.map((r) => names[r]).join(", ")
              : `Only ${names[a]}, and nothing is lost: every role also comes through another team` };
        } else if (kind === "grant") {
          const lose = Object.entries(run.lost).filter(([, [roles]]) => roles.includes(b)).map(([p]) => p);
          const decision = risk.routes.find((r) => r.ids.at(-3) === a && r.ids.at(-2) === b && r.decision)?.decision;
          fix = { cut: [names[a], names[b]], change: `Take ${names[b]} away from ${names[a]}${decision ? ` (granted by ${decision})` : ""}`, count: lose.length,
            effect: loseText(lose, names[b], `Nobody loses ${names[b]}: everyone who has it this way also has it another way`) };
        } else {
          const lose = Object.entries(run.lost).filter(([, [, ps]]) => ps.includes(b)).map(([p]) => p);
          const nobody = a === role.id ? `Nobody holds ${role.name} today, so no one's access changes`
            : `Nobody loses ${b}: everyone who has it this way also has it another way`;
          fix = { cut: [label, b], change: `Take ${b} out of the ${label} role`, count: lose.length, effect: loseText(lose, b, nobody) };
        }
        fixes.push({ ...fix, key, removes: !run.probe.has(risk.risk), proof: { ms: run.ms, rolled_back: true } });
      }
      risk.fixes = fixes.sort((x, y) => (x.removes === y.removes ? 0 : x.removes ? -1 : 1) || x.count - y.count);
    }
  }

  function cover(personText, roleText, asOf) {
    const person = find("person", personText), role = find("role", roleText);
    const found = rows(Q.COVER, { person: person.id, role: role.id, asOf });
    for (const c of found) {
      const run = whatif(asOf, { grants: [[c.id, role.id]], probe: () => rows(Q.SCAN_ONE, { person: c.id, asOf }), diff: false });
      const fresh = run.probe.filter((r) => r.route_ids.includes(role.id));
      const freshRisks = new Set(fresh.map((r) => r.risk));
      c.proof = { conflicts: fresh.length, existing: [...new Set(run.probe.map((r) => r.risk))].filter((r) => !freshRisks.has(r)).sort(cmp),
        ms: run.ms, rolled_back: true };
    }
    found.sort((a, b) => (a.proof.conflicts - b.proof.conflicts) || (a.proof.existing.length - b.proof.existing.length)
      || (a.self_paid - b.self_paid) || (a.same_team === b.same_team ? 0 : a.same_team ? -1 : 1) || cmp(a.name, b.name));
    return { person, role, as_of: asOf, candidates: found };
  }

  function rehearse(ask, cuts = [], grants = [], joins = []) {
    const names = namesById();
    for (const [kind] of cuts) if (!Q.CUT[kind]) throw new BadInput(`Unknown change '${kind}'`);
    const measure = () => {
      const pairs = [...new Map(rows(Q.SCAN, { asOf: ask.asOf }).map((r) => [r.person + "|" + r.risk, [r.person, r.risk]])).values()]
        .sort((a, b) => cmp(a[0], b[0]) || cmp(a[1], b[1]));
      return { risks: [...rows(Q.RISK_IDS, ask)[0].risks].sort(cmp), conflicts: pairs.length, pairs };
    };
    const now = measure();
    const run = whatif(ask.asOf, { cuts, grants, joins, probe: measure });
    const who = (d) => Object.entries(d).sort(([a], [b]) => cmp(names[a] ?? a, names[b] ?? b))
      .map(([p, [roles, ps]]) => ({ id: p, name: names[p] ?? p, roles: roles.map((r) => names[r] ?? r), perms: ps }));
    const had = new Set(now.pairs.map((x) => x.join("|")));
    const fresh = run.probe.pairs.filter((x) => !had.has(x.join("|"))).map(([p, k]) => ({ person: p, name: names[p] ?? p, risk: k }));
    return { before: now, after: run.probe, new: fresh, lost: who(run.lost), gained: who(run.gained), ms: run.ms, rolled_back: true };
  }

  // ---- Solve (check.solve): sets of cuts that clear every forbidden pair, fewest people losing access first
  const routeKeys = (ids) => [...(ids.length > 3 ? [["member", ids[0], ids[1]]] : []), ["grant", ids.at(-3), ids.at(-2)], ["perm", ids.at(-2), ids.at(-1)]];
  const changeText = ([kind, a, b], names) => ({ member: `Take ${names[a] ?? a} out of ${names[b] ?? b}`,
    grant: `Take ${names[b] ?? b} away from ${names[a] ?? a}`, perm: `Take ${b} out of the ${names[a] ?? a} role` })[kind];
  function* combinations(list, size, start = 0, head = []) {  // the order itertools.combinations uses
    if (head.length === size) { yield head; return; }
    for (let i = start; i < list.length; i++) yield* combinations(list, size, i + 1, [...head, list[i]]);
  }
  const keyCmp = (a, b) => cmp(a[0], b[0]) || cmp(a[1], b[1]) || cmp(a[2], b[2]);
  function solve(asOf, ask = null, most = 3, shown = 5) {
    const names = namesById(), t0 = performance.now();
    let keys, cleared, before;
    if (ask) {
      const found = check(ask.person, ask.role, asOf, false);
      keys = found.risks.flatMap((r) => [...(r.toxic_role ? r.would_gain.map((p) => ["perm", ask.role, p]) : []), ...r.routes.flatMap((x) => routeKeys(x.ids))]);
      cleared = () => !rows(Q.RISK_IDS, ask)[0].risks.length;
      before = { risks: found.risks.map((r) => r.risk).sort(cmp) };
    } else {
      const all = rows(Q.SCAN, { asOf }), people = [...new Set(all.map((r) => r.person))].sort(cmp);
      keys = all.flatMap((r) => routeKeys(r.route_ids));
      cleared = () => !people.some((p) => rows(Q.SCAN_ONE, { person: p, asOf }).length);
      before = { conflicts: new Set(all.map((r) => r.person + "|" + r.risk)).size };
      // conflicts that share no link need one cut each (check.solve): more than `most` of them, and no set is small enough
      let apart = 0; const used = new Set();
      const pairs = [...new Map(all.map((r) => [r.person + "\u0000" + r.risk, [r.person, r.risk]])).values()].sort((a, b) => cmp(a[0], b[0]) || cmp(a[1], b[1]));  // Python's tuple order
      for (const [person, risk] of pairs) {
        const own = new Set(all.filter((r) => r.person === person && r.risk === risk).flatMap((r) => routeKeys(r.route_ids).map((k) => k.join("|"))));
        if (![...own].some((k) => used.has(k))) { apart++; own.forEach((k) => used.add(k)); }
      }
      if (apart > most) return { scope: "company", as_of: asOf, before, links: new Set(keys.map((k) => k.join("|"))).size, tried: 0, most, found: 0, answers: [], apart, ms: Math.round((performance.now() - t0) * 10) / 10 };
    }
    keys = [...new Map(keys.map((k) => [k.join("|"), k])).values()].sort(keyCmp);
    const sets = [];
    let tried = 0;
    for (let size = 1; size <= most; size++) for (const combo of combinations(keys, size)) {
      const has = new Set(combo.map((k) => k.join("|")));
      if (sets.some((s) => s.every((k) => has.has(k.join("|"))))) continue;
      tried++;
      if (whatif(asOf, { cuts: combo, probe: cleared, diff: false }).probe) sets.push(combo);
    }
    const held = holdings(asOf);
    const answers = sets.map((combo) => ({ cuts: combo.map((k) => ({ key: k, change: changeText(k, names) })),
      people: Object.keys(whatif(asOf, { cuts: combo, before: held }).lost).map((p) => names[p] ?? p).sort(cmp) }));
    const keyList = (a) => a.cuts.map((c) => c.key);
    answers.sort((a, b) => (a.people.length - b.people.length) || (a.cuts.length - b.cuts.length) || (() => {
      const x = keyList(a), y = keyList(b);
      for (let i = 0; i < Math.min(x.length, y.length); i++) { const d = keyCmp(x[i], y[i]); if (d) return d; }
      return x.length - y.length;
    })());
    const top = answers.slice(0, shown);
    for (const a of top) a.conflicts_after = whatif(asOf, { cuts: a.cuts.map((c) => c.key), diff: false,
      probe: () => new Set(rows(Q.SCAN, { asOf }).map((r) => r.person + "|" + r.risk)).size }).probe;
    return { scope: ask ? "request" : "company", as_of: asOf, before, links: keys.length, tried, most, found: answers.length, answers: top,
      ms: Math.round((performance.now() - t0) * 10) / 10 };
  }

  const FAKE_SUPPLIER = "RISK-01";  // shortcut: only supplier and payment records exist, as in check.py
  function scan(asOf) {
    const found = new Map();
    for (const row of rows(Q.SCAN, { asOf })) {
      const k = row.person + "|" + row.risk;
      if (!found.has(k)) found.set(k, { person: { name: row.name, title: row.title, dept: row.dept, id: row.person },
        risk: row.risk, name: row.risk_name, why: row.why, severity: row.severity, toxic_role: false, already_exists: true, would_gain: [], routes: [] });
      found.get(k).routes.push({ already_has: row.perm, route: row.route, ids: row.route_ids, decision: row.decision, conditions: row.conditions, expires: row.expires });
    }
    const order = { high: 0, medium: 1 };
    const used = rows(Q.SELF_PAID, { asOf });
    for (const c of used) {
      c.routes = rows(Q.SCAN, { asOf: c.payments[0].paid_at }).filter((r) => r.person === c.person && r.risk === FAKE_SUPPLIER)
        .map((r) => ({ already_has: r.perm, route: r.route, decision: r.decision, conditions: r.conditions, expires: r.expires }));
    }
    const conflicts = [...found.values()].sort((a, b) => ((order[a.severity] ?? 2) - (order[b.severity] ?? 2)) || cmp(a.person.name, b.person.name));
    return { as_of: asOf, used, paid: rows(Q.PAID_TOTAL, { asOf })[0], conflicts, permissions: perms() };
  }

  function payment(id) {
    const found = rows(Q.PAYMENT, { payment: id });
    if (!found.length) throw new BadInput(`No payment '${id}'`);
    const pay = found[0], day = scan(pay.paid_at);
    pay.could = day.conflicts.filter((c) => c.risk === FAKE_SUPPLIER);
    pay.permissions = day.permissions;
    return pay;
  }

  function profile(query, params, runs = 5) {
    const out = envelope("PROFILE " + query, params), steps = [];
    const walk = (node) => {  // children run first
      for (const child of node.children ?? []) walk(child);
      const done = node.actual ?? {};
      steps.push({ operator: node.operator, details: node.details, rows: done.rows ?? null, db_hits: done.db_hits || 0,
        time_ms: done.time_ms || 0, hops: done.hops || 0, walks: done.neighbor_walks || 0 });
    };
    walk(out.plan.root);
    const times = Array.from({ length: runs }, () => envelope(query, params).elapsed_ms).sort((a, b) => a - b);
    return { steps, rows: out.rows.length, nodes_list: rows("MATCH (n) RETURN n.id AS id, labels(n)[0] AS label"),
      parse_ms: out.parse_ms, plan_ms: out.plan_ms, execute_ms: out.execute_ms, median_ms: times[runs >> 1], runs, query: query.trim(),
      ...rows("MATCH (n) RETURN count(n) AS nodes")[0], ...rows("MATCH ()-[r]->() RETURN count(r) AS rels")[0] };
  }

  // The console: one statement, with Relate's own timings. It runs on this tab's copy; a reload restores the seed.
  function cypher(query, params = {}, limit = 200) {
    // the terminal is read-only, like the Python server's read-only connection: run inside a transaction that is
    // always rolled back, and refuse anything that changed the graph
    if (inTransaction) throw new Error("Busy: a what-if is running");
    db.begin();
    let out;
    try { out = envelope(query, params); } finally { db.rollback(); }
    if (Object.values(out.stats ?? {}).some((n) => typeof n === "number" && n > 0)) throw new BadInput("Refused: the terminal is read-only. Nothing was saved.");
    return { columns: out.columns, rows: out.rows.slice(0, limit), more: out.rows.length > limit,
      ms: { parse_ms: out.parse_ms, plan_ms: out.plan_ms, execute_ms: out.execute_ms, elapsed_ms: out.elapsed_ms },
      ...(out.plan ? { plan: out.plan } : {}) };
  }

  const withQuery = (found) => {
    const toxic = found.risks.length && found.risks.every((r) => r.toxic_role);  // risky by itself: found by Q2
    return { ...found, query: (toxic ? Q.Q2_TOXIC_ROLE : Q.Q1_RISKS).trim() };
  };

  function inbox(asOf) {
    return { as_of: asOf, requests: data.inbox.map(([ticket, person, role, requested, why]) => {
      const r = check(person, role, asOf, false), done = rows(Q.DECIDED, { ticket });
      return { ticket, requested, justification: why, person: r.person, role: r.role, risks: r.risks.map((x) => x.risk),
        decision: done[0] ?? null, severity: r.risks.some((x) => x.severity === "high") ? "high" : r.risks[0]?.severity ?? null };
    }) };
  }

  function nextId(label, prefix) {
    const last = rows(`MATCH (n:${label}) RETURN max(n.id) AS id`)[0].id;
    return `${prefix}-${String(last ? Number(last.split("-")[1]) + 1 : 1).padStart(4, "0")}`;
  }
  const write = (query, params, expected) => {
    const n = rows(query, params)[0].n;
    if (n !== expected) throw new Error(`Wrote ${n} of ${expected}; nothing was saved`);
  };

  // Same checks as decide.py; saved only in this tab's memory, gone on reload.
  // every rule a decision must pass before anything is saved (decide.rules); used by decide and by guard
  function rules(b) {
    const outcome = b.outcome, reason = String(b.reason ?? "").trim(), conditions = String(b.conditions ?? "").trim() || null;
    const expires = b.expires || null, asOf = b.as_of;
    if (!["approved", "denied"].includes(outcome)) throw new BadInput("Outcome must be approved or denied.");
    if (reason.length < 10) throw new BadInput("Give a reason of at least 10 characters.");
    if (outcome === "denied" && expires) throw new BadInput("A denial has no expiry date.");
    if (outcome === "approved") {
      if (!expires) throw new BadInput("An approval needs an expiry date.");
      const days = (Date.parse(expires) - Date.parse(asOf)) / 86400000;
      if (!(days > 0 && days <= 365)) throw new BadInput(`Expiry must be after ${asOf} and at most 365 days later.`);
    }
    const cites = [...new Set((b.cites ?? []).map((c) => c.trim().toUpperCase()).filter(Boolean))].sort(cmp);
    const found = check(b.person, b.role, asOf, false), person = found.person, role = found.role;  // never trust the caller about risks
    const approver = find("person", b.approver), risks = found.risks.map((r) => r.risk);
    if (approver.id === person.id) throw new BadInput("People cannot approve or deny their own request.");
    if (outcome === "approved" && found.holds_role && !found.holds_role.expires) throw new BadInput(`${person.name} already holds ${role.name} with no expiry.`);
    const known = new Set(rows("MATCH (d:Decision) WHERE d.id IN $ids AND d.decided_at <= date($asOf) RETURN d.id AS id", { ids: cites, asOf }).map((r) => r.id));
    const missing = cites.filter((c) => !known.has(c));
    if (missing.length) throw new BadInput(`No decision on or before ${asOf}: ${missing.join(", ")}`);
    if (outcome === "approved" && risks.length && !conditions) throw new BadInput(`This approval creates ${risks.join(", ")}; state the conditions it is approved on.`);
    return { person, role, approver, risks, cites, reason, conditions, outcome, expires, asOf };
  }
  function decide(b) {
    if (inTransaction) throw new Error("Busy with a what-if; try again");
    db.begin();
    inTransaction = true;
    try {
      const { person, role, approver, risks, cites, reason, conditions, outcome, expires, asOf } = rules(b);
      const ids = { request: nextId("Request", "REQ"), decision: nextId("Decision", "DEC") };
      const params = { person: person.id, role: role.id, approver: approver.id, asOf, outcome, reason, conditions, expires, note: b.note ?? null, ...ids };
      write(Q.SAVE, params, 1);
      if (risks.length) write(Q.TRIGGERS, { request: ids.request, ids: risks }, risks.length);
      if (cites.length) write(Q.CITES, { decision: ids.decision, ids: cites }, cites.length);
      if (outcome === "approved") write(Q.GRANT, params, 1);
      db.commit();
      return { ...ids, person, role, approver, outcome, expires, risks, cites };
    } catch (e) {
      db.rollback();
      throw e;
    } finally {
      inTransaction = false;
    }
  }

  const timeline = () => ({ grants: rows(Q.TIMELINE_GRANTS), payments: rows(Q.TIMELINE_PAYMENTS),
    decisions: rows(Q.TIMELINE_DECISIONS), vendors: rows(Q.TIMELINE_VENDORS) });

  // ---- rewrite history (check.rewrite): an approval turned into a denial inside a rolled-back transaction, the year replayed
  function replay(asOf) {
    const out = [];
    for (const c of rows(Q.SELF_PAID, { asOf })) for (const pay of c.payments) {
      const alone = rows(Q.SCAN_ONE, { person: c.person, asOf: pay.paid_at }).some((r) => r.risk === FAKE_SUPPLIER);
      out.push({ ...pay, person: c.name, vendor: c.vendor_name, alone });
    }
    const found = rows(Q.TAINT, { asOf });
    return { payments: out, tainted: [...new Set([...found.map((t) => t.source), ...found.flatMap((t) => t.chains.flat())])].sort(cmp),
      conflicts: new Set(rows(Q.SCAN, { asOf }).map((r) => r.person + "|" + r.risk)).size };
  }
  function rewrite(decision, asOf) {
    const found = rows("MATCH (d:Decision {id: $d}) RETURN d.outcome AS outcome, toString(d.decided_at) AS decided_at", { d: decision });
    if (!found.length || found[0].outcome !== "approved" || found[0].decided_at > asOf) throw new BadInput(`${decision} is not an approval made on or before ${asOf}`);
    const before = replay(asOf);
    const run = whatif(asOf, { cuts: [["decision", decision, ""]], probe: () => replay(asOf), diff: false }), after = run.probe;
    const stopped = before.payments.filter((p, i) => p.alone && !after.payments[i].alone);
    return { decision, as_of: asOf, before, after, stopped, stopped_total: stopped.reduce((a, p) => a + p.amount, 0),
      untainted: before.tainted.filter((d) => !after.tainted.includes(d)), ms: run.ms, rolled_back: true };
  }

  // an agent's proposed change, checked before anything is saved (decide.guard)
  function guard(p, asOf) {
    let ask, grants = [], joins = [];
    if (p.kind === "approve") {
      let ok;
      try { ok = rules({ ...p, outcome: "approved", as_of: asOf }); } catch (e) { if (e instanceof BadInput) return { verdict: "refused", rule: e.message, proposal: p }; throw e; }
      ask = { person: ok.person.id, role: ok.role.id, asOf }; grants = [[ok.person.id, ok.role.id]];
    } else if (p.kind === "team_grant") { ask = { person: p.person, role: p.role, asOf }; grants = [[p.team, p.role]]; }
    else if (p.kind === "move") { ask = { person: p.person, role: p.role, asOf }; joins = [[p.person, p.team]]; }
    else throw new BadInput(`Unknown proposal '${p.kind}'`);
    const run = rehearse(ask, [], grants, joins);
    return { verdict: run.new.length ? "blocked" : "allowed", proposal: p, new: run.new, conflicts: [run.before.conflicts, run.after.conflicts], ms: run.ms, rolled_back: true };
  }

  return function api(path, body) {
    const url = new URL(path, "http://eidetic/"), ask = Object.fromEntries(url.searchParams);
    const need = (k) => { if (!ask[k]) throw new BadInput(`Missing '${k}'`); return ask[k]; };
    const needB = (k) => { if (body?.[k] == null) throw new BadInput(`Missing '${k}'`); return body[k]; };
    switch (url.pathname.slice(url.pathname.lastIndexOf("/api/"))) {
      case "/api/info": return { runtime: "browser", relate: RELATE, store: "this tab's memory", world: data.world, load_ms: loadMs };
      case "/api/worlds": return data.worlds;
      case "/api/kit": return { columns: data.columns, steps: data.steps, queries: data.queries };
      case "/api/explore": return data.explore ?? [];
      case "/api/names": return rows(Q.NAMES);
      case "/api/inbox": return inbox(ask.as_of || data.as_of);
      case "/api/check": return withQuery(check(need("person"), need("role"), need("as_of")));
      case "/api/cover": return cover(need("person"), need("role"), need("as_of"));
      case "/api/taint": return rows(Q.TAINT, { asOf: ask.as_of || data.as_of });
      case "/api/search": { const w = (need("q").toLowerCase().match(/[\p{L}\p{N}_]+[*~]?/gu) || []).join(" "); return w ? rows(Q.SEARCH, { q: w }) : []; }  // plain words, as check.words
      case "/api/timeline": return timeline();
      case "/api/scan": return { ...scan(ask.as_of || data.as_of), query: Q.SCAN.trim() };
      case "/api/payment": return payment(need("id"));
      case "/api/graph": return { nodes: rows(Q.GRAPH_NODES), links: rows(Q.GRAPH_LINKS, { asOf: need("as_of") }) };
      case "/api/explain": {
        if (ask.what === "scan") return profile(Q.SCAN, { asOf: need("as_of") });
        const found = check(need("person"), need("role"), need("as_of"), false), query = withQuery(found).query;
        return profile(query, query === Q.Q2_TOXIC_ROLE.trim() ? { role: found.role.id } : { person: found.person.id, role: found.role.id, asOf: ask.as_of });
      }
      case "/api/whatif": return rehearse({ person: needB("person"), role: needB("role"), asOf: needB("as_of") }, body.cuts ?? [], body.grants ?? [], body.joins ?? []);
      case "/api/solve": return solve(need("as_of"), ask.person ? { person: ask.person, role: need("role"), asOf: ask.as_of } : null);
      case "/api/teams": return rows(Q.TEAMS);
      case "/api/limit": {
        const params = { limit: Math.trunc(+need("amount")), asOf: need("as_of") }, bunched = rows(Q.LIMIT_BUNCHED, params);
        for (const b of bunched) b.ids.sort(cmp);
        return { ...rows(Q.LIMIT_TOTALS, params)[0], limit: params.limit, as_of: params.asOf, bunched };
      }
      case "/api/trace": {
        const t0 = performance.now(), asOf = need("as_of"), decision = need("decision"), found = rows(Q.TRACE, { decision, asOf });
        if (!found.length) throw new BadInput(`${decision}: no approval followed by payments to a supplier the same person set up, on or before ${asOf}`);
        return { ...found[0], as_of: asOf, total: found[0].payments.reduce((a, p) => a + p.amount, 0), query: Q.TRACE.trim(), ms: Math.round((performance.now() - t0) * 100) / 100 };
      }
      case "/api/rewrite": return rewrite(need("decision"), need("as_of"));
      case "/api/cypher": return cypher(needB("query"), body.params ?? {});
      case "/api/decide": return decide(body);
      case "/api/guard": return guard(body.proposal ?? {}, needB("as_of"));
      default: throw new Error("Not found");
    }
  };
}

const named = () => (new URLSearchParams(globalThis.location?.search).get("world") || "harbourline").replace(/[^a-z0-9-]/g, "");
export const ready = globalThis.EIDETIC_NO_AUTOSTART ? null : open(`worlds/${named()}.json?v=7b7a2060c0`);

// ---- a dropped-in org: CSV text to rows, and every problem named by file and line (the same checks as worlds.problems)
export function parseCsv(text) {
  const rows = [];
  let row = [], cell = "", quoted = false;
  text = text.replace(/^\uFEFF/, "");
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') { cell += '"'; i++; } else if (c === '"') quoted = false; else cell += c;
    } else if (c === '"') quoted = true;
    else if (c === ",") { row.push(cell); cell = ""; }
    else if (c === "\n" || c === "\r") { if (c === "\r" && text[i + 1] === "\n") i++; row.push(cell); rows.push(row); row = []; cell = ""; }
    else cell += c;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  const [head, ...body] = rows.filter((r) => r.length > 1 || r[0] !== "");
  return (body ?? []).map((r) => Object.fromEntries((head ?? []).map((h, i) => [h.trim(), r[i] === undefined || r[i] === "" ? null : r[i]])));
}

const LOAD_KEYS = ["people", "teams", "memberships", "permissions", "roles", "role_permissions", "risks", "grants", "history", "vendors", "payments"];
function prepare(tables) {
  const t = Object.fromEntries(LOAD_KEYS.map((k) => [k, tables[k] ?? []]));
  const history = t.history.map((h) => ({ ...h, risks: h.risks ? h.risks.split(";") : [], cites: h.cites ? h.cites.split(";") : [] }));
  return { ...t, history, team_parents: t.teams.filter((x) => x.parent_id),
    risk_permissions: t.risks.flatMap((r) => [r.perm_a, r.perm_b].map((p) => ({ risk: r.id, permission: p }))),
    approved: history.filter((h) => h.outcome === "approved") };
}

export function problems(tables, columns, limit = 30) {
  const out = [], OPTIONAL = new Set(["history", "vendors", "payments"]), DATE = /^\d{4}-\d{2}-\d{2}$/;
  const say = (x) => { if (out.length < limit) out.push(x); };
  for (const [name, cols] of Object.entries(columns)) {
    if (!(name in tables)) { if (!OPTIONAL.has(name)) say(`${name}.csv is missing (columns: ${cols.join(", ")})`); continue; }
    const rows = tables[name], missing = cols.filter((c) => rows.length && !(c in rows[0]));
    if (missing.length) say(`${name}.csv lacks column(s): ${missing.join(", ")}`);
  }
  if (out.length) return out;
  const t = Object.fromEntries(Object.keys(columns).map((k) => [k, tables[k] ?? []]));
  const ids = {};
  for (const name of ["people", "teams", "permissions", "roles", "risks", "vendors", "payments"]) {
    const seen = new Set();
    t[name].forEach((r, i) => {
      if (!r.id) say(`${name}.csv line ${i + 2}: empty id`);
      else if (seen.has(r.id)) say(`${name}.csv line ${i + 2}: id ${r.id} appears twice`);
      seen.add(r.id);
    });
    ids[name] = seen;
  }
  const shared = [...ids.people].filter((x) => ids.teams.has(x)).sort();
  if (shared.length) say(`people and teams share ids: ${shared.slice(0, 5).join(", ")}`);
  const holders = new Set([...ids.people, ...ids.teams]);
  const ref = (name, col, pool, label, required = true) => t[name].forEach((r, i) => {
    const v = r[col] ?? null;
    if (v === null && !required) return;
    if (!pool.has(v)) say(`${name}.csv line ${i + 2}: ${col} '${v}' is not a known ${label}`);
  });
  const dates = (name, col, required) => t[name].forEach((r, i) => {
    const v = r[col] ?? null;
    if ((v || required) && !DATE.test(v ?? "")) say(`${name}.csv line ${i + 2}: ${col} '${v}' is not a date like 2026-12-10`);
  });
  ref("teams", "parent_id", ids.teams, "team", false);
  ref("memberships", "person_id", holders, "person or team");
  ref("memberships", "team_id", ids.teams, "team");
  ref("roles", "owner_id", ids.people, "person", false);
  ref("role_permissions", "role_id", ids.roles, "role");
  ref("role_permissions", "permission_id", ids.permissions, "permission");
  ref("grants", "holder_id", holders, "person or team");
  ref("grants", "role_id", ids.roles, "role");
  dates("grants", "since", true);
  dates("grants", "expires", false);
  t.teams.forEach((r, i) => { if (!/^\d+$/.test(r.level ?? "")) say(`teams.csv line ${i + 2}: level '${r.level}' is not a whole number`); });
  t.risks.forEach((r, i) => {
    for (const col of ["perm_a", "perm_b"]) if (!ids.permissions.has(r[col])) say(`risks.csv line ${i + 2}: ${col} '${r[col]}' is not a known permission`);
    if (r.perm_a === r.perm_b) say(`risks.csv line ${i + 2}: a forbidden pair needs two different permissions`);
  });
  ref("history", "person_id", ids.people, "person");
  ref("history", "approver_id", ids.people, "person");
  ref("history", "role_id", ids.roles, "role");
  dates("history", "decided_at", true);
  dates("history", "expires", false);
  t.history.forEach((r, i) => { if (!["approved", "denied"].includes(r.outcome)) say(`history.csv line ${i + 2}: outcome must be approved or denied`); });
  ref("vendors", "created_by", ids.people, "person");
  dates("vendors", "created_at", true);
  ref("payments", "vendor_id", ids.vendors, "supplier");
  ref("payments", "run_by", ids.people, "person");
  dates("payments", "paid_at", true);
  t.payments.forEach((r, i) => { if (!/^-?\d+$/.test(r.amount ?? "")) say(`payments.csv line ${i + 2}: amount '${r.amount}' is not whole dollars`); });
  if (!t.people.length) say("people.csv has no rows");
  return out;
}
