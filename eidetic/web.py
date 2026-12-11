"""One-screen browser view: `python -m eidetic ui`. Standard library only; works on data/work."""
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import db, queries
from .check import BadInput, check, cover, limit, payment, profile, rehearse, rewrite, scan, search, solve, taint, escalations, timeline, trace
from . import aws, seal, worlds
from .decide import decide, guard
from .queries import Q1_RISKS, Q2_TOXIC_ROLE, SCAN, active

STATIC = Path(__file__).with_name("static")
ASSETS = {p.name: p for p in STATIC.glob("*.js")} | {p.name: p for p in STATIC.glob("*.css")}
PAGE = STATIC / "panel.html"
CLASSIC = STATIC / "index.html"  # the earlier one-screen view, kept at /classic
FONTS = {p.name: p for p in (STATIC / "fonts").glob("*.woff2")}
def with_query(found):
    # a role that is risky by itself is found by Q2, not by the route query
    toxic = found["risks"] and all(r["toxic_role"] for r in found["risks"])
    return {**found, "query": (Q2_TOXIC_ROLE if toxic else Q1_RISKS).strip()}


LOCK = threading.Lock()  # one store operation at a time; Relate's thread safety is unproven

NAMES = """
MATCH (p:Person) RETURN 'person' AS kind, p.id AS id, p.name AS name, p.title + ', ' + p.dept AS detail
UNION ALL
MATCH (r:Role) OPTIONAL MATCH (r)-[:OWNED_BY]->(o:Person)
RETURN 'role' AS kind, r.id AS id, r.name AS name, r.system + ', owner ' + coalesce(o.name, 'none') AS detail
"""
DECIDED = """
MATCH (d:Decision)-[:ON]->(q:Request {note: $ticket}) OPTIONAL MATCH (d)-[:DECIDED_BY]->(a:Person)
OPTIONAL MATCH (d)-[:CITES]->(c:Decision)
WITH d, q, a, collect(c.id) AS cites
RETURN d.id AS decision, q.id AS request, d.outcome AS outcome, d.reason AS reason, d.conditions AS conditions,
  toString(d.decided_at) AS decided_at, toString(d.expires) AS expires, a.name AS approver, cites ORDER BY d.id DESC LIMIT 1
"""
GRAPH_NODES = """
MATCH (n) WHERE n:Person OR n:Team OR n:Role OR n:Permission OR n:Risk
RETURN n.id AS id, coalesce(n.name, n.id) AS name, labels(n)[0] AS kind
"""
GRAPH_LINKS = f"""
MATCH (a)-[r:MEMBER_OF|GRANTS|PART_OF]->(b) RETURN a.id AS source, b.id AS target, type(r) AS kind
UNION ALL
MATCH (a)-[h:HAS_ROLE]->(b) WHERE {active('h')} RETURN a.id AS source, b.id AS target, type(h) AS kind
"""


def world(name=None):
    """A world's description and its working store, made from its seed the first time. Default: Harbourline."""
    found = {w["name"]: w for w in worlds.listed()}
    meta = found.get(name or "harbourline")
    if meta is None:
        raise BadInput(f"No world called {name!r}. Worlds: {', '.join(found)}")
    seed = meta.pop("seed")
    work = db.WORK if meta["name"] == "harbourline" else seed.parent / "work"  # never a seed: the view writes here
    if not work.exists():
        from .build import reset
        reset(work, seed, seed.parent / "csv") if meta["name"] != "harbourline" else reset()
    return meta, work


def inbox(conn, as_of, items):
    """The waiting requests, each with what a check finds and any decision already recorded for it."""
    out = []
    for ticket, person, role, requested, why in items:
        result = check(conn, person, role, as_of, fixes=False)
        done = db.rows(conn, DECIDED, {"ticket": ticket})
        out.append({"ticket": ticket, "requested": requested, "justification": why,
                    "person": result["person"], "role": result["role"],
                    "risks": [r["risk"] for r in result["risks"]], "decision": done[0] if done else None,
                    "severity": "high" if any(r["severity"] == "high" for r in result["risks"])
                    else result["risks"][0]["severity"] if result["risks"] else None})
    return {"as_of": as_of, "requests": out}


def explore():
    """The numbered queries in docs/explore.md, for the panel's terminal."""
    text = (db.ROOT / "docs" / "explore.md").read_text(encoding="utf-8")
    return [{"title": re.sub(r"^\d+\.\s*", "", title), "query": query.strip()}
            for title, query in re.findall(r"^## (\d+\..*?)\n.*?```cypher\n(.*?)```", text, flags=re.S | re.M)]


