import hashlib
import http.client
import json
import shutil
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from eidetic import db, web
from eidetic.build import build


def hashes(folder):
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


class BrowserView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seed_before = hashes(db.SEED)
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        build(Path(cls.tmp.name, "seed"))
        shutil.copytree(Path(cls.tmp.name, "seed"), Path(cls.tmp.name, "work"))
        cls.patch = mock.patch.object(db, "WORK", Path(cls.tmp.name, "work"))
        cls.patch.start()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.patch.stop()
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

    def test_page_check_and_graph(self):
        status, page = self.call("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"Access requests", page)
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
            data = json.loads((out / "data.json").read_text(encoding="utf-8"))
            used = set(re.findall(r"\bQ\.([A-Z0-9_]+)", (out / "api.js").read_text(encoding="utf-8")))
            self.assertEqual(used - set(data["queries"]), set())
            self.assertEqual((len(data["graph"]["nodes"]), len(data["graph"]["rels"])), (645, 987))
            self.assertIn("EIDETIC_API", (out / "index.html").read_text(encoding="utf-8"))
            for name in ("index.html", "api.js", "data.json"):
                self.assertEqual((OUT / name).read_bytes(), (out / name).read_bytes(), f"run: python -m eidetic site ({name} is stale)")
