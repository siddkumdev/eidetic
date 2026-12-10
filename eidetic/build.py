"""CSV files -> Relate folder store."""
import csv
import shutil

from . import db, queries

LABELS = ("Person", "Team", "Role", "Permission", "Risk", "Request", "Decision", "Vendor", "Payment")


def read(csv_dir):
    tables = {}
    for path in sorted(csv_dir.glob("*.csv")):
        with open(path, newline="", encoding="utf-8") as handle:
            tables[path.stem] = [{k: (v or None) for k, v in row.items()} for row in csv.DictReader(handle)]
    if not tables:
        raise SystemExit(f"No CSV files in {csv_dir}. Run: python -m eidetic generate")
    return tables


def load(conn, tables):
    """Write every node and relationship. Assumes the graph is empty."""
    t = tables
    history = [dict(h, risks=(h["risks"] or "").split(";") if h["risks"] else [],
                    cites=h["cites"].split(";") if h["cites"] else []) for h in t["history"]]
    people_grants = [g for g in t["grants"] if g["holder_id"].startswith("P-")]
    team_grants = [g for g in t["grants"] if g["holder_id"].startswith("T-")]
    risk_permissions = [{"risk": r["id"], "permission": p} for r in t["risks"] for p in (r["perm_a"], r["perm_b"])]

    def run(query, rows):
        if rows:
            conn.execute("UNWIND $rows AS r " + query, {"rows": rows})

    run("CREATE (:Person {id: r.id, name: r.name, title: r.title, dept: r.dept})", t["people"])
    run("CREATE (:Team {id: r.id, name: r.name, level: toInteger(r.level)})", t["teams"])
    run("MATCH (c:Team {id: r.id}), (p:Team {id: r.parent_id}) CREATE (c)-[:MEMBER_OF]->(p)",
        [x for x in t["teams"] if x["parent_id"]])
    run("MATCH (p:Person {id: r.person_id}), (x:Team {id: r.team_id}) CREATE (p)-[:MEMBER_OF]->(x)", t["memberships"])
    run("CREATE (:Permission {id: r.id, name: r.name, system: r.system})", t["permissions"])
    run("MATCH (o:Person {id: r.owner_id}) CREATE (:Role {id: r.id, name: r.name, system: r.system})-[:OWNED_BY]->(o)",
        t["roles"])
    run("MATCH (x:Role {id: r.role_id}), (p:Permission {id: r.permission_id}) CREATE (x)-[:GRANTS]->(p)",
        t["role_permissions"])
    run("CREATE (:Risk {id: r.id, name: r.name, why: r.why, severity: r.severity})", t["risks"])
    run("MATCH (p:Permission {id: r.permission}), (k:Risk {id: r.risk}) CREATE (p)-[:PART_OF]->(k)", risk_permissions)
    for label, grants in (("Person", people_grants), ("Team", team_grants)):
        run(f"MATCH (h:{label} {{id: r.holder_id}}), (x:Role {{id: r.role_id}}) "
            "CREATE (h)-[:HAS_ROLE {since: date(r.since), "
            "expires: CASE WHEN r.expires IS NULL THEN null ELSE date(r.expires) END}]->(x)", grants)
    run("MATCH (p:Person {id: r.person_id}), (x:Role {id: r.role_id}), (a:Person {id: r.approver_id}) "
        "CREATE (q:Request {id: r.request_id, at: date(r.decided_at)})-[:BY]->(p), (q)-[:FOR]->(x), "
        "(d:Decision {id: r.decision_id, outcome: r.outcome, reason: r.reason, conditions: r.conditions, "
        "decided_at: date(r.decided_at), "
        "expires: CASE WHEN r.expires IS NULL THEN null ELSE date(r.expires) END})-[:ON]->(q), "
        "(d)-[:DECIDED_BY]->(a)", history)
    run("MATCH (q:Request {id: r.request_id}) UNWIND r.risks AS risk MATCH (k:Risk {id: risk}) "
        "CREATE (q)-[:TRIGGERS]->(k)", history)
    run("MATCH (p:Person {id: r.created_by}) "
        "CREATE (:Vendor {id: r.id, name: r.name, created_at: date(r.created_at)})-[:CREATED_BY]->(p)", t["vendors"])
    run("MATCH (v:Vendor {id: r.vendor_id}), (p:Person {id: r.run_by}) "
        "CREATE (x:Payment {id: r.id, amount: toInteger(r.amount), paid_at: date(r.paid_at)})-[:TO]->(v), "
        "(x)-[:RUN_BY]->(p)", t["payments"])
    run("MATCH (d:Decision {id: r.decision_id}) UNWIND r.cites AS cited MATCH (old:Decision {id: cited}) "
        "CREATE (d)-[:CITES]->(old)", history)
    run("MATCH (p:Person {id: r.person_id}), (x:Role {id: r.role_id}) "
        "CREATE (p)-[:HAS_ROLE {since: date(r.decided_at), expires: date(r.expires), decision_id: r.decision_id}]->(x)",
        [h for h in history if h["outcome"] == "approved"])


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
        conn.autocommit = False
        load(conn, tables)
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
        conn.execute(queries.SEARCH_INDEX)  # a working copy made before the index existed gets it now
        conn.autocommit = False
        try:
            conn.execute("MATCH (n) DETACH DELETE n")
            load(conn, tables)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    finally:
        conn.close()
    return "reloaded in place"