def kit():
    """What a page needs to load and check a dropped-in org with relate-wasm: the same columns, statements and queries."""
    from . import build, decide as decide_mod, queries as q
    found = {k: v for k, v in vars(q).items() if k.isupper()}
    found |= {k: globals()[k] for k in ("NAMES", "DECIDED", "GRAPH_NODES", "GRAPH_LINKS")}
    found |= {k: getattr(decide_mod, k) for k in ("SAVE", "TRIGGERS", "CITES", "GRANT")}
    found["LABELS"] = list(build.LABELS)
    found |= {"SEAL_FACTS": seal.FACTS, "SEAL_SET": seal.SET}
    found["AWS_PAIRS"] = [list(x) for x in aws.PAIRS]
    return {"columns": worlds.COLUMNS, "steps": build.STEPS, "queries": found}


def explain(conn, ask):
    """The profiled plan behind what the page shows: the request's check, or the company-wide scan."""
    if ask.get("what") == "scan":
        return profile(conn, SCAN, {"asOf": ask["as_of"]})
    found = check(conn, ask["person"], ask["role"], ask["as_of"], fixes=False)
    query = with_query(found)["query"]
    params = {"role": found["role"]["id"]} if query == Q2_TOXIC_ROLE.strip() else         {"person": found["person"]["id"], "role": found["role"]["id"], "asOf": ask["as_of"]}
    return profile(conn, query, params)


def plain(value):
    """Nodes, relationships and dates as JSON, shaped like relate-wasm's values so both consoles print the same."""
    if hasattr(value, "labels"):
        return {"kind": "node", "id": value.id, "labels": list(value.labels), "properties": dict(value.properties)}
    if hasattr(value, "start_node"):
        return {"kind": "relationship", "id": value.id, "type": value.type, "start": value.start, "end": value.end,
                "properties": dict(value.properties)}
    return str(value)


def console(conn, query, params, limit=200):
    """Run one statement for the Cypher console, with Relate's own timings."""
    try:
        cursor = conn.execute(query, params)
    except Exception as error:
        if "WriteOnReadOnly" in str(error):  # the same words as the browser build's console
            raise BadInput("Refused: the terminal is read-only. Nothing was saved.") from None
        raise
    rows = [dict(r) for r in cursor.fetchmany(limit + 1)] if cursor.description else []
    summary = cursor.consume()
    out = {"columns": [d[0] for d in cursor.description or []], "rows": rows[:limit], "more": len(rows) > limit,
           "ms": {k: getattr(summary, k, None) for k in ("parse_ms", "plan_ms", "execute_ms", "elapsed_ms")}}
    if getattr(summary, "plan", None):
        out["plan"] = summary.plan
    return out


