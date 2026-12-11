import hashlib
import http.client
import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.parse
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from eidetic import db, web, worlds
from eidetic.build import build


def hashes(folder):
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


class Served(unittest.TestCase):
    """A real server on a temp copy of the store; no tests of its own."""

    @classmethod
    def setUpClass(cls):
        cls.seed_before = hashes(db.SEED)
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        build(Path(cls.tmp.name, "seed"))
        shutil.copytree(Path(cls.tmp.name, "seed"), Path(cls.tmp.name, "work"))
        shutil.copytree(worlds.WORLDS, Path(cls.tmp.name, "worlds"), ignore=shutil.ignore_patterns("work"))
        cls.patch = mock.patch.object(db, "WORK", Path(cls.tmp.name, "work"))
        cls.patch.start()
        cls.patch_worlds = mock.patch.object(worlds, "WORLDS", Path(cls.tmp.name, "worlds"))
        cls.patch_worlds.start()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.patch.stop()
        cls.patch_worlds.stop()
        cls.tmp.cleanup()

    def call(self, method, path, body=None, host=None, kind="application/json"):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        headers = {"Host": host or f"127.0.0.1:{self.port}"}
        if body is not None:
            headers["Content-Type"] = kind
        conn.request(method, path, json.dumps(body) if body is not None else None, headers)
        res = conn.getresponse()
        data = res.read()
        conn.close()
        return res.status, data


