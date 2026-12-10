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
