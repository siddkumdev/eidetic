import contextlib
import hashlib
import io
import json
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from eidetic import db, decide
from eidetic.__main__ import main
from eidetic.build import build

DAY = "2026-12-10"
APPROVE = ["Priya Nair", "Payment Approver", "--outcome", "approved", "--approver", "Dana Whitfield",
           "--reason", "Cover for two weeks of leave", "--expires", "2026-12-24",
           "--conditions", "Second approver over 5000", "--cites", "dec-0002, DEC-0002,DEC-0003"]


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(args))
    return code, out.getvalue(), err.getvalue()


def hashes(folder):
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


def changed(args, flag, value):
    args = list(args)
    args[args.index(flag) + 1] = value
    return args


def without(args, flag):
    i = args.index(flag)
    return args[:i] + args[i + 2:]


class Decide(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.seed = Path(cls.tmp.name, "seed")
        build(cls.seed)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.store = Path(self.tmp.name, self.id())
        shutil.copytree(self.seed, self.store)

    def decide(self, args):
        return run("decide", *args, "--as-of", DAY, "--store", str(self.store))

    def check(self, person="Priya Nair", role="Payment Approver", as_of=DAY):
        return json.loads(run("check", person, role, "--json", "--as-of", as_of, "--store", str(self.store))[1])

    def counts(self):
        conn = db.connect(self.store, read_only=True)
        try:
            return (db.rows(conn, "MATCH (n) RETURN count(n) AS n")[0]["n"],
                    db.rows(conn, "MATCH ()-[r]->() RETURN count(r) AS n")[0]["n"])
        finally:
            conn.close()

    def test_approval_is_remembered_and_grants_the_role(self):
        nodes, links = self.counts()
        code, out, err = self.decide(APPROVE)
        self.assertEqual(code, 0, err)
        self.assertIn("Saved DEC-0011 (REQ-0011)", out)
        # BY, FOR, ON, DECIDED_BY, TRIGGERS, two CITES, HAS_ROLE
        self.assertEqual(self.counts(), (nodes + 2, links + 8))
        after = self.check()
        saved = {p["decision"]: p for p in after["risks"][0]["precedents"]}["DEC-0011"]
        self.assertEqual((saved["approver"], saved["cites"], saved["still_active"], saved["expires"]),
                         ("Dana Whitfield", ["DEC-0002", "DEC-0003"], True, "2026-12-24"))
        self.assertTrue(saved["same_team"], "the requester's own history counts as same team")
        self.assertEqual([p["decision"] for p in after["risks"][0]["precedents"]][:2], ["DEC-0002", "DEC-0011"])
        self.assertEqual(after["holds_role"]["expires"], "2026-12-24")
        self.assertIsNone(self.check(as_of="2026-12-25")["holds_role"])
        self.assertTrue(self.check("Priya Nair", "Vendor Admin")["risks"][0]["already_exists"])

    def test_denial_is_remembered_without_a_grant(self):
        code, _, err = self.decide(["Priya Nair", "Payment Approver", "--outcome", "denied",
                                    "--approver", "Dana Whitfield", "--reason", "No second approver"])
        self.assertEqual(code, 0, err)
        after = self.check()
        self.assertIsNone(after["holds_role"])
        self.assertIn("DEC-0011", [p["decision"] for p in after["risks"][0]["precedents"]])
        self.assertIn("DEC-0012", self.decide(APPROVE)[1])

    def test_refusals_save_nothing(self):
        cases = {
            "own request": changed(APPROVE, "--approver", "Priya Nair"),
            "unknown approver": changed(APPROVE, "--approver", "Nobody"),
            "short reason": changed(APPROVE, "--reason", "ok      "),
            "no expiry": without(APPROVE, "--expires"),
            "expiry today": changed(APPROVE, "--expires", DAY),
            "expiry too far": changed(APPROVE, "--expires", "2027-12-11"),
            "unknown citation": changed(APPROVE, "--cites", "DEC-0002,DEC-0999"),
            "risk without conditions": changed(APPROVE, "--conditions", "  "),
            "denial with expiry": changed(APPROVE, "--outcome", "denied"),
            "permanent role": ["Marcus Bell", "Buyer", *APPROVE[2:]],
        }
        before = self.counts()
        for name, args in cases.items():
            with self.subTest(name):
                code, out, err = self.decide(args)
                self.assertEqual((code, out), (2, ""), err)
                self.assertTrue(err.strip())
        self.assertEqual(self.counts(), before)

    def test_failed_write_is_rolled_back(self):
        before = self.counts()
        with mock.patch.object(decide, "GRANT", "MATCH (p:Person {id: 'nobody'}) RETURN count(*) AS n"):
            with self.assertRaises(RuntimeError):
                self.decide(APPROVE)
        self.assertEqual(self.counts(), before)

    def test_committed_seed_is_never_written(self):
        before = hashes(db.SEED)
        code, _, err = run("decide", *APPROVE, "--as-of", DAY, "--store", str(db.SEED))
        self.assertEqual(code, 2)
        self.assertIn("data/seed", err)
        self.assertEqual(hashes(db.SEED), before)

    @unittest.skipUnless(shutil.which("relate"), "needs the relate CLI")
    def test_running_mcp_server_sees_the_new_decision(self):
        server = subprocess.Popen(
            [shutil.which("relate"), "serve", "--database", str(self.store), "--mcp", "stdio", "--read-only=live"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        def stop():
            server.kill()
            server.communicate()  # waits and closes the pipes

        self.addCleanup(stop)

        def send(message):
            server.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
            server.stdin.flush()

        def call(number, method, params):
            send({"id": number, "method": method, "params": params})
            return server.stdout.readline()

        call(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                               "clientInfo": {"name": "test", "version": "1"}})
        send({"method": "notifications/initialized"})
        query = {"name": "read_cypher",
                 "arguments": {"statement": "MATCH (d:Decision {id: 'DEC-0011'}) RETURN d.reason"}}
        self.assertNotIn("two weeks of leave", call(2, "tools/call", query))
        self.assertEqual(self.decide(APPROVE)[0], 0)
        for number in range(3, 23):
            if "two weeks of leave" in call(number, "tools/call", query):
                return
            time.sleep(0.25)
        self.fail("the running server never saw the new decision")


if __name__ == "__main__":
    unittest.main()
