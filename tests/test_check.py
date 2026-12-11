"""The Cypher queries against a plain-Python model of the same rules."""
import json
import tempfile
import unittest
from pathlib import Path

from eidetic import db, queries
from eidetic.build import build
from eidetic.generate import AS_OF, build_rows, holdings, role_permissions, solve


class Check(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build_rows()
        cls.permissions = role_permissions(cls.data)
        cls.ids = {p["name"]: p["id"] for p in cls.data["people"]}
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        store = Path(cls.tmp.name, "seed")
        build(store)
        cls.conn = db.connect(store, read_only=True)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        cls.tmp.cleanup()

    def q1(self, person, role, as_of=AS_OF):
        return db.rows(self.conn, queries.Q1_RISKS, {"person": person, "role": role, "asOf": as_of})

    def risks(self, person, role, as_of=AS_OF):
        found = {}
        for row in self.q1(person, role, as_of):
            found[row["risk"]] = found.get(row["risk"], 0) + 1
        for row in db.rows(self.conn, queries.Q2_TOXIC_ROLE, {"role": role}):
            found[row["risk"]] = 0
        return found

    def holds(self, person, role, as_of=AS_OF):
        return bool(db.rows(self.conn, queries.Q3_HOLDS_ROLE, {"person": person, "role": role, "asOf": as_of}))

    def test_the_24_eval_cases(self):
        cases = json.loads(db.EVAL_FILE.read_text(encoding="utf-8"))
        self.assertEqual(len(cases), 24)
        for case in cases:
            with self.subTest(case["case"]):
                self.assertEqual(self.risks(case["person_id"], case["role_id"], case["as_of"]), case["expected_risks"])

    def test_every_person_and_role_agrees_with_python(self):
        roles = [r["id"] for r in self.data["roles"]]
        for person, role in ((p["id"], r) for p in self.data["people"] for r in roles):
            mine = holdings(self.data, person, AS_OF)
            held = set().union(*(self.permissions[r] for _, r in mine))
            with self.subTest(person=person, role=role):
                self.assertEqual(self.risks(person, role), solve(self.data, person, role, AS_OF))
                self.assertEqual(self.holds(person, role), any(r == role for _, r in mine))
                for row in self.q1(person, role):
                    self.assertEqual(row["already_exists"], row["would_gain"] in held)

    def test_conflict_that_already_exists(self):
        rows = self.q1(self.ids["Marcus Bell"], "ROLE-BUYER")
        self.assertEqual([(r["risk"], r["already_exists"]) for r in rows], [("RISK-02", True)])
        self.assertEqual(rows[0]["granted_by_decision"], "DEC-0010")
        self.assertTrue(self.holds(self.ids["Marcus Bell"], "ROLE-BUYER"))

    def test_role_already_held_through_a_team(self):
        route = db.rows(self.conn, queries.Q3_HOLDS_ROLE,
                        {"person": self.ids["Priya Nair"], "role": "ROLE-AP-CLERK", "asOf": AS_OF})[0]["route"]
        self.assertEqual(route, ["Priya Nair", "AP Processing", "Accounts Payable", "AP Clerk"])

    def test_priya_demo_does_not_depend_on_the_date(self):
        priya = self.ids["Priya Nair"]
        first = self.q1(priya, "ROLE-PAY-APPROVER", "2026-12-10")
        self.assertEqual(first[0]["route"],
                         ["Priya Nair", "AP Processing", "Accounts Payable", "Vendor Admin", "FK01"])
        self.assertEqual(first, self.q1(priya, "ROLE-PAY-APPROVER", "2027-06-30"))


if __name__ == "__main__":
    unittest.main()


class FixesAndScan(unittest.TestCase):
    """Ways to remove a risk, and everyone who already holds a forbidden pair."""
    setUpClass = classmethod(Check.setUpClass.__func__)
    tearDownClass = classmethod(Check.tearDownClass.__func__)

    def fixes(self, person, role):
        from eidetic.check import check
        result = check(self.conn, person, role, AS_OF)
        return {f["change"]: f for f in result["risks"][0]["fixes"]}

    def test_one_route_three_fixes(self):
        fixes = self.fixes("Priya Nair", "Payment Approver")
        self.assertTrue(all(f["removes"] for f in fixes.values()))
        self.assertEqual(fixes["Take Priya Nair out of AP Processing"]["count"], 1)
        self.assertIn("Vendor Admin", fixes["Take Priya Nair out of AP Processing"]["effect"])

    def test_two_routes_need_a_shared_step(self):
        fixes = self.fixes("Olga Petrov", "Journal Approver")
        self.assertFalse(fixes["Take Olga Petrov out of Ledger"]["removes"])
        self.assertFalse(fixes["Take Olga Petrov out of Month End"]["removes"])
        self.assertTrue(fixes["Take Accountant away from General Accounting"]["removes"])

    def test_role_that_conflicts_by_itself(self):
        fixes = self.fixes("Quinn Parker", "AP Superuser")
        self.assertEqual(set(fixes), {"Take F110 out of the AP Superuser role", "Take FK01 out of the AP Superuser role"})

    def test_loss_counts_match_plain_python(self):
        # everyone under Accounts Payable who has no other route to Vendor Admin
        fix = self.fixes("Priya Nair", "Payment Approver")["Take Vendor Admin away from Accounts Payable"]
        expected = 0
        for person in self.data["people"]:
            ways = [path for path, role in holdings(self.data, person["id"], AS_OF) if role == "ROLE-VENDOR-ADMIN"]
            if ways and all(path[-1] == self.team("Accounts Payable") for path in ways):
                expected += 1
        self.assertEqual(fix["count"], expected)

    def team(self, name):
        return next(t["id"] for t in self.data["teams"] if t["name"] == name)

    def test_scan_matches_plain_python(self):
        from eidetic.check import scan
        found = {(c["person"]["id"], c["risk"]) for c in scan(self.conn, AS_OF)["conflicts"]}
        expected = set()
        for person in self.data["people"]:
            perms = set().union(*[self.permissions[role] for _, role in holdings(self.data, person["id"], AS_OF)] or [set()])
            expected |= {(person["id"], r["id"]) for r in self.data["risks"] if {r["perm_a"], r["perm_b"]} <= perms}
        self.assertEqual(found, expected)
        self.assertIn((self.ids["Marcus Bell"], "RISK-02"), found)


class Money(unittest.TestCase):
    """Used both halves, the look-back by payment, and what happened after a past approval."""

    @classmethod
    def setUpClass(cls):
        cls.conn = db.connect(db.SEED, read_only=True)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def test_used_both_halves(self):
        from eidetic.check import scan
        used = scan(self.conn, AS_OF)["used"]
        self.assertEqual([(u["name"], len(u["payments"]), u["total"]) for u in used], [("Lena Fischer", 6, 29375)])
        self.assertIn("DEC-0001", {r["decision"] for r in used[0]["routes"]})
        self.assertEqual(scan(self.conn, "2026-03-01")["used"], [])  # before the supplier existed

    def test_who_could_have_paid(self):
        from eidetic.check import payment
        fake = payment(self.conn, "PAY-0043")
        self.assertEqual(([c["person"]["name"] for c in fake["could"]], fake["run_by"], fake["created_by"]),
                         (["Lena Fischer"], "Lena Fischer", "Lena Fischer"))
        cover = payment(self.conn, "PAY-0155")  # Omar Reyes held both halves but paid someone else's supplier
        self.assertEqual([c["person"]["name"] for c in cover["could"]], ["Omar Reyes"])
        self.assertNotEqual(cover["run_by"], cover["created_by"])
        self.assertEqual(payment(self.conn, "PAY-0090")["could"], [])

    def test_precedent_shows_what_happened_after(self):
        from eidetic.check import check
        found = check(self.conn, "Priya Nair", "ROLE-PAY-APPROVER", AS_OF)["risks"][0]["precedents"]
        self.assertEqual({p["decision"]: sum(p["self_paid"]) for p in found}, {"DEC-0001": 29375, "DEC-0002": 0, "DEC-0003": 0})


class Profile(unittest.TestCase):
    def test_profile_reports_relates_plan(self):
        from eidetic.web import explain
        conn = db.connect(db.SEED, read_only=True)
        try:
            found = explain(conn, {"person": "Priya Nair", "role": "Payment Approver", "as_of": AS_OF})
            company = explain(conn, {"what": "scan", "as_of": AS_OF})
        finally:
            conn.close()
        self.assertEqual(found["rows"], 1)
        self.assertTrue(any("MEMBER_OF" in s["details"] for s in found["steps"]))
        self.assertEqual(found["steps"][-1]["operator"], "ProduceResults")
        self.assertEqual((found["nodes"], found["rels"], len(found["nodes_list"])), (645, 987, 645))
        self.assertEqual(company["rows"], 4)
        self.assertGreater(company["median_ms"], 0)


class WhatIf(unittest.TestCase):
    """The Relate what-if engine against the plain-Python answer key, on every request in the inbox and the eval."""

    @classmethod
    def setUpClass(cls):
        cls.conn = db.connect(db.SEED, read_only=True)  # what-ifs roll back; a read-only store refuses any commit

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def cases(self):
        from eidetic.generate import INBOX
        out = [(person, f"ROLE-{role}", AS_OF) for _, person, role, *_ in INBOX]
        out += [(c["person_id"], c["role_id"], c["as_of"]) for c in json.loads(db.EVAL_FILE.read_text(encoding="utf-8"))]
        return out

    def test_fixes_match_reference(self):
        from eidetic.check import check
        from tests.reference import reference_fixes
        seen = 0
        for person, role, day in self.cases():
            found = check(self.conn, person, role, day)
            plain = check(self.conn, person, role, day, fixes=False)
            if not plain["risks"]:
                continue
            reference_fixes(self.conn, plain["risks"], plain["role"], day)
            for got, want in zip(found["risks"], plain["risks"]):
                strip = lambda fs: sorted((f["change"], f["effect"], f["count"], f["removes"]) for f in fs)
                self.assertEqual(strip(got["fixes"]), strip(want["fixes"]), f"{person} {role} {day} {got['risk']}")
                self.assertTrue(all(f["proof"]["rolled_back"] for f in got["fixes"]))
                seen += 1
        self.assertGreater(seen, 10)

    def test_nothing_is_saved(self):
        from eidetic.check import holdings, whatif
        before = holdings(self.conn, AS_OF)
        run = whatif(self.conn, AS_OF, cuts=[("member", "T-020", "T-002")] if False else [("grant", "T-011", "ROLE-TREASURY")])
        self.assertTrue(run["lost"])
        self.assertEqual(holdings(self.conn, AS_OF), before)

    def test_cover_is_proved(self):
        from eidetic.check import cover
        found = cover(self.conn, "Priya Nair", "Payment Approver", AS_OF)
        self.assertGreater(len(found["candidates"]), 10)
        self.assertTrue(all(c["proof"]["conflicts"] == 0 for c in found["candidates"]))
        names = {c["name"] for c in found["candidates"]}
        self.assertNotIn("Dana Whitfield", names)  # owns the role, so decides these requests

    def test_taint_chain(self):
        from eidetic.check import taint
        (row,) = taint(self.conn, AS_OF)
        self.assertEqual((row["source"], row["total"], row["payments"], row["largest"]), ("DEC-0001", 29375, 6, 4990))
        self.assertEqual(sorted(row["chains"]), [["DEC-0002", "DEC-0001"], ["DEC-0003", "DEC-0002", "DEC-0001"]])
        self.assertEqual(taint(self.conn, "2026-03-16"), [])  # the first payment went out on 17 March

    def test_search(self):
        from eidetic.check import search
        top = search(self.conn, "cover during leave")[0]
        self.assertEqual((top["decision"], top["relies_on"]), ("DEC-0002", ["DEC-0001"]))
        # what a person types is searched as plain words: no parser error, whatever the characters
        for text in [':*?~^"\'()[]{}/\\ AND OR NOT - +', "   ", "", "NOT", "' MATCH (n) DETACH DELETE n //", "12"]:
            search(self.conn, text)
        self.assertEqual(search(self.conn, '"leave"')[0]["decision"], search(self.conn, "leave")[0]["decision"])

    def test_words(self):
        from eidetic.check import words
        self.assertEqual(words('Cover AND (leave) "OR" cove* lea~ -x +y'), "cover and leave or cove* lea~ x y")
        self.assertEqual(words(":*?~^"), "")

    def test_solve_keeps_the_requested_access(self):
        """Solve never answers a request by removing what was asked for, unless the role is risky by itself."""
        from eidetic.check import solve
        ask = lambda person, role: solve(self.conn, AS_OF, {"person": person, "role": role, "asOf": AS_OF})
        for person, role in (("P-0219", "ROLE-PAY-APPROVER"), ("Nikhil Das", "ROLE-PAY-APPROVER"), ("Olga Petrov", "ROLE-CONTROLLER")):
            found = ask(person, role)
            self.assertTrue(found["answers"], person)
            self.assertFalse([c for a in found["answers"] for c in a["cuts"] if c["key"][:2] == ["perm", role]], person)
        toxic = ask("Quinn Parker", "ROLE-AP-SUPERUSER")  # AP Superuser holds both halves of RISK-01 by itself
        self.assertTrue(all(c["key"][:2] == ["perm", "ROLE-AP-SUPERUSER"] for a in toxic["answers"] for c in a["cuts"]))


class HardEval(unittest.TestCase):
    """Eidetic's answers to the forensic and what-if questions match a plain-Python key that never reads the graph."""

    def test_graph_matches_truth(self):
        from eidetic import hard
        answers = hard.graph_answers()
        self.assertEqual([q for q, r in answers.items() if not r["right"]], [])
        self.assertEqual(len(answers), 13)

    def test_newer_answers_match_truth(self):
        """Solve (and the later checks in hard.CHECKS) against plain Python over the rows."""
        from eidetic import hard
        found = hard.check_answers()
        self.assertEqual({k: (v["graph"], v["truth"]) for k, v in found.items() if not v["right"]}, {})
        self.assertEqual(len(found), len(hard.CHECKS))


class ExactPlan(unittest.TestCase):
    def test_plan_matches_brute_force(self):
        """check.plan against trying every set of cuts, on small random companies (an independent count of who loses what)."""
        import itertools
        import random
        from eidetic.check import plan
        for seed in range(8):
            rng = random.Random(seed)
            people, teams, roles, perms = [f"P{i}" for i in range(4)], ["T0", "T1"], [f"R{i}" for i in range(4)], [f"X{i}" for i in range(5)]
            role_perms = {r: rng.sample(perms, 2) for r in roles}
            risks = {f"K{i}": rng.sample(perms, 2) for i in range(3)}
            member = {p: rng.sample(teams, rng.randint(1, 2)) for p in people}
            team_roles = {t: rng.sample(roles, 1) for t in teams}
            own = {p: rng.sample(roles, rng.randint(0, 1)) for p in people}
            routes = [{"person": p, "role": r, "ids": [p, t, r], "from_root": False} for p in people for t in member[p] for r in team_roles[t]]
            routes += [{"person": p, "role": r, "ids": [p, r], "from_root": False} for p in people for r in own[p]]
            paths = {}  # (person, item) -> list of link sets, written out separately from plan()
            for x in routes:
                links = ([("member", x["ids"][0], x["ids"][1])] if len(x["ids"]) > 2 else []) + [("grant", x["ids"][-2], x["ids"][-1])]
                paths.setdefault((x["person"], "role:" + x["role"]), []).append(set(links))
                for y in role_perms[x["role"]]:
                    paths.setdefault((x["person"], "perm:" + y), []).append(set(links) | {("perm", x["role"], y)})
            keys = sorted({k for ps in paths.values() for s in ps for k in s})
            def holds(cut, person, item):
                return any(not (s & cut) for s in paths.get((person, item), []))
            def clear(cut):
                return all(sum(holds(cut, p, "perm:" + y) for y in pair) < 2 for p in people for pair in risks.values())
            best = None
            for size in range(len(keys) + 1):
                for combo in itertools.combinations(keys, size):
                    cut = set(combo)
                    if clear(cut):
                        lost = len({p for (p, item) in paths if not holds(cut, p, item)})
                        best = min(best or (lost, size), (lost, size))
            found = plan(routes, role_perms, risks)
            self.assertTrue(found["proved"], seed)
            self.assertEqual((found["people"], len(found["cuts"])), best, seed)
            self.assertTrue(clear(set(map(tuple, found["cuts"]))), seed)

    def test_exact_company_plan(self):
        """On both worlds the plan is proved, clears every conflict when Relate makes it, and Relate counts the same people."""
        from eidetic.check import solve
        for store, as_of, cuts in ((db.SEED, AS_OF, 2), (Path(db.ROOT, "data", "worlds", "iam-vulnerable", "seed"), "2025-09-11", 12)):
            conn = db.connect(store, read_only=True)
            try:
                found = solve(conn, as_of)["exact"]
            finally:
                conn.close()
            self.assertTrue(found["proved"])
            self.assertEqual(found["conflicts_after"], 0)
            self.assertEqual(len(found["cuts"]), cuts)
            self.assertEqual(len(found["people"]), cuts)  # each conflict here has its own holder, and nobody else loses anything


class Escalation(unittest.TestCase):
    def test_climbs(self):
        """Holders of graph-changing permissions reach pairs no static check sees; every climb is rolled back."""
        from eidetic.check import check, escalations, scan_rows
        conn = db.connect(db.SEED, read_only=True)
        try:
            before = scan_rows(conn, AS_OF)
            found = escalations(conn, AS_OF)
            self.assertEqual(len(found), 10)  # every IT admin, through okta.groups.manage
            self.assertTrue(all(f["rounds"] == [["okta.groups.manage"]] and "RISK-06" in f["reached"] for f in found))
            self.assertEqual(check(conn, "Priya Nair", "ROLE-IT-ADMIN", AS_OF)["escalation"]["new"], ["RISK-03", "RISK-06"])
            self.assertNotIn("escalation", check(conn, "Priya Nair", "ROLE-PAY-APPROVER", AS_OF))
            from eidetic.decide import guard
            g = guard(conn, {"kind": "approve", "person": "P-0219", "role": "ROLE-IT-ADMIN", "approver": "P-0247",
                             "reason": "Admin rights to cover the request", "expires": "2026-12-24"}, AS_OF)
            self.assertEqual((g["verdict"], g["new"], g["escalation"]["new"]), ("blocked", [], ["RISK-03", "RISK-06"]))
            self.assertEqual(scan_rows(conn, AS_OF), before)
        finally:
            conn.close()
        conn = db.connect(Path(db.ROOT, "data", "worlds", "iam-vulnerable", "seed"), read_only=True)
        try:
            two = {f["name"]: f["rounds"] for f in escalations(conn, "2025-09-11")}
            self.assertEqual(two["privesc10-PutUserPolicy-user"], [["iam:PutUserPolicy"], ["iam:AddUserToGroup"]])
        finally:
            conn.close()


class Seal(unittest.TestCase):
    def test_tamper_is_caught(self):
        """Every decision is sealed at build and on save; an edit made outside Eidetic breaks the chain at that decision."""
        import subprocess
        import sys
        from eidetic import seal
        from eidetic.decide import decide
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            store = Path(tmp, "s")
            build(store)
            conn = db.connect(store)
            try:
                self.assertTrue(seal.verify(conn)["ok"])
                head = seal.verify(conn)["head"]
                decide(conn, "Priya Nair", "Payment Approver", outcome="denied", reason="No second approver this week",
                       approver_text="Dana Whitfield", as_of=AS_OF)
                after = seal.verify(conn)
                self.assertTrue(after["ok"])
                self.assertEqual((after["decisions"], after["head"] != head), (11, True))
                conn.autocommit = True  # decide() leaves the connection in a transaction
                conn.execute("MATCH (d:Decision {id: 'DEC-0002'}) SET d.conditions = 'none'")
                self.assertEqual(seal.verify(conn)["broken"], "DEC-0002")
                conn.flush()
            finally:
                conn.close()
            run = subprocess.run([sys.executable, "-m", "eidetic", "verify", "--store", str(store)], capture_output=True, text=True, cwd=db.ROOT)
            self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
            self.assertIn("DEC-0002", run.stderr)
