"""CSV files -> Relate folder store."""
import csv
import shutil

from . import db, queries, seal
from .check import set_embeddings

LABELS = ("Person", "Team", "Role", "Permission", "Risk", "Request", "Decision", "Vendor", "Payment")


def read(csv_dir):
    tables = {}
    for path in sorted(csv_dir.glob("*.csv")):
        with open(path, newline="", encoding="utf-8") as handle:
            tables[path.stem] = [{k: (v or None) for k, v in row.items()} for row in csv.DictReader(handle)]
    if not tables:
        raise SystemExit(f"No CSV files in {csv_dir}. Run: python -m eidetic generate")
    return tables


# Each step is one Cypher statement run with UNWIND over the rows prepare() gives it. The browser import (api.js)
# runs these same statements on relate-wasm, so a dropped-in org loads exactly as `python -m eidetic import` does.
STEPS = [
    ("people", "CREATE (:Person {id: r.id, name: r.name, title: r.title, dept: r.dept})"),
    ("teams", "CREATE (:Team {id: r.id, name: r.name, level: toInteger(r.level)})"),
    ("team_parents", "MATCH (c:Team {id: r.id}), (p:Team {id: r.parent_id}) CREATE (c)-[:MEMBER_OF]->(p)"),
    ("memberships", "MATCH (p:Person|Team {id: r.person_id}), (x:Team {id: r.team_id}) CREATE (p)-[:MEMBER_OF]->(x)"),
    ("permissions", "CREATE (:Permission {id: r.id, name: r.name, system: r.system})"),
    ("roles", "CREATE (x:Role {id: r.id, name: r.name, system: r.system}) WITH x, r "
              "OPTIONAL MATCH (o:Person {id: r.owner_id}) "
              "FOREACH (owner IN CASE WHEN o IS NULL THEN [] ELSE [o] END | CREATE (x)-[:OWNED_BY]->(owner))"),
    ("role_permissions", "MATCH (x:Role {id: r.role_id}), (p:Permission {id: r.permission_id}) CREATE (x)-[:GRANTS]->(p)"),
    ("risks", "CREATE (:Risk {id: r.id, name: r.name, why: r.why, severity: r.severity})"),
    ("risk_permissions", "MATCH (p:Permission {id: r.permission}), (k:Risk {id: r.risk}) CREATE (p)-[:PART_OF]->(k)"),
    ("grants", "MATCH (h:Person|Team {id: r.holder_id}), (x:Role {id: r.role_id}) "
               "CREATE (h)-[:HAS_ROLE {since: date(r.since), "
               "expires: CASE WHEN r.expires IS NULL THEN null ELSE date(r.expires) END}]->(x)"),
    ("history", "MATCH (p:Person {id: r.person_id}), (x:Role {id: r.role_id}), (a:Person {id: r.approver_id}) "
                "CREATE (q:Request {id: r.request_id, at: date(r.decided_at)})-[:BY]->(p), (q)-[:FOR]->(x), "
                "(d:Decision {id: r.decision_id, outcome: r.outcome, reason: r.reason, conditions: r.conditions, "
                "decided_at: date(r.decided_at), "
                "expires: CASE WHEN r.expires IS NULL THEN null ELSE date(r.expires) END})-[:ON]->(q), "
                "(d)-[:DECIDED_BY]->(a)"),
    ("history", "MATCH (q:Request {id: r.request_id}) UNWIND r.risks AS risk MATCH (k:Risk {id: risk}) "
                "CREATE (q)-[:TRIGGERS]->(k)"),
    ("vendors", "MATCH (p:Person {id: r.created_by}) "
                "CREATE (:Vendor {id: r.id, name: r.name, created_at: date(r.created_at)})-[:CREATED_BY]->(p)"),
    ("payments", "MATCH (v:Vendor {id: r.vendor_id}), (p:Person {id: r.run_by}) "
                 "CREATE (x:Payment {id: r.id, amount: toInteger(r.amount), paid_at: date(r.paid_at)})-[:TO]->(v), "
                 "(x)-[:RUN_BY]->(p)"),
    ("history", "MATCH (d:Decision {id: r.decision_id}) UNWIND r.cites AS cited MATCH (old:Decision {id: cited}) "
                "CREATE (d)-[:CITES]->(old)"),
    ("approved", "MATCH (p:Person {id: r.person_id}), (x:Role {id: r.role_id}) "
                 "CREATE (p)-[:HAS_ROLE {since: date(r.decided_at), expires: date(r.expires), decision_id: r.decision_id}]->(x)"),
]


LOAD_KEYS = ("people", "teams", "memberships", "permissions", "roles", "role_permissions", "risks", "grants",
             "history", "vendors", "payments")


def prepare(tables):
    """The rows each step needs. Decisions, suppliers and payments are optional; everything else is required."""
    t = {k: tables.get(k) or [] for k in LOAD_KEYS}
    history = [dict(h, risks=h["risks"].split(";") if h.get("risks") else [],
                    cites=h["cites"].split(";") if h.get("cites") else []) for h in t["history"]]
    return dict(t, history=history, team_parents=[x for x in t["teams"] if x.get("parent_id")],
                risk_permissions=[{"risk": r["id"], "permission": p} for r in t["risks"] for p in (r["perm_a"], r["perm_b"])],
                approved=[h for h in history if h["outcome"] == "approved"])


def load(conn, tables):
    """Write every node and relationship. Assumes the graph is empty."""
    rows = prepare(tables)
    for name, query in STEPS:
        if rows[name]:
            conn.execute("UNWIND $rows AS r " + query, {"rows": rows[name]})


def build(target=db.SEED, csv_dir=db.CSV_DIR, force=False):
    tables = read(csv_dir)
    if target.exists():
        if not force:
            raise SystemExit(f"{target} already exists. Use --force to rebuild it.")
        shutil.rmtree(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = db.connect(target)
    try:
        for label in LABELS:
            conn.execute(f"CREATE CONSTRAINT FOR (n:{label}) REQUIRE n.id IS UNIQUE")
        conn.execute(queries.SEARCH_INDEX)
        conn.execute(queries.VECTOR_INDEX)
        conn.autocommit = False
        load(conn, tables)
        set_embeddings(conn)
        seal.seal(conn)
        conn.commit()
        conn.flush()
    finally:
        conn.close()


def reset(work=db.WORK, seed=db.SEED, csv_dir=db.CSV_DIR):
    """Fresh working copy. An existing one is reloaded in place: deleting it breaks a running MCP server."""
    if not work.exists():
        if not seed.exists():
            raise SystemExit(f"No seed store at {seed}. Run: python -m eidetic build")
        shutil.copytree(seed, work)
        return "copied from seed"
    tables = read(csv_dir)
    conn = db.connect(work)
    try:
        conn.execute(queries.SEARCH_INDEX)  # a working copy made before the indexes existed gets them now
        conn.execute(queries.VECTOR_INDEX)
        conn.autocommit = False
        try:
            conn.execute("MATCH (n) DETACH DELETE n")
            load(conn, tables)
            set_embeddings(conn)
            seal.seal(conn)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    finally:
        conn.close()
    return "reloaded in place"
