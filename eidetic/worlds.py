"""Other organisations ("worlds"): a folder of Eidetic CSVs, checked, then built into its own Relate store.

data/worlds/<name>/ holds csv/ (the input), world.json (title, date, source, inbox) and seed/ (the built store).
Harbourline Supplies, the invented company, stays where it was: data/csv and data/seed.
"""
import csv
import io
import json
import re
import shutil

from . import db
from .build import LOAD_KEYS, build, read

WORLDS = db.ROOT / "data" / "worlds"
COLUMNS = {
    "people": ["id", "name", "title", "dept"],
    "teams": ["id", "name", "level", "parent_id"],
    "memberships": ["person_id", "team_id"],
    "permissions": ["id", "name", "system"],
    "roles": ["id", "name", "system", "owner_id"],
    "role_permissions": ["role_id", "permission_id"],
    "grants": ["holder_id", "role_id", "since", "expires"],
    "risks": ["id", "name", "why", "severity", "perm_a", "perm_b"],
    # optional: decisions, suppliers and payments
    "history": ["request_id", "decision_id", "person_id", "role_id", "decided_at", "outcome", "reason", "conditions",
                "expires", "approver_id", "risks", "cites"],
    "vendors": ["id", "name", "created_by", "created_at"],
    "payments": ["id", "vendor_id", "amount", "paid_at", "run_by"],
}
OPTIONAL = {"history", "vendors", "payments"}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
assert set(COLUMNS) == set(LOAD_KEYS)


def problems(tables, limit=30):
    """Everything wrong with a set of tables, as readable lines; empty when they can be loaded."""
    out = []
    say = lambda text: out.append(text) if len(out) < limit else None
    for name, cols in COLUMNS.items():
        if name not in tables:
            if name not in OPTIONAL:
                say(f"{name}.csv is missing (columns: {', '.join(cols)})")
            continue
        rows = tables[name]
        missing = [c for c in cols if rows and c not in rows[0]]
        if missing:
            say(f"{name}.csv lacks column(s): {', '.join(missing)}")
    if out:
        return out
    t = {k: tables.get(k) or [] for k in COLUMNS}
    ids = {}
    for name in ("people", "teams", "permissions", "roles", "risks", "vendors", "payments"):
        seen = set()
        for i, r in enumerate(t[name], start=2):
            if not r["id"]:
                say(f"{name}.csv line {i}: empty id")
            elif r["id"] in seen:
                say(f"{name}.csv line {i}: id {r['id']} appears twice")
            seen.add(r["id"])
        ids[name] = seen
    if ids["people"] & ids["teams"]:
        say(f"people and teams share ids: {', '.join(sorted(ids['people'] & ids['teams'])[:5])}")
    holders = ids["people"] | ids["teams"]

    def ref(name, col, pool, label, required=True):
        for i, r in enumerate(t[name], start=2):
            v = r.get(col)
            if v is None and not required:
                continue
            if v not in pool:
                say(f"{name}.csv line {i}: {col} '{v}' is not a known {label}")

    def dates(name, col, required):
        for i, r in enumerate(t[name], start=2):
            v = r.get(col)
            if (v or required) and not DATE.match(v or ""):
                say(f"{name}.csv line {i}: {col} '{v}' is not a date like 2026-12-10")

    ref("teams", "parent_id", ids["teams"], "team", required=False)
    ref("memberships", "person_id", holders, "person or team")
    ref("memberships", "team_id", ids["teams"], "team")
    ref("roles", "owner_id", ids["people"], "person", required=False)
    ref("role_permissions", "role_id", ids["roles"], "role")
    ref("role_permissions", "permission_id", ids["permissions"], "permission")
    ref("grants", "holder_id", holders, "person or team")
    ref("grants", "role_id", ids["roles"], "role")
    dates("grants", "since", True)
    dates("grants", "expires", False)
    for i, r in enumerate(t["teams"], start=2):
        if not (r["level"] or "").isdigit():
            say(f"teams.csv line {i}: level '{r['level']}' is not a whole number")
    for i, r in enumerate(t["risks"], start=2):
        for col in ("perm_a", "perm_b"):
            if r[col] not in ids["permissions"]:
                say(f"risks.csv line {i}: {col} '{r[col]}' is not a known permission")
        if r["perm_a"] == r["perm_b"]:
            say(f"risks.csv line {i}: a forbidden pair needs two different permissions")
    ref("history", "person_id", ids["people"], "person")
    ref("history", "approver_id", ids["people"], "person")
    ref("history", "role_id", ids["roles"], "role")
    dates("history", "decided_at", True)
    dates("history", "expires", False)
    for i, r in enumerate(t["history"], start=2):
        if r["outcome"] not in ("approved", "denied"):
            say(f"history.csv line {i}: outcome must be approved or denied")
    ref("vendors", "created_by", ids["people"], "person")
    dates("vendors", "created_at", True)
    ref("payments", "vendor_id", ids["vendors"], "supplier")
    ref("payments", "run_by", ids["people"], "person")
    dates("payments", "paid_at", True)
    for i, r in enumerate(t["payments"], start=2):
        if not (r["amount"] or "").lstrip("-").isdigit():
            say(f"payments.csv line {i}: amount '{r['amount']}' is not whole dollars")
    if not t["people"]:
        say("people.csv has no rows")
    return out