class BrowserView(Served):
    def test_page_check_and_graph(self):
        status, page = self.call("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"panel.js", page)
        self.assertIn(b"Access requests", self.call("GET", "/classic")[1])
        self.assertEqual(self.call("GET", "/panel.js")[0], 200)
        explore = json.loads(self.call("GET", "/api/explore")[1])
        self.assertGreaterEqual(len(explore), 10)
        for x in explore:  # every documented query runs on the console as written
            status, out = self.call("POST", "/api/cypher", {"query": x["query"]})
            self.assertEqual(status, 200, f"{x['title']}: {out[:200]}")
        self.assertEqual(self.call("GET", "/fonts/ibm-plex-sans-latin-400-normal.woff2")[0], 200)
        self.assertEqual(self.call("GET", "/fonts/../web.py")[0], 404)
        status, data = self.call("GET", "/api/check?person=Priya+Nair&role=Payment+Approver&as_of=2026-12-10")
        self.assertEqual(json.loads(data)["risks"][0]["risk"], "RISK-01")
        graph = json.loads(self.call("GET", "/api/graph?as_of=2026-12-10")[1])
        ids = {n["id"] for n in graph["nodes"]}
        self.assertTrue({"P-0219", "RISK-01", "FK01"} <= ids)
        self.assertTrue(all(l["source"] in ids and l["target"] in ids for l in graph["links"]))
        status, data = self.call("GET", "/api/check?person=Nobody&role=Payment+Approver&as_of=2026-12-10")
        self.assertEqual(status, 400)

    def test_decide_saves_and_refuses(self):
        decision = {"person": "Priya Nair", "role": "Payment Approver", "outcome": "denied",
                    "reason": "No second approver this week", "approver": "Dana Whitfield",
                    "as_of": "2026-12-10", "cites": ["DEC-0003"], "note": "AR-2051"}
        status, data = self.call("POST", "/api/decide", decision)
        self.assertEqual(status, 200, data)
        saved = json.loads(data)["decision"]
        check = json.loads(self.call("GET", "/api/check?person=Priya+Nair&role=Payment+Approver&as_of=2026-12-10")[1])
        past = {p["decision"]: p for p in check["risks"][0]["precedents"]}
        self.assertEqual(past[saved]["cites"], ["DEC-0003"])
        self.assertIn(saved, past["DEC-0003"]["cited_by"])
        inbox = json.loads(self.call("GET", "/api/inbox")[1])
        self.assertEqual(inbox["as_of"], "2026-12-10")
        inbox = {i["ticket"]: i for i in inbox["requests"]}
        self.assertEqual((inbox["AR-2051"]["decision"]["decision"], inbox["AR-2051"]["risks"]), (saved, ["RISK-01"]))
        self.assertIsNone(inbox["AR-2050"]["decision"])
        self.assertEqual(inbox["AR-2040"]["risks"], [])
        status, data = self.call("POST", "/api/decide", dict(decision, approver="Priya Nair"))
        self.assertEqual(status, 400)
        self.assertIn(b"own request", data)

    def test_engine_endpoints(self):
        get = lambda path: (lambda s, d: (s, json.loads(d)))(*self.call("GET", path))
        s, cover = get("/api/cover?person=Priya+Nair&role=Payment+Approver&as_of=2026-12-10")
        self.assertEqual(s, 200)
        self.assertTrue(cover["candidates"] and cover["candidates"][0]["proof"]["conflicts"] == 0)
        self.assertEqual(get("/api/taint?as_of=2026-12-10")[1][0]["total"], 29375)
        self.assertEqual({h["decision"] for h in get("/api/search?q=leave")[1][:2]}, {"DEC-0001", "DEC-0002"})  # both reasons say leave
        self.assertIn("DEC-0010", [h["decision"] for h in get("/api/search?q=approval")[1]])  # "approvals": letter pieces, not the full-text index
        self.assertEqual(len(get("/api/timeline")[1]["payments"]), 214)
        self.assertEqual(get("/api/info")[1]["relate"], "relate-db 1.5.0")
        before = self.call("GET", "/api/check?person=Priya+Nair&role=Payment+Approver&as_of=2026-12-10")[1]
        s, data = self.call("POST", "/api/whatif", {"person": "P-0219", "role": "ROLE-PAY-APPROVER", "as_of": "2026-12-10",
                                                    "cuts": [["member", "P-0219", "T-004"]]})
        self.assertEqual(s, 200, data)
        run = json.loads(data)
        self.assertEqual((run["before"]["risks"], run["after"]["risks"], run["rolled_back"]), (["RISK-01"], [], True))
        after = self.call("GET", "/api/check?person=Priya+Nair&role=Payment+Approver&as_of=2026-12-10")[1]
        same = lambda raw: [(r["routes"], [(f["change"], f["effect"]) for f in r["fixes"]]) for r in json.loads(raw)["risks"]]
        self.assertEqual(same(after), same(before))  # the what-if left nothing behind
        s, data = self.call("POST", "/api/cypher", {"query": "MATCH (p:Person) RETURN count(p) AS n"})
        self.assertEqual((s, json.loads(data)["rows"]), (200, [{"n": 300}]))
        s, data = self.call("POST", "/api/cypher", {"query": "MATCH (p:Person) DETACH DELETE p"})
        self.assertEqual(s, 400, data)
        self.assertIn("read-only", json.loads(data)["error"])
        self.assertEqual(json.loads(self.call("POST", "/api/cypher", {"query": "MATCH (p:Person) RETURN count(p) AS n"})[1])["rows"], [{"n": 300}])
        # nodes and relationships come back as plain objects, as the browser build returns them
        s, data = self.call("POST", "/api/cypher", {"query": "MATCH (p:Person {id: 'P-0219'})-[r:MEMBER_OF]->(t:Team) RETURN p, r, t LIMIT 1"})
        self.assertEqual(s, 200, data)
        row = json.loads(data)["rows"][0]
        self.assertEqual((row["p"]["kind"], row["p"]["properties"]["name"], row["r"]["kind"], row["r"]["type"]), ("node", "Priya Nair", "relationship", "MEMBER_OF"))
        for text in ['*', '" OR', "NOT", "   "]:  # typed punctuation is never a parser error
            self.assertEqual(self.call("GET", "/api/search?q=" + urllib.parse.quote(text))[0], 200, text)
        self.assertEqual(self.call("GET", "/api.js")[0], 200)

    def test_other_sites_are_refused(self):
        self.assertEqual(self.call("GET", "/api/names", host="evil.example:80")[0], 403)
        self.assertEqual(self.call("POST", "/api/decide", {"x": 1}, kind="text/plain")[0], 415)
        self.assertEqual(hashes(db.SEED), self.seed_before)


if __name__ == "__main__":
    unittest.main()


class Site(unittest.TestCase):
    """The GitHub Pages build: every query api.js asks for is shipped, and docs/demo is current."""

    def test_site(self):
        import re
        from eidetic.site import OUT, build_site
        with tempfile.TemporaryDirectory() as tmp:
            out = build_site(Path(tmp) / "demo")
            names = sorted(f.name for f in (out / "worlds").glob("*.json"))
            self.assertEqual(names, ["harbourline.json", "iam-vulnerable.json"])
            used = set(re.findall(r"\bQ\.([A-Z0-9_]+)", (out / "api.js").read_text(encoding="utf-8")))
            for name in names:
                data = json.loads((out / "worlds" / name).read_text(encoding="utf-8"))
                self.assertEqual(used - set(data["queries"]), set())
                self.assertEqual([w["name"] for w in data["worlds"]], ["harbourline", "iam-vulnerable"])
                self.assertTrue(data["inbox"], name)
            data = json.loads((out / "worlds" / "harbourline.json").read_text(encoding="utf-8"))
            self.assertEqual((len(data["graph"]["nodes"]), len(data["graph"]["rels"])), (645, 987))
            self.assertIn("EIDETIC_API", (out / "index.html").read_text(encoding="utf-8"))
            for name in ["index.html", "classic.html", "api.js", "panel.js"] + [f"worlds/{n}" for n in names]:
                self.assertEqual((OUT / name).read_bytes(), (out / name).read_bytes(), f"run: python -m eidetic site ({name} is stale)")
            self.assertFalse((OUT / "data.json").exists(), "docs/demo/data.json is left over")

def canon(value):
    """Answers as comparable text: timings dropped, and lists sorted, since row order may differ where a query sets none."""
    if isinstance(value, dict):
        return {k: canon(v) for k, v in sorted(value.items())
                if not (k == "ms" or k.endswith("_ms") or k in ("plan", "steps", "query"))}
    if isinstance(value, list):
        return sorted((canon(v) for v in value), key=lambda v: json.dumps(v, sort_keys=True))
    if isinstance(value, float):
        return round(value, 6)
    return value


@unittest.skipUnless(shutil.which("node") and Path(db.ROOT, "node_modules", "@relate", "relate-wasm").exists(),
                     "needs Node and `npm install` (relate-wasm 1.6.0)")
class Parity(Served):
    """The browser build (api.js on relate-wasm) gives the same answers as the Python server, endpoint by endpoint."""

    def test_same_answers(self):
        import subprocess
        from eidetic.generate import INBOX
        from eidetic.site import build_site
        cases = json.loads(db.EVAL_FILE.read_text(encoding="utf-8"))
        q = lambda **kw: "&".join(f"{k}={v.replace(' ', '+')}" for k, v in kw.items())
        calls = [("/api/names", None), ("/api/inbox?as_of=2026-12-10", None), ("/api/timeline", None),
                 ("/api/graph?as_of=2026-12-10", None), ("/api/graph?as_of=2026-03-20", None),
                 ("/api/scan?as_of=2026-12-10", None), ("/api/scan?as_of=2026-03-24", None),
                 ("/api/payment?id=PAY-0043", None), ("/api/payment?id=PAY-0001", None),
                 ("/api/taint?as_of=2026-12-10", None), ("/api/taint?as_of=2026-04-01", None),
                 ("/api/search?q=leave", None), ("/api/search?q=second+approver", None), ("/api/search?q=cove~1", None),
                 ("/api/search?q=%22leave%22+AND+(cover)", None), ("/api/search?q=%3A*%3F~%5E%5B%5D%7B%7D%2F%5C", None), ("/api/search?q=NOT+leave", None),
                 ("/api/search?q=approval", None), ("/api/search?q=covering", None), ("/api/search?q=zzz+qqq", None), ("/api/search?q=Gr%C3%B6%C3%9Fe+%C3%A9migr%C3%A9", None)]
        calls += [("/api/check?" + q(person=p, role=f"ROLE-{r}", as_of="2026-12-10"), None) for _, p, r, *_ in INBOX]
        calls += [("/api/check?" + q(person=c["person_id"], role=c["role_id"], as_of=c["as_of"]), None) for c in cases]
        calls += [("/api/cover?" + q(person=p, role=f"ROLE-{r}", as_of="2026-12-10"), None) for _, p, r, *_ in INBOX[:4]]
        calls += [("/api/whatif", {"person": "P-0219", "role": "ROLE-PAY-APPROVER", "as_of": "2026-12-10", "cuts": cut})
                  for cut in ([["member", "P-0219", "T-004"]], [["perm", "ROLE-VENDOR-ADMIN", "FK01"]], [["grant", "T-003", "ROLE-VENDOR-ADMIN"]])]
        calls += [("/api/solve?" + q(person=p, role=r, as_of="2026-12-10"), None) for p, r in
                  (("P-0219", "ROLE-PAY-APPROVER"), ("Olga Petrov", "ROLE-CONTROLLER"), ("Nikhil Das", "ROLE-PAY-APPROVER"), ("Quinn Parker", "ROLE-AP-SUPERUSER"))]
        calls += [(f"/api/limit?amount={a}&as_of={d}", None) for a, d in ((5000, "2026-12-10"), (4700, "2026-12-10"), (4500, "2026-12-10"), (4700, "2026-03-25"), (10000, "2026-12-10"))]
        for g in ({"kind": "approve", "person": "P-0219", "role": "ROLE-PAY-APPROVER", "approver": "P-0247", "reason": "Cover for Omar while on leave"},
                  {"kind": "approve", "person": "P-0219", "role": "ROLE-PAY-APPROVER", "approver": "P-0247", "reason": "short", "expires": "2026-12-28"},
                  {"kind": "approve", "person": "P-0219", "role": "ROLE-PAY-APPROVER", "approver": "P-0247", "reason": "Cover for Omar while on leave", "expires": "2026-12-28", "conditions": "Second approver over 5000"},
                  {"kind": "team_grant", "person": "P-0219", "role": "ROLE-PAY-APPROVER", "team": "T-004"},
                  {"kind": "approve", "person": "P-0099", "role": "ROLE-PAY-APPROVER", "approver": "P-0247", "reason": "Cover for Omar while on leave", "expires": "2026-12-28"},
                  {"kind": "move", "person": "P-0219", "role": "ROLE-PAY-APPROVER", "team": "T-002"},
                  {"kind": "approve", "person": "P-0219", "role": "ROLE-IT-ADMIN", "approver": "P-0247", "reason": "Admin rights to cover the request", "expires": "2026-12-24"}):
            calls.append(("/api/guard", {"proposal": g, "as_of": "2026-12-10"}))
        calls += [("/api/trace?decision=DEC-0001&as_of=2026-12-10", None), ("/api/trace?decision=DEC-0001&as_of=2026-03-25", None), ("/api/trace?decision=DEC-0002&as_of=2026-12-10", None)]
        calls += [("/api/rewrite?decision=DEC-0001&as_of=2026-12-10", None), ("/api/rewrite?decision=DEC-0002&as_of=2026-12-10", None),
                  ("/api/rewrite?decision=DEC-0001&as_of=2026-04-01", None), ("/api/rewrite?decision=DEC-0003&as_of=2026-12-10", None)]
        calls += [("/api/solve?as_of=2026-12-10", None), ("/api/solve?as_of=2026-03-24", None), ("/api/teams", None),
                  ("/api/whatif", {"person": "P-0219", "role": "ROLE-PAY-APPROVER", "as_of": "2026-12-10", "grants": [["T-004", "ROLE-PAY-APPROVER"]]}),
                  ("/api/whatif", {"person": "P-0219", "role": "ROLE-PAY-APPROVER", "as_of": "2026-12-10", "joins": [["P-0219", "T-001"]], "cuts": [["member", "P-0219", "T-004"]]})]
        # the browser keeps one database for every call: after all those rolled-back rewrites, guards and what-ifs it must
        # still answer exactly as the untouched Python store does ("rolled back, nothing saved" on screen depends on it)
        calls += [("/api/admin_roles", None), ("/api/verify", None), ("/api/escalation?as_of=2026-12-10", None), ("/api/check?person=Priya+Nair&role=ROLE-IT-ADMIN&as_of=2026-12-10", None)]
        calls += [("/api/taint?as_of=2026-12-10", None), ("/api/scan?as_of=2026-12-10", None),
                  ("/api/cypher", {"query": "MATCH (d:Decision) RETURN d.outcome AS outcome, count(d) AS n ORDER BY outcome"}),
                  ("/api/cypher", {"query": "MATCH ()-[h:HAS_ROLE]->() RETURN count(h) AS n, count(h.decision_id) AS from_decisions"}),
                  ("/api/cypher", {"query": "MATCH ()-[m:MEMBER_OF]->() RETURN count(m) AS n"})]
        calls += [("/api/whatif", {"person": "P-0219", "role": "ROLE-PAY-APPROVER", "as_of": "2026-12-10", "grants": [["P-0219", "ROLE-PAY-APPROVER"]]}),
                  ("/api/check?person=Nobody&role=Payment+Approver&as_of=2026-12-10", None),
                  ("/api/decide", {"person": "Priya Nair", "role": "Payment Approver", "outcome": "denied", "reason": "No second approver this week",
                                   "approver": "Dana Whitfield", "as_of": "2026-12-10", "cites": ["DEC-0002"], "note": "AR-2051"}),
                  ("/api/check?person=Priya+Nair&role=Payment+Approver&as_of=2026-12-10", None),
                  ("/api/inbox?as_of=2026-12-10", None), ("/api/verify", None),  # the new decision is sealed onto the chain
                  ("/api/decide", {"person": "Olga Petrov", "role": "Controller", "outcome": "denied", "reason": 'Größe "quoted" <b>&amp;</b> \u2028 — no',
                                   "approver": "Dana Whitfield", "as_of": "2026-12-10", "conditions": "émigré ✓"}),
                  ("/api/verify", None)]  # the same seal from Python's json.dumps and the page's JSON.stringify
        with tempfile.TemporaryDirectory() as tmp:
            site = build_site(Path(tmp, "demo"))
            Path(tmp, "calls.json").write_text(json.dumps(calls), encoding="utf-8")
            run = subprocess.run(["node", str(Path(db.ROOT, "tests", "parity.mjs")), str(site / "worlds" / "harbourline.json"), str(Path(tmp, "calls.json"))],
                                 capture_output=True, text=True, encoding="utf-8", timeout=600)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.compare(calls, run.stdout)

    def test_same_answers_aws(self):
        import subprocess
        from eidetic.site import build_site
        meta = json.loads(Path(worlds.WORLDS, "iam-vulnerable", "world.json").read_text(encoding="utf-8"))
        q = lambda **kw: "&".join(f"{k}={v.replace(' ', '+')}" for k, v in kw.items())
        calls = [("/api/inbox", None), ("/api/scan", None), ("/api/names", None), ("/api/taint", None)]
        calls += [("/api/check?" + q(person=p, role=r, as_of=d), None) for _, p, r, d, _ in meta["inbox"]]
        calls += [("/api/cover?" + q(person=p, role=r, as_of=d), None) for _, p, r, d, _ in meta["inbox"][:2]]
        calls += [("/api/solve?as_of=" + meta["inbox"][0][3], None)]  # twelve conflicts that share no link: no set of 3, and an exact 12-cut plan
        calls += [("/api/escalation?as_of=" + meta["inbox"][0][3], None), ("/api/scan", None), ("/api/verify", None)]  # the climbs roll back: the scan is unchanged
        with tempfile.TemporaryDirectory() as tmp:
            site = build_site(Path(tmp, "demo"))
            Path(tmp, "calls.json").write_text(json.dumps(calls), encoding="utf-8")
            run = subprocess.run(["node", str(Path(db.ROOT, "tests", "parity.mjs")), str(site / "worlds" / "iam-vulnerable.json"),
                                  str(Path(tmp, "calls.json"))], capture_output=True, text=True, encoding="utf-8", timeout=600)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.compare([(p + ("&" if "?" in p else "?") + "world=iam-vulnerable", b) for p, b in calls], run.stdout)

    def test_terminal_refuses_writes_in_both(self):
        import subprocess
        from eidetic.site import build_site
        calls = [("/api/cypher", {"query": "CREATE (:Person {id: 'X'})"}), ("/api/cypher", {"query": "MATCH (p:Person {id: 'P-0219'}) SET p.name = 'M'"}),
                 ("/api/cypher", {"query": "MATCH (p:Person {id: 'P-0219'}) RETURN p.name AS name"})]
        with tempfile.TemporaryDirectory() as tmp:
            site = build_site(Path(tmp, "demo"))
            Path(tmp, "calls.json").write_text(json.dumps(calls), encoding="utf-8")
            run = subprocess.run(["node", str(Path(db.ROOT, "tests", "parity.mjs")), str(site / "worlds" / "harbourline.json"), str(Path(tmp, "calls.json"))],
                                 capture_output=True, text=True, encoding="utf-8", timeout=600)
        got = [json.loads(line) for line in run.stdout.splitlines()]
        self.assertEqual([("error" in g) for g in got], [True, True, False], run.stderr)
        self.assertEqual(got[2]["ok"]["rows"], [{"name": "Priya Nair"}])
        for path, body in calls[:2]:
            self.assertNotEqual(self.call("POST", path, body)[0], 200)
        self.assertIn("Priya Nair", self.call("POST", *calls[2])[1].decode("utf-8"))

    def compare(self, calls, stdout):
        browser = [json.loads(line) for line in stdout.splitlines()]
        self.assertEqual(len(browser), len(calls))
        for (path, body), got in zip(calls, browser):
            status, data = self.call("POST" if body else "GET", path, body)
            want = json.loads(data)
            if status != 200:
                self.assertIn("error", got, path)
                continue
            self.assertIn("ok", got, f"{path}: {got.get('error')}")
            self.assertEqual(canon(got["ok"]), canon(want), path)
            if path.startswith("/api/solve"):  # canon sorts lists; the ranking itself must match too
                order = lambda s: [[c["change"] for c in a["cuts"]] for a in s["answers"]]
                self.assertEqual(order(got["ok"]), order(want), path)


class Worlds(Served):
    def test_aws_world_through_the_server(self):
        repo_work = Path(db.ROOT, "data", "worlds", "iam-vulnerable", "work")
        mtime = repo_work.exists() and repo_work.stat().st_mtime  # a real `eidetic ui` may have made it; this test must not touch it
        status, data = self.call("GET", "/api/worlds")
        self.assertEqual([w["name"] for w in json.loads(data)], ["harbourline", "iam-vulnerable"])
        status, data = self.call("GET", "/api/inbox?world=iam-vulnerable")
        found = json.loads(data)
        self.assertEqual((status, found["as_of"]), (200, "2025-09-11"))
        self.assertTrue(any(r["risks"] for r in found["requests"]))
        status, data = self.call("GET", "/api/info?world=iam-vulnerable")
        self.assertEqual(json.loads(data)["world"]["title"], "iam-vulnerable (AWS IAM)")
        status, data = self.call("GET", "/api/inbox?world=nope")
        self.assertEqual(status, 400)
        status, data = self.call("POST", "/api/cypher", {"world": "iam-vulnerable", "query": "MATCH (p:Person) RETURN count(p) AS n"})
        self.assertEqual(json.loads(data)["rows"], [{"n": 32}])
        self.assertEqual(repo_work.exists() and repo_work.stat().st_mtime, mtime, "tests wrote into the repo")


@unittest.skipUnless(shutil.which("node") and Path(db.ROOT, "node_modules", "@relate", "relate-wasm").exists(),
                     "needs Node and `npm install` (relate-wasm 1.6.0)")
class Dropped(unittest.TestCase):
    """An org dropped into the page is checked like `eidetic import` and answers like the Python server."""

    def run_node(self, csv_text, calls=(), as_of="2026-06-01"):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp, "job.json")
            job.write_text(json.dumps({"csv": csv_text, "kit": web.kit(), "calls": list(calls), "as_of": as_of}), encoding="utf-8")
            run = subprocess.run(["node", str(Path(db.ROOT, "tests", "dropped.mjs")), str(job)], capture_output=True, text=True,
                                 encoding="utf-8", timeout=300)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_aws_dump(self):
        """An `aws iam get-account-authorization-details` file maps to the same tables in both engines and answers as worked out by hand."""
        from eidetic import aws
        doc = json.loads(Path(db.ROOT, "docs", "examples", "aws-iam-sample.json").read_text(encoding="utf-8"))
        tables, notes = aws.from_auth_details(doc)
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp, "job.json")
            job.write_text(json.dumps({"aws": doc, "kit": web.kit(), "as_of": "2026-12-11", "calls": [
                ["/api/scan?as_of=2026-12-11", None], ["/api/escalation?as_of=2026-12-11", None], ["/api/solve?as_of=2026-12-11", None]]}), encoding="utf-8")
            import subprocess
            run = subprocess.run(["node", str(Path(db.ROOT, "tests", "dropped.mjs")), str(job)], capture_output=True, text=True, encoding="utf-8", timeout=300)
        out = json.loads(run.stdout)
        self.assertEqual((out["aws"]["tables"], out["aws"]["notes"], out["problems"]), (tables, notes, []))
        scan, climbs, solved = (a["ok"] for a in out["answers"])
        # alice: inline PassRole + dev-deploy's CreateFunction, and dev-deploy alone (Update + Invoke); bob: ops' PassRole + RunInstances;
        # dan: PassRole + CodeBuild; carol and frank: nothing; the Deny on frank's policy cannot add access
        self.assertEqual(sorted((c["person"]["name"], c["risk"]) for c in scan["conflicts"]),
                         [("alice-dev", "ESC-02"), ("alice-dev", "ESC-11"), ("bob-ops", "ESC-01"), ("dan-ci", "ESC-06")])
        self.assertEqual([(c["name"], "ESC-01" in c["new"]) for c in climbs], [("erin-admin", True)])  # AddUserToGroup: can join ops
        self.assertEqual((len(solved["exact"]["cuts"]), solved["exact"]["conflicts_after"], solved["exact"]["proved"]), (2, 0, True))
        self.assertRaises(ValueError, aws.from_auth_details, {"Users": []})

    def test_same_checks_and_answers(self):
        from eidetic.build import read
        from eidetic.check import check, scan
        csv_text = worlds.template()
        broken = dict(csv_text)
        broken["grants"] = csv_text["grants"].replace("2026-01-01", "01/01/2026")
        broken["role_permissions"] = csv_text["role_permissions"] + "R-NOPE,deploy.prod\n"
        broken["risks"] = csv_text["risks"].replace("approve.change\n", "deploy.prod\n")
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in broken.items():
                Path(tmp, f"{name}.csv").write_text(text, encoding="utf-8")
            want = worlds.problems(read(Path(tmp)))
        self.assertTrue(want)
        self.assertEqual(self.run_node(broken)["problems"], want)
        self.assertEqual(self.run_node({k: v for k, v in csv_text.items() if k != "teams"})["problems"],
                         ["teams.csv is missing (columns: id, name, level, parent_id)"])
        got = self.run_node(csv_text, [("/api/check?person=Ada+Example&role=Change+Approver&as_of=2026-06-01", None),
                                       ("/api/scan?as_of=2026-06-01", None), ("/api/verify", None)])
        self.assertEqual(got["problems"], [])
        self.assertTrue(got["answers"][2]["ok"]["ok"])  # loaded and sealed, as build.build does
        dup = dict(csv_text, people=csv_text["people"] + csv_text["people"].splitlines()[1] + "\n")
        self.assertTrue(any("people.csv" in x for x in self.run_node(dup)["problems"]))  # the checker names it before any constraint can
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(worlds, "WORLDS", Path(tmp, "worlds")):
            src = Path(tmp, "src"); src.mkdir()
            for name, text in csv_text.items():
                Path(src, f"{name}.csv").write_text(text, encoding="utf-8")
            home = worlds.import_world(src, "example", {"title": "Example", "as_of": "2026-06-01", "inbox": []})
            conn = db.connect(home / "seed", read_only=True)
            try:
                want_check = check(conn, "Ada Example", "Change Approver", "2026-06-01")
                want_scan = scan(conn, "2026-06-01")
            finally:
                conn.close()
        self.assertEqual(canon(got["answers"][0]["ok"])["risks"], canon(json.loads(json.dumps(want_check, default=str)))["risks"])
        self.assertEqual(canon(got["answers"][1]["ok"])["conflicts"], canon(json.loads(json.dumps(want_scan, default=str)))["conflicts"])


