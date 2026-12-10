import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from eidetic import db, worlds
from eidetic.build import read
from eidetic.check import check, scan


def write(folder, tables):
    for name, text in tables.items():
        Path(folder, f"{name}.csv").write_text(text, encoding="utf-8")


class Import(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.patch = mock.patch.object(worlds, "WORLDS", Path(self.tmp.name, "worlds"))
        self.patch.start()
        self.src = Path(self.tmp.name, "src")
        self.src.mkdir()
        write(self.src, worlds.template())

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_template_imports_and_finds_its_risk(self):
        home = worlds.import_world(self.src, "example", {"title": "Example", "as_of": "2026-06-01", "inbox": []})
        conn = db.connect(home / "seed", read_only=True)
        try:
            found = check(conn, "Ada Example", "Change Approver", "2026-06-01", fixes=True)
            self.assertEqual([r["risk"] for r in found["risks"]], ["RISK-1"])
            self.assertEqual([(c["person"]["name"], c["risk"]) for c in scan(conn, "2026-06-01")["conflicts"]], [("Bo Example", "RISK-1")])
        finally:
            conn.close()
        self.assertEqual([w["name"] for w in worlds.listed()], ["harbourline", "example"])

    def test_every_problem_is_named(self):
        tables = read(self.src)
        tables["grants"][0]["since"] = "01/01/2026"
        tables["role_permissions"].append({"role_id": "R-NOPE", "permission_id": "deploy.prod"})
        tables["risks"][0]["perm_b"] = "deploy.prod"
        del tables["teams"]
        found = worlds.problems(tables)
        self.assertEqual(found, ["teams.csv is missing (columns: id, name, level, parent_id)"])
        tables["teams"] = read(self.src)["teams"]
        found = "\n".join(worlds.problems(tables))
        for bit in ("grants.csv line 2: since '01/01/2026'", "role_permissions.csv line 4: role_id 'R-NOPE'",
                    "two different permissions"):
            self.assertIn(bit, found)

    def test_refuses_bad_input(self):
        Path(self.src, "people.csv").write_text("id,name,title\nP-1,Ada,Eng\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "people.csv lacks column"):
            worlds.import_world(self.src, "broken", {"as_of": "2026-06-01", "inbox": []})
        with self.assertRaisesRegex(ValueError, "lowercase"):
            worlds.import_world(self.src, "Bad Name", {})
        self.assertFalse(Path(worlds.WORLDS, "broken").exists())


class AwsWorld(unittest.TestCase):
    """The committed iam-vulnerable world: real users and policies, checked against the Terraform it came from."""

    def test_shape_and_findings(self):
        home = db.ROOT / "data" / "worlds" / "iam-vulnerable"
        meta = json.loads((home / "world.json").read_text(encoding="utf-8"))
        self.assertFalse(meta["invented"])
        self.assertIn("MIT", meta["source"])
        conn = db.connect(home / "seed", read_only=True)
        try:
            found = scan(conn, meta["as_of"])
            # each user named for a pass-role escalation really holds both halves through its own policy
            people = {c["person"]["name"] for c in found["conflicts"]}
            self.assertIn("privesc3-CreateEC2WithExistingInstanceProfile-user", people)
            self.assertIn("privesc15-PassExistingRoleToNewLambdaThenInvoke-user", people)
            # group membership counts: the sre user gets admin through the sre group
            via = db.rows(conn, "MATCH (:Person {name: 'privesc-sre-user'})-[:MEMBER_OF]->(g:Team) RETURN g.name AS g")
            self.assertEqual([r["g"] for r in via], ["privesc-sre-group"])
            for ticket, person, role, as_of, why in meta["inbox"]:
                self.assertTrue(why.startswith("Hypothetical request"))
                check(conn, person, role, as_of, fixes=False)
        finally:
            conn.close()
        with open(home / "csv" / "people.csv", encoding="utf-8") as handle:
            self.assertEqual(len(list(csv.DictReader(handle))), meta["counts"]["users"])
        with open(home / "csv" / "role_permissions.csv", encoding="utf-8") as handle:
            granting = {r["role_id"] for r in csv.DictReader(handle)}
        self.assertEqual(len(granting), meta["counts"]["policies"], "every policy's actions were read, both Terraform styles")