def write_csv(folder, name, rows):
    with open(folder / f"{name}.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS[name], lineterminator="\n")
        writer.writeheader()
        writer.writerows({k: ("" if r.get(k) is None else r[k]) for k in COLUMNS[name]} for r in rows)


def import_world(csv_dir, name, meta):
    """Check the CSVs, copy them into data/worlds/<name>/csv, and build its store. Refuses with every problem found."""
    if not re.match(r"^[a-z0-9][a-z0-9-]{1,40}$", name):
        raise ValueError("A world name is lowercase letters, digits and dashes, like acme-iam")
    if name == "harbourline":
        raise ValueError("harbourline is the built-in company; pick another name")
    tables = read(csv_dir)
    found = problems(tables)
    if found:
        raise ValueError("Cannot import:\n  " + "\n  ".join(found))
    home = WORLDS / name
    if home.exists():
        shutil.rmtree(home)
    (home / "csv").mkdir(parents=True)
    for table, rows in tables.items():
        if table in COLUMNS:
            write_csv(home / "csv", table, rows)
    (home / "world.json").write_text(json.dumps(dict(meta, name=name), indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    build(home / "seed", home / "csv", force=True)
    return home


def harbourline():
    from .generate import AS_OF, INBOX
    return {"name": "harbourline", "title": "Harbourline Supplies", "as_of": AS_OF, "invented": True,
            "source": "Invented by this project: every person, supplier and payment is made up.",
            "inbox": [[t, p, f"ROLE-{r}", d, why] for t, p, r, d, why in INBOX]}


def listed():
    """Every world: Harbourline first, then each built folder under data/worlds."""
    out = [dict(harbourline(), seed=db.SEED)]
    for home in sorted(WORLDS.glob("*/world.json")) if WORLDS.exists() else []:
        meta = json.loads(home.read_text(encoding="utf-8"))
        out.append(dict(meta, seed=home.parent / "seed"))
    return out


def template():
    """An example org as CSV text per table: small, valid, and obviously made up."""
    rows = {
        "people": [{"id": "P-1", "name": "Ada Example", "title": "Engineer", "dept": "Platform"},
                   {"id": "P-2", "name": "Bo Example", "title": "Engineering Manager", "dept": "Platform"}],
        "teams": [{"id": "T-1", "name": "Example Co", "level": 0}, {"id": "T-2", "name": "Platform", "level": 1, "parent_id": "T-1"}],
        "memberships": [{"person_id": "P-1", "team_id": "T-2"}, {"person_id": "P-2", "team_id": "T-2"}],
        "permissions": [{"id": "deploy.prod", "name": "Deploy to production", "system": "CI"},
                        {"id": "approve.change", "name": "Approve a change", "system": "CI"}],
        "roles": [{"id": "R-DEPLOYER", "name": "Deployer", "system": "CI", "owner_id": "P-2"},
                  {"id": "R-APPROVER", "name": "Change Approver", "system": "CI", "owner_id": "P-2"}],
        "role_permissions": [{"role_id": "R-DEPLOYER", "permission_id": "deploy.prod"},
                             {"role_id": "R-APPROVER", "permission_id": "approve.change"}],
        "grants": [{"holder_id": "T-2", "role_id": "R-DEPLOYER", "since": "2026-01-01"},
                   {"holder_id": "P-2", "role_id": "R-APPROVER", "since": "2026-01-01"}],  # so the survey has one conflict to show
        "risks": [{"id": "RISK-1", "name": "Self-approved change", "why": "One person could approve and ship their own change",
                   "severity": "high", "perm_a": "deploy.prod", "perm_b": "approve.change"}],
    }
    out = {}
    for name, data in rows.items():
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=COLUMNS[name], lineterminator="\n")
        writer.writeheader()
        writer.writerows({k: ("" if r.get(k) is None else r[k]) for k in COLUMNS[name]} for r in data)
        out[name] = buffer.getvalue()
    return out