CHROME = os.environ.get("CHROME") or next((c for c in ("C:/Program Files/Google/Chrome/Application/chrome.exe",
          "/usr/bin/google-chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome") if Path(c).exists()), None)


@unittest.skipUnless(shutil.which("node") and CHROME and Path(db.ROOT, "video", "node_modules", "playwright-core").exists(),
                     "needs Node, Chrome and `npm install` in video/ (playwright-core)")
class Page(unittest.TestCase):
    """docs/demo in Chrome: the tour's eight steps keep the proof on screen, the guide opens and closes, no console errors."""

    def test_tour_and_guide(self):
        import functools, subprocess
        from http.server import SimpleHTTPRequestHandler
        class Quiet(SimpleHTTPRequestHandler):
            def log_message(self, *a): pass
        handler = functools.partial(Quiet, directory=str(Path(db.ROOT, "docs")))
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}/demo/"
            run = subprocess.run(["node", str(Path(db.ROOT, "tests", "ui.mjs")), url], capture_output=True, text=True,
                                 encoding="utf-8", timeout=300, env={**os.environ, "CHROME": CHROME})
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(run.returncode, 0, run.stderr)
        out = json.loads(run.stdout.strip().splitlines()[-1])
        self.assertEqual(out, {"fails": [], "errors": []})
