import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from eidetic import db
from eidetic.__main__ import main
from eidetic.build import build


class CheckCommand(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.store = Path(cls.tmp.name, "seed")
        build(cls.store)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_check(self, person, role, *flags, as_of="2026-12-10"):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["check", person, role, "--as-of", as_of, "--store", str(self.store), *flags])
        return code, out.getvalue(), err.getvalue()

    def result(self, person, role):
        return json.loads(self.run_check(person, role, "--json")[1])

    def test_priya(self):
        code, text, _ = self.run_check("priya nair", "ROLE-PAY-APPROVER")
        self.assertEqual(code, 0)
        self.assertIn("RISK-01 Fake supplier", text)
        self.assertIn("Priya Nair -> AP Processing -> Accounts Payable -> Vendor Admin -> FK01", text)
        risk = self.result("Priya Nair", "Payment Approver")["risks"][0]
        # same team first, then the most cited, then the rest
        self.assertEqual([p["decision"] for p in risk["precedents"]], ["DEC-0002", "DEC-0001", "DEC-0003"])
        self.assertIn("[cited 1x | cites DEC-0001]", text)
        self.assertIn("expired on 2026-10-14", text)

    def test_eval_cases_through_the_command(self):
        for case in json.loads(db.EVAL_FILE.read_text(encoding="utf-8")):
            with self.subTest(case["case"]):
                found = self.result(case["person_id"], case["role_id"])["risks"]
                self.assertEqual({r["risk"]: 0 if r["toxic_role"] else len(r["routes"]) for r in found},
                                 case["expected_risks"])

    def test_exit_codes(self):
        self.assertEqual(self.run_check("Priya Nair", "Payment Approver", "--fail-on-risk")[0], 1)
        code, text, _ = self.run_check("Umar Sheikh", "Sales Representative", "--fail-on-risk")
        self.assertEqual(code, 0)
        self.assertIn("Result: 0 risks found.", text)

    def test_wrong_relate_version_is_refused(self):
        from unittest import mock
        with mock.patch.object(db, "WRONG_VERSION", "Eidetic needs relate-db 1.5.0; this Python has 1.6.0."):
            code, text, err = self.run_check("Priya Nair", "Payment Approver")
        self.assertEqual((code, text), (2, ""))
        self.assertIn("relate-db 1.5.0", err)
        self.assertIsNone(db.WRONG_VERSION)  # and the pinned version is the one installed here

    def test_unknown_names_are_refused_with_a_hint(self):
        code, out, err = self.run_check("Priya Nayr", "Payment Approver")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("Did you mean: Priya Nair", err)
        self.assertEqual(self.run_check("Priya Nair", "Chief Wizard")[0], 2)

    def test_existing_conflict_and_held_role_are_shown(self):
        text = self.run_check("Marcus Bell", "Buyer")[1]
        self.assertIn("ALREADY HAS THIS ROLE", text)
        self.assertIn("ALREADY EXISTS", text)
        self.assertIn("Granted by DEC-0010", text)

    def test_two_routes_and_toxic_role(self):
        self.assertIn("Reached by 2 routes", self.run_check("Olga Petrov", "Journal Approver")[1])
        self.assertIn("gives both halves by itself", self.run_check("Quinn Parker", "AP Superuser")[1])

    def test_decisions_after_the_date_are_not_shown(self):
        text = self.run_check("Priya Nair", "Payment Approver", as_of="2026-10-01")[1]
        self.assertIn("DEC-0002", text)
        self.assertNotIn("DEC-0003", text)


if __name__ == "__main__":
    unittest.main()