def run(read_only, work, name=None):
    with LOCK:
        meta, store = world(name)
        conn = db.connect(store, read_only=read_only)
        try:
            return work(conn, meta) if work.__code__.co_argcount == 2 else work(conn)
        finally:
            conn.close()


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, default=plain).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def trusted(self):
        """Refuse other sites' pages and DNS rebinding: only our own host name, JSON for writes."""
        port = self.server.server_address[1]
        if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            self.send(403, {"error": "Open this page at http://127.0.0.1:%d/" % port})
            return False
        return True

    def do_GET(self):
        if not self.trusted():
            return
        url = urlparse(self.path)
        ask = {k: v[0] for k, v in parse_qs(url.query).items()}
        get = lambda work: run(True, work, ask.get("world"))
        try:
            if url.path in ("/", "/classic"):
                self.send(200, (PAGE if url.path == "/" else CLASSIC).read_bytes(), "text/html; charset=utf-8")
            elif url.path[1:] in ASSETS:
                kind = "text/javascript" if url.path.endswith(".js") else "text/css"
                self.send(200, ASSETS[url.path[1:]].read_bytes(), kind + "; charset=utf-8")
            elif url.path.startswith("/fonts/") and url.path[7:] in FONTS:
                self.send(200, FONTS[url.path[7:]].read_bytes(), "font/woff2")
            elif url.path == "/api/names":
                self.send(200, get(lambda c: db.rows(c, NAMES)))
            elif url.path == "/api/inbox":
                # the world's own today, so the demo reads the same whenever it is opened
                self.send(200, get(lambda c, w: inbox(c, ask.get("as_of") or w["as_of"], w["inbox"])))
            elif url.path == "/api/check":
                self.send(200, get(lambda c: with_query(check(c, ask["person"], ask["role"], ask["as_of"]))))
            elif url.path == "/api/scan":
                self.send(200, get(lambda c, w: dict(scan(c, ask.get("as_of") or w["as_of"]), query=SCAN.strip())))
            elif url.path == "/api/explain":
                self.send(200, get(lambda c: explain(c, ask)))
            elif url.path == "/api/payment":
                self.send(200, get(lambda c: payment(c, ask["id"])))
            elif url.path == "/api/info":
                from importlib.metadata import version
                self.send(200, get(lambda c, w: {"runtime": "python", "relate": f"relate-db {version('relate-db')}",
                                                 "store": "data/work" if w["name"] == "harbourline" else f"data/worlds/{w['name']}/work",
                                                 "world": w, "load_ms": None}))
            elif url.path == "/api/explore":
                self.send(200, explore())
            elif url.path == "/api/kit":
                self.send(200, kit())
            elif url.path == "/api/worlds":
                self.send(200, [{k: v for k, v in w.items() if k not in ("seed", "inbox")} for w in worlds.listed()])
            elif url.path == "/api/cover":
                self.send(200, get(lambda c: cover(c, ask["person"], ask["role"], ask["as_of"])))
            elif url.path == "/api/solve":  # no person: everyone holding a forbidden pair on as_of
                self.send(200, get(lambda c: solve(c, ask["as_of"], {"person": ask["person"], "role": ask["role"], "asOf": ask["as_of"]} if ask.get("person") else None)))
            elif url.path == "/api/limit":
                self.send(200, get(lambda c: limit(c, int(ask["amount"]), ask["as_of"])))
            elif url.path == "/api/trace":
                self.send(200, get(lambda c: trace(c, ask["decision"], ask["as_of"])))
            elif url.path == "/api/rewrite":
                self.send(200, get(lambda c: rewrite(c, ask["decision"], ask["as_of"])))
            elif url.path == "/api/teams":
                self.send(200, get(lambda c: db.rows(c, queries.TEAMS)))
            elif url.path == "/api/verify":
                self.send(200, get(lambda c: seal.verify(c)))
            elif url.path == "/api/admin_roles":
                self.send(200, get(lambda c: db.rows(c, queries.META_ROLES, {"meta": list(queries.META)})))
            elif url.path == "/api/escalation":
                self.send(200, get(lambda c, w: escalations(c, ask.get("as_of") or w["as_of"])))
            elif url.path == "/api/taint":
                self.send(200, get(lambda c, w: taint(c, ask.get("as_of") or w["as_of"])))
            elif url.path == "/api/search":
                self.send(200, get(lambda c: search(c, ask["q"])))
            elif url.path == "/api/timeline":
                self.send(200, get(lambda c: timeline(c)))
            elif url.path == "/api/graph":
                self.send(200, get(lambda c: {
                    "nodes": db.rows(c, GRAPH_NODES), "links": db.rows(c, GRAPH_LINKS, {"asOf": ask["as_of"]})}))
            else:
                self.send(404, {"error": "Not found"})
        except (BadInput, KeyError) as error:
            self.send(400, {"error": str(error) if isinstance(error, BadInput) else f"Missing {error}"})
        except Exception as error:  # a Relate error (bad search text, say): report it rather than drop the connection
            self.send(500, {"error": str(error)})

    def do_POST(self):
        if not self.trusted():
            return
        if self.path not in ("/api/decide", "/api/whatif", "/api/cypher", "/api/guard"):
            return self.send(404, {"error": "Not found"})
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self.send(415, {"error": "Send JSON"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            if self.path == "/api/whatif":  # read-only: the changes are rolled back, and Relate refuses to commit them anyway
                ask = {"person": body["person"], "role": body["role"], "asOf": body["as_of"]}
                return self.send(200, run(True, lambda c: rehearse(c, ask, body.get("cuts") or [], body.get("grants") or [], body.get("joins") or []), body.get("world")))
            if self.path == "/api/guard":  # read-only: an agent's proposal is checked and rolled back, never saved
                return self.send(200, run(True, lambda c: guard(c, body.get("proposal") or {}, body["as_of"]), body.get("world")))
            if self.path == "/api/cypher":  # the console: a read-only connection, so any write is refused
                return self.send(200, run(True, lambda c: console(c, body["query"], body.get("params") or {}), body.get("world")))
            self.send(200, run(False, lambda c: decide(
                c, body["person"], body["role"], outcome=body["outcome"], reason=body["reason"],
                approver_text=body["approver"], as_of=body["as_of"], expires=body.get("expires") or None,
                conditions=body.get("conditions"), cites=body.get("cites") or [], note=body.get("note")), body.get("world")))
        except (BadInput, ValueError) as error:
            self.send(400, {"error": str(error)})
        except (KeyError, TypeError) as error:
            self.send(400, {"error": f"Missing or wrong field: {error}"})
        except Exception as error:  # the console's own Cypher errors, and a write the read-only store refuses
            self.send(400 if self.path == "/api/cypher" else 500, {"error": str(error)})

    def log_message(self, *args):
        pass


def serve(port=8457):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Eidetic is open at http://127.0.0.1:{server.server_address[1]}/  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
