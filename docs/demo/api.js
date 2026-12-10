// The browser-only Eidetic: the same Cypher as the Python server, run on Relate compiled to WebAssembly.
// Built into docs/demo by `python -m eidetic site`; data.json holds the seed graph, the queries and the inbox.
import init, { RelateDb } from "https://cdn.jsdelivr.net/npm/@relate/relate-wasm@1.6.0/relate.js";

class BadInput extends Error {}
const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);  // Python's string order, not the locale's

async function start() {
  const [data] = await Promise.all([fetch("data.json").then((r) => r.json()), init()]);
  const db = new RelateDb();
  const Q = data.queries;
  const envelope = (query, params) => {
    const out = JSON.parse(db.execute(query, params ? JSON.stringify(params) : null));
    if (out.error) throw new Error(out.error);
    return out;
  };
  const rows = (query, params) => envelope(query, params).rows;

  // Load the seed: one CREATE per label or link type, turning ISO strings back into dates.
  const dated = (keys, v) => keys.map((k) => `, ${v}.${k} = date(x.p.${k})`).join("");
  const groups = (items, key) => items.reduce((g, x) => ((g[key(x)] ??= []).push(x), g), {});
  for (const ns of Object.values(groups(data.graph.nodes, (n) => n.l.join(":") + "|" + n.d))) {
    rows(`UNWIND $xs AS x CREATE (n:${ns[0].l.join(":")}) SET n = x.p, n._k = x.k${dated(ns[0].d, "n")}`, { xs: ns });
  }
  for (const rs of Object.values(groups(data.graph.rels, (r) => r.t + "|" + r.d))) {
    rows(`UNWIND $xs AS x MATCH (a {_k: x.a}), (b {_k: x.b}) CREATE (a)-[r:${rs[0].t}]->(b) SET r = x.p${dated(rs[0].d, "r")}`, { xs: rs });
  }
  rows("MATCH (n) REMOVE n._k");

  const perms = () => Object.fromEntries(rows(Q.PERMISSIONS).map((p) => [p.id, { name: p.name, system: p.system }]));

  function find(kind, text) {
    const matches = rows(kind === "person" ? Q.Q6_PERSON : Q.Q6_ROLE, { text });
    if (matches.length === 1) return matches[0];
    if (matches.length) throw new BadInput(`'${text}' matches several ${kind}s; use an id: ${matches.map((m) => m.id).join(", ")}`);
    const t = text.toLowerCase();
    const close = rows(Q.ALL_NAMES[kind]).map((r) => r.name).filter((n) => n.toLowerCase().includes(t) || t.includes(n.toLowerCase().split(" ")[0])).slice(0, 3);
    throw new BadInput(`No ${kind} '${text}'.${close.length ? ` Did you mean: ${close.join(", ")}?` : ""}`);
  }

  function check(personText, roleText, asOf) {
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
    if (list.length) addFixes(list, role, asOf);
    const holds = rows(Q.Q3_HOLDS_ROLE, ask), owner = rows(Q.Q5_OWNER, { role: role.id });
    return { person, role, as_of: asOf, owner: owner[0] ?? null,
      holds_role: holds.length ? { route: holds[0].route, expires: holds[0].expires } : null,
      risks: list, permissions: perms() };
  }

  // The single changes that would remove each risk, and who else each one takes access from (as in check.py).
  function addFixes(risks, role, asOf) {
    const routes = {}, names = {}, gives = {};
    for (const row of rows(Q.ALL_ROUTES, { asOf })) {
      (routes[row.person] ??= []).push(row.ids);
      row.ids.forEach((id, i) => (names[id] = row.names[i]));
    }
    for (const row of rows(Q.ROLE_GRANTS)) (gives[row.role] ??= new Set()).add(row.perm);
    for (const p of rows(Q.ALL_NAMES_IDS)) names[p.id] = p.name;
    const roots = new Set(rows(Q.ROOT_TEAMS).map((r) => r.id));
    const grants = (role, perm) => gives[role]?.has(perm) ?? false;

    const losers = (reaches, through) => Object.entries(routes).filter(([, held]) => {
      const reach = held.filter(reaches);
      return reach.length && reach.every(through);
    }).map(([person]) => person);
    const people = (ids) => {
      const shown = [...ids].sort((a, b) => cmp(names[a], names[b])).slice(0, 3).map((i) => names[i]);
      const more = ids.length - shown.length;
      return shown.join(", ") + (more ? ` and ${more} more` : "");
    };
    const loseText = (lose, what, nobody) => !lose.length ? nobody
      : `${lose.length} ${lose.length === 1 ? "person loses" : "people lose"} ${what}: ${people(lose)}`;
    const crosses = ([kind, a, b], ids) => kind === "member" ? ids[0] === a && ids.length > 3 && ids[1] === b
      : kind === "grant" ? ids.at(-3) === a && ids.at(-2) === b : ids.at(-2) === a && ids.at(-1) === b;

    for (const risk of risks) {
      const fixes = new Map();
      const add = (key, fix) => { const k = key.join("|"); if (!fixes.has(k)) fixes.set(k, { key, fix }); };
      if (risk.toxic_role) {
        for (const perm of risk.would_gain) {
          const lose = losers((ids) => grants(ids.at(-1), perm), (ids) => ids.at(-1) === role.id);
          fixes.set(["perm", role.id, perm].join("|"), { key: ["perm", role.id, perm], fix: { cut: [role.name, perm],
            change: `Take ${perm} out of the ${role.name} role`, count: lose.length,
            effect: loseText(lose, perm, `Nobody holds ${role.name} today, so no one's access changes`) } });
        }
      }
      for (const route of risk.routes) {
        const ids = route.ids;  // person, teams..., role, permission
        const [person, holder, via, perm] = [ids[0], ids.at(-3), ids.at(-2), ids.at(-1)];
        if (ids.length > 3) {
          const team = ids[1], mine = routes[person] ?? [];
          // roles every one of whose routes runs through this team; company-wide roles come back with any team
          const lost = [...new Set(mine.filter((x) => mine.filter((y) => y.at(-1) === x.at(-1)).every((y) => y.length > 2 && y[1] === team)
            && !mine.some((y) => y.at(-1) === x.at(-1) && roots.has(y.at(-2)))).map((x) => x.at(-1)))].sort((a, b) => cmp(names[a], names[b]));
          add(["member", person, team], { cut: [names[person], names[team]], change: `Take ${names[person]} out of ${names[team]}`, count: 1,
            effect: lost.length ? `Only ${names[person]}, who loses every role that comes through ${names[team]}: ` + lost.map((r) => names[r]).join(", ")
              : `Only ${names[person]}, and nothing is lost: every role also comes through another team` });
        }
        let lose = losers((x) => x.at(-1) === via, (x) => x.at(-2) === holder);
        const granted = route.decision ? ` (granted by ${route.decision})` : "";
        add(["grant", holder, via], { cut: [names[holder], names[via]], change: `Take ${names[via]} away from ${names[holder]}${granted}`, count: lose.length,
          effect: loseText(lose, names[via], `Nobody loses ${names[via]}: everyone who has it this way also has it another way`) });
        lose = losers((x) => grants(x.at(-1), perm), (x) => x.at(-1) === via);
        add(["perm", via, perm], { cut: [names[via], perm], change: `Take ${perm} out of the ${names[via]} role`, count: lose.length,
          effect: loseText(lose, perm, `Nobody loses ${perm}: everyone who has it this way also has it another way`) });
      }
      // a change removes the conflict only if every route runs through it; stable sort keeps first-seen order on ties
      risk.fixes = [...fixes.values()].map(({ key, fix }) => ({ ...fix, removes: risk.toxic_role || risk.routes.every((r) => crosses(key, r.ids)) }))
        .sort((a, b) => (a.removes === b.removes ? 0 : a.removes ? -1 : 1) || a.count - b.count);
    }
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

  const withQuery = (found) => {
    const toxic = found.risks.length && found.risks.every((r) => r.toxic_role);  // risky by itself: found by Q2
    return { ...found, query: (toxic ? Q.Q2_TOXIC_ROLE : Q.Q1_RISKS).trim() };
  };

  function inbox(asOf) {
    return { as_of: asOf, requests: data.inbox.map(([ticket, person, role, requested, why]) => {
      const r = check(person, `ROLE-${role}`, asOf), done = rows(Q.DECIDED, { ticket });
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
  function decide(b) {
    const outcome = b.outcome, reason = String(b.reason ?? "").trim(), conditions = String(b.conditions ?? "").trim() || null;
    const expires = b.expires || null, asOf = b.as_of;
    if (!["approved", "denied"].includes(outcome)) throw new BadInput("Outcome must be approved or denied.");
    if (reason.length < 10) throw new BadInput("Give a reason of at least 10 characters.");
    if (outcome === "denied" && expires) throw new BadInput("A denial has no expiry; leave --expires out.");
    if (outcome === "approved") {
      if (!expires) throw new BadInput("An approval needs an expiry date (--expires).");
      const days = (Date.parse(expires) - Date.parse(asOf)) / 86400000;
      if (!(days > 0 && days <= 365)) throw new BadInput(`Expiry must be after ${asOf} and at most 365 days later.`);
    }
    const cites = [...new Set((b.cites ?? []).map((c) => c.trim().toUpperCase()).filter(Boolean))].sort(cmp);
    db.begin();
    try {
      const found = check(b.person, b.role, asOf), person = found.person, role = found.role;  // never trust the caller about risks
      const approver = find("person", b.approver), risks = found.risks.map((r) => r.risk);
      if (approver.id === person.id) throw new BadInput("People cannot approve or deny their own request.");
      if (outcome === "approved" && found.holds_role && !found.holds_role.expires) throw new BadInput(`${person.name} already holds ${role.name} with no expiry.`);
      const known = new Set(rows("MATCH (d:Decision) WHERE d.id IN $ids AND d.decided_at <= date($asOf) RETURN d.id AS id", { ids: cites, asOf }).map((r) => r.id));
      const missing = cites.filter((c) => !known.has(c));
      if (missing.length) throw new BadInput(`No decision on or before ${asOf}: ${missing.join(", ")}`);
      if (outcome === "approved" && risks.length && !conditions) throw new BadInput(`This approval creates ${risks.join(", ")}; state the conditions (--conditions).`);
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
    }
  }

  return function api(path, body) {
    const url = new URL(path, location.href), ask = Object.fromEntries(url.searchParams);
    const need = (k) => { if (!ask[k]) throw new BadInput(`Missing '${k}'`); return ask[k]; };
    switch (url.pathname.slice(url.pathname.lastIndexOf("/api/"))) {
      case "/api/names": return rows(Q.NAMES);
      case "/api/inbox": return inbox(ask.as_of || data.as_of);
      case "/api/check": return withQuery(check(need("person"), need("role"), need("as_of")));
      case "/api/scan": return { ...scan(ask.as_of || data.as_of), query: Q.SCAN.trim() };
      case "/api/payment": return payment(need("id"));
      case "/api/graph": return { nodes: rows(Q.GRAPH_NODES), links: rows(Q.GRAPH_LINKS, { asOf: need("as_of") }) };
      case "/api/explain": {
        if (ask.what === "scan") return profile(Q.SCAN, { asOf: need("as_of") });
        const found = check(need("person"), need("role"), need("as_of")), query = withQuery(found).query;
        return profile(query, query === Q.Q2_TOXIC_ROLE.trim() ? { role: found.role.id } : { person: found.person.id, role: found.role.id, asOf: ask.as_of });
      }
      case "/api/decide": return decide(body);
      default: throw new Error("Not found");
    }
  };
}

export const ready = start();
