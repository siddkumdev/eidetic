import hashlib
import tempfile
import unittest
from pathlib import Path

from eidetic import db
from eidetic.build import build, reset
from eidetic.generate import build_rows, check_truth, generate


def hashes(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir() if p.is_file()}


def count(store, query):
    conn = db.connect(store, read_only=True)
    try:
        return db.rows(conn, query)[0]["n"]
    finally:
        conn.close()


class Generator(unittest.TestCase):
    def setUp(self):
        self.data = build_rows()

    def test_same_seed_same_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            for run in ("a", "b"):
                generate(Path(tmp, run), Path(tmp, run, "requests.json"))
            self.assertEqual(hashes(Path(tmp, "a")), hashes(Path(tmp, "b")))

    def test_committed_csv_matches_generator(self):
        with tempfile.TemporaryDirectory() as tmp:
            generate(Path(tmp, "csv"), Path(tmp, "requests.json"))
            self.assertEqual(hashes(Path(tmp, "csv")), hashes(db.CSV_DIR))

    def test_shape(self):
        d = self.data
        self.assertEqual((len(d["people"]), len(d["teams"]), len(d["roles"]), len(d["permissions"])), (300, 40, 18, 22))
        self.assertEqual(len({p["name"] for p in d["people"]}), 300)
        parent = {t["id"]: t["parent_id"] for t in d["teams"]}
        for team in d["teams"]:
            seen, node = set(), team["id"]
            while node:
                self.assertNotIn(node, seen)
                seen.add(node)
                node = parent[node]
            self.assertLessEqual(len(seen), 4)

    def test_correct_answers_match_data(self):
        check_truth(self.data)

    def test_truth_check_catches_a_stray_grant(self):
        self.data["grants"].append({"holder_id": "T-001", "role_id": "ROLE-VENDOR-ADMIN",
                                    "since": "2026-02-01", "expires": ""})
        with self.assertRaises(ValueError):
            check_truth(self.data)


class Store(unittest.TestCase):
    def test_build_then_reset(self):
        data = build_rows()
        approved = sum(h["outcome"] == "approved" for h in data["history"])
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            seed, work = Path(tmp, "seed"), Path(tmp, "work")
            build(seed)
            self.assertEqual(count(seed, "MATCH (p:Person) RETURN count(p) AS n"), 300)
            self.assertEqual(count(seed, "MATCH ()-[h:HAS_ROLE]->() RETURN count(h) AS n"),
                             len(data["grants"]) + approved)
            self.assertEqual(count(seed, "MATCH ()-[m:MEMBER_OF]->() RETURN count(m) AS n"),
                             len(data["memberships"]) + len(data["teams"]) - 1)
            self.assertEqual(count(seed, "MATCH ()-[c:CITES]->() RETURN count(c) AS n"), 3)
            self.assertEqual(count(seed, "MATCH ()-[t:TRIGGERS]->() RETURN count(t) AS n"), 7)
            self.assertTrue((seed / "graph.json").exists())

            with self.assertRaises(SystemExit):
                build(seed)
            self.assertEqual(reset(work, seed), "copied from seed")
            conn = db.connect(work)
            conn.execute("CREATE (:Decision {id: 'DEC-9999'})")
            conn.commit()
            conn.close()
            self.assertEqual(reset(work, seed), "reloaded in place")
            self.assertEqual(count(work, "MATCH (d:Decision) RETURN count(d) AS n"), len(data["history"]))


if __name__ == "__main__":
    unittest.main()


class ExploreDoc(unittest.TestCase):
    def test_every_query_in_explore_md_runs_and_finds_something(self):
        import re
        text = (Path(__file__).parent.parent / "docs" / "explore.md").read_text(encoding="utf-8")
        queries = re.findall(r"```cypher\n(.*?)```", text, re.S)
        self.assertEqual(len(queries), 10)
        conn = db.connect(db.SEED, read_only=True)
        try:
            for q in queries:
                self.assertTrue(db.rows(conn, q), q)
        finally:
            conn.close()


class WholeCompany(unittest.TestCase):
    def test_scan_agrees_with_plain_python_for_everyone(self):
        from eidetic.evaluate import whole_company
        whole = whole_company(build_rows())
        self.assertEqual(whole["differ"], [])
        self.assertTrue(whole["used_agrees"])
        self.assertEqual(whole["used"], 6)
