"""The Cypher queries against a plain-Python model of the same rules."""
import json
import tempfile
import unittest
from pathlib import Path

from accessrecall import db, queries
from accessrecall.build import build
from accessrecall.generate import AS_OF, build_rows, holdings, role_permissions, solve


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
                         ["Priya Nair", "AP Processing", "Accounts Payable", "Vendor Admin", "create_supplier"])
        self.assertEqual(first, self.q1(priya, "ROLE-PAY-APPROVER", "2027-06-30"))


if __name__ == "__main__":
    unittest.main()
