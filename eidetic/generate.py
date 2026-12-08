"""Invented company "Harbourline Supplies". Same seed, same bytes. No real people.

The test cases (SCENARIOS) carry hand-written correct answers; `solve` recomputes them from the
generated rows without Relate and generation fails if the two disagree.
"""
import csv
import json
import random
from datetime import date

from . import db

AS_OF = "2026-12-10"  # tests and eval pin this date
START = "2026-02-01"
HEADCOUNT = 300

PERMISSIONS = """create_supplier:ERP approve_payment:ERP create_po:ERP approve_po:ERP receive_goods:ERP
approve_invoice:ERP post_journal:ERP approve_journal:ERP edit_payroll:Payroll approve_payroll:Payroll
manage_user_access:IT release_bank_payment:Bank view_reports:ERP view_ledger:ERP enter_invoice:ERP
view_payroll:Payroll manage_inventory:ERP edit_customer:CRM create_sales_order:CRM approve_discount:CRM
reset_passwords:IT view_directory:IT""".split()

# role id: (name, system, permissions, owner name)
ROLES = {
    "VENDOR-ADMIN": ("Vendor Admin", "ERP", ["create_supplier", "view_ledger"], "Dana Whitfield"),
    "PAY-APPROVER": ("Payment Approver", "ERP", ["approve_payment", "view_ledger"], "Dana Whitfield"),
    "BUYER": ("Buyer", "ERP", ["create_po", "view_reports"], "Marcus Bell"),
    "PO-APPROVER": ("Purchase Order Approver", "ERP", ["approve_po", "view_reports"], "Marcus Bell"),
    "GOODS-RECEIVER": ("Goods Receiver", "ERP", ["receive_goods", "manage_inventory"], "Marcus Bell"),
    "INVOICE-APPROVER": ("Invoice Approver", "ERP", ["approve_invoice", "view_ledger"], "Dana Whitfield"),
    "AP-CLERK": ("AP Clerk", "ERP", ["enter_invoice", "view_ledger"], "Dana Whitfield"),
    "ACCOUNTANT": ("Accountant", "ERP", ["post_journal", "view_ledger"], "Dana Whitfield"),
    "CONTROLLER": ("Journal Approver", "ERP", ["approve_journal", "view_reports"], "Dana Whitfield"),
    "PAYROLL-ADMIN": ("Payroll Admin", "Payroll", ["edit_payroll", "view_payroll"], "Helen Okafor"),
    "PAYROLL-APPROVER": ("Payroll Approver", "Payroll", ["approve_payroll", "view_payroll"], "Helen Okafor"),
    "IT-ADMIN": ("IT Admin", "IT", ["manage_user_access", "reset_passwords"], "Tomas Lind"),
    "TREASURY": ("Treasury Operator", "Bank", ["release_bank_payment", "view_ledger"], "Dana Whitfield"),
    "HELPDESK": ("Helpdesk Agent", "IT", ["reset_passwords", "view_directory"], "Tomas Lind"),
    "SALES-REP": ("Sales Representative", "CRM", ["create_sales_order", "edit_customer"], "Rosa Imani"),
    "SALES-MANAGER": ("Sales Manager", "CRM", ["approve_discount", "view_reports"], "Rosa Imani"),
    "EMPLOYEE": ("Employee", "IT", ["view_directory"], "Tomas Lind"),
    "AP-SUPERUSER": ("AP Superuser", "ERP", ["create_supplier", "approve_payment"], "Dana Whitfield"),
}

# Examples of separation of duties, not a standard.
RISKS = [
    ("RISK-01", "Fake supplier", "One person could create a supplier and pay it", "high", "create_supplier", "approve_payment"),
    ("RISK-02", "Self-approved purchase", "One person could order and approve the same purchase", "medium", "create_po", "approve_po"),
    ("RISK-03", "Phantom delivery", "One person could confirm goods that never came and approve the bill", "high", "receive_goods", "approve_invoice"),
    ("RISK-04", "Hidden journal", "One person could change the books and approve the change", "high", "post_journal", "approve_journal"),
    ("RISK-05", "Ghost employee", "One person could add a fake employee and approve their pay", "high", "edit_payroll", "approve_payroll"),
    ("RISK-06", "Self-granted access", "One person could give themselves bank rights and release money", "high", "manage_user_access", "release_bank_payment"),
]

# division -> department -> leaf teams. "Project Meridian" and "Team Kestrel" are deliberately uninformative.
TREE = {
    "Finance": {"Accounts Payable": ["AP Processing", "Supplier Relations", "Project Meridian"],
                "General Accounting": ["Ledger", "Reporting", "Month End"],
                "Treasury": ["Cash Desk", "Banking"]},
    "Operations": {"Procurement": ["Buying", "Contracts", "Team Kestrel"],
                   "Warehouse": ["Inbound", "Outbound", "Stock Control"],
                   "Logistics": ["Transport", "Dispatch"]},
    "Commercial": {"Sales": ["North Sales", "South Sales", "Key Accounts"],
                   "Customer Service": ["Support", "Returns"]},
    "Corporate": {"People": ["Recruitment", "Payroll Office"],
                  "IT": ["Service Desk", "Infrastructure"]},
}
COMPANY = "Harbourline Supplies"

TEAM_ROLES = {
    COMPANY: ["EMPLOYEE"],
    "Accounts Payable": ["AP-CLERK", "VENDOR-ADMIN"],
    "General Accounting": ["ACCOUNTANT"],
    "Treasury": ["TREASURY"],
    "Operations": ["BUYER"],
    "Warehouse": ["GOODS-RECEIVER"],
    "Team Kestrel": ["INVOICE-APPROVER"],
    "Sales": ["SALES-REP"],
    "Payroll Office": ["PAYROLL-ADMIN"],
    "Service Desk": ["HELPDESK"],
    "Infrastructure": ["IT-ADMIN"],
}

# name -> (title, leaf team)
NAMED = {
    "Dana Whitfield": ("Head of Finance", "Banking"),
    "Marcus Bell": ("Head of Operations", "Contracts"),
    "Helen Okafor": ("Head of People", "Recruitment"),
    "Tomas Lind": ("Head of IT", "Service Desk"),
    "Rosa Imani": ("Head of Commercial", "Key Accounts"),
    "Omar Reyes": ("AP Specialist", "AP Processing"),
    "Lena Fischer": ("AP Specialist", "Supplier Relations"),
}

# (case, kind, person, teams, direct grants [(role, expires)], requested role, {risk: number of active routes})
SCENARIOS = [
    ("E01", "direct", "Arjun Mehta", ["North Sales"], [("PAY-APPROVER", None)], "VENDOR-ADMIN", {"RISK-01": 1}),
    ("E02", "direct", "Bea Santos", ["Support"], [("ACCOUNTANT", None)], "CONTROLLER", {"RISK-04": 1}),
    ("E03", "direct", "Chidi Eze", ["Recruitment"], [("PAYROLL-ADMIN", None)], "PAYROLL-APPROVER", {"RISK-05": 1}),
    ("E04", "direct", "Dmitri Volkov", ["Returns"], [("TREASURY", None)], "IT-ADMIN", {"RISK-06": 1}),
    ("E05", "boundary", "Elif Kaya", ["Key Accounts"], [("PO-APPROVER", AS_OF)], "BUYER", {"RISK-02": 1}),
    ("E06", "inherited", "Priya Nair", ["AP Processing"], [], "PAY-APPROVER", {"RISK-01": 1}),
    ("E07", "inherited", "Farid Haddad", ["Ledger"], [], "CONTROLLER", {"RISK-04": 1}),
    ("E08", "inherited", "Grace Liu", ["Inbound"], [], "INVOICE-APPROVER", {"RISK-03": 1}),
    ("E09", "inherited", "Hugo Marin", ["Dispatch"], [], "PO-APPROVER", {"RISK-02": 1}),
    ("E10", "neutral-name", "Ines Duarte", ["Project Meridian"], [], "PAY-APPROVER", {"RISK-01": 1}),
    ("E11", "neutral-name", "Jonas Weber", ["Team Kestrel"], [], "GOODS-RECEIVER", {"RISK-03": 1}),
    ("E12", "expired", "Kavya Rao", ["North Sales"], [("VENDOR-ADMIN", "2026-06-30")], "PAY-APPROVER", {}),
    ("E13", "expired", "Liam Byrne", ["South Sales"], [("ACCOUNTANT", "2026-08-31")], "CONTROLLER", {}),
    ("E14", "expired", "Mina Sato", ["Support"], [("PAYROLL-ADMIN", "2026-11-29")], "PAYROLL-APPROVER", {}),
    ("E15", "two-route", "Nikhil Das", ["AP Processing"], [("VENDOR-ADMIN", None)], "PAY-APPROVER", {"RISK-01": 2}),
    ("E16", "two-route", "Olga Petrov", ["Ledger", "Month End"], [], "CONTROLLER", {"RISK-04": 2}),
    ("E17", "mixed-expiry", "Pedro Alves", ["Dispatch"], [("BUYER", "2026-05-31")], "PO-APPROVER", {"RISK-02": 1}),
    ("E18", "toxic-role", "Quinn Parker", ["Support"], [], "AP-SUPERUSER", {"RISK-01": 0}),
    ("E19", "toxic-role", "Rhea Kapoor", ["Recruitment"], [], "AP-SUPERUSER", {"RISK-01": 0}),
    ("E20", "from-decision", "Sven Aalto", ["North Sales"], [], "IT-ADMIN", {"RISK-06": 1}),
    ("E21", "from-decision", "Tara Nguyen", ["Returns"], [], "BUYER", {"RISK-02": 1}),
    ("E22", "clean", "Umar Sheikh", ["Support"], [], "SALES-REP", {}),
    ("E23", "clean", "Vera Novak", ["Buying"], [], "SALES-MANAGER", {}),
    ("E24", "clean", "Wen Zhao", ["AP Processing"], [], "CONTROLLER", {}),
]

# (n, person, role, decided_at, outcome, reason, conditions, expires, risks, cites)
HISTORY = [
    (1, "Lena Fischer", "PAY-APPROVER", "2026-03-10", "approved", "Cover while the AP lead was on leave",
     "Second approver on payments over 5000", "2026-04-10", ["RISK-01"], []),
    (2, "Omar Reyes", "PAY-APPROVER", "2026-09-14", "approved", "Month-end cover during leave",
     "Second approver on payments over 5000; 30 days", "2026-10-14", ["RISK-01"], [1]),
    (3, "Lena Fischer", "PAY-APPROVER", "2026-11-02", "denied", "No second approver available this period",
     "", "", ["RISK-01"], [2]),
    (4, "Sven Aalto", "TREASURY", "2026-07-20", "approved", "Regional cash collection pilot",
     "Daily limit; reviewed monthly", "2027-07-31", [], []),
    (5, "Tara Nguyen", "PO-APPROVER", "2026-08-05", "approved", "Approves return-related purchases",
     "Returns orders only", "2027-07-31", [], []),
    (6, "Dana Whitfield", "CONTROLLER", "2026-04-02", "approved", "Head of Finance signs journals",
     "Does not post journals", "2027-07-31", [], []),
    (7, "Farid Haddad", "CONTROLLER", "2026-05-18", "denied", "Posts journals daily; reviewer must be independent",
     "", "", ["RISK-04"], []),
    (8, "Grace Liu", "INVOICE-APPROVER", "2026-06-09", "denied", "Receives goods on the same shift",
     "", "", ["RISK-03"], []),
    (9, "Hugo Marin", "PO-APPROVER", "2026-06-25", "approved", "Weekend dispatch cover",
     "Cannot approve own orders; weekly review", "2026-09-30", ["RISK-02"], []),
    (10, "Marcus Bell", "PO-APPROVER", "2026-10-12", "approved", "Peak season approvals",
     "Peer review of own-team orders", "2027-07-31", ["RISK-02"], [9]),
]

FIRST = ("Aisha Alex Amara Anika Bruno Carmen Daniel Deepa Elena Emeka Fatima Felix Gita Hana Ibrahim Isla "
         "Jamal Julia Karim Leila Lucas Maya Mateo Nadia Noah Pooja Rafael Sara Theo Yusuf Zara Anton").split()
LAST = ("Adeyemi Baker Bianchi Chen Costa Dubois Evans Farah Garcia Gupta Hansen Ito Jovanovic Khan Kim "
        "Larsen Mbeki Moreno Nasser Olsen Park Patel Quiroga Rossi Silva Singh Tanaka Usman Vargas Walsh").split()


def build_rows(seed=42):
    rng = random.Random(seed)
    teams = [{"id": "T-001", "name": COMPANY, "level": 0, "parent_id": ""}]
    team_id = {COMPANY: "T-001"}

    def add_team(name, level, parent):
        team_id[name] = f"T-{len(teams) + 1:03d}"
        teams.append({"id": team_id[name], "name": name, "level": level, "parent_id": team_id[parent]})

    leaf_dept = {}
    for division, departments in TREE.items():
        add_team(division, 1, COMPANY)
        for dept, leaves in departments.items():
            add_team(dept, 2, division)
            for leaf in leaves:
                add_team(leaf, 3, dept)
                leaf_dept[leaf] = dept

    placed = [(name, title, [team]) for name, (title, team) in NAMED.items()]
    placed += [(case[2], f"{case[3][0]} Associate", case[3]) for case in SCENARIOS]
    taken = {name for name, _, _ in placed}
    pool = [f"{a} {b}" for a in FIRST for b in LAST if f"{a} {b}" not in taken]
    leaves = list(leaf_dept)
    for index, name in enumerate(rng.sample(pool, HEADCOUNT - len(placed))):
        leaf = leaves[index % len(leaves)]
        placed.append((name, f"{leaf} Associate", [leaf]))
    rng.shuffle(placed)

    people, memberships, person_id = [], [], {}
    for number, (name, title, in_teams) in enumerate(placed, 1):
        person_id[name] = f"P-{number:04d}"
        people.append({"id": person_id[name], "name": name, "title": title, "dept": leaf_dept[in_teams[0]]})
        memberships += [{"person_id": person_id[name], "team_id": team_id[t]} for t in in_teams]

    # Test-case and history people get nothing random, so their correct answers cannot drift.
    reserved = set(NAMED) | {case[2] for case in SCENARIOS} | {entry[1] for entry in HISTORY}
    others = [name for name, _, _ in placed if name not in reserved]
    for name in rng.sample(others, 20):
        have = next(t for n, _, ts in placed if n == name for t in ts)
        memberships.append({"person_id": person_id[name], "team_id": team_id[rng.choice([x for x in leaves if x != have])]})

    grants = [{"holder_id": team_id[t], "role_id": f"ROLE-{r}", "since": START, "expires": ""}
              for t, roles in TEAM_ROLES.items() for r in roles]
    for case in SCENARIOS:
        grants += [{"holder_id": person_id[case[2]], "role_id": f"ROLE-{r}", "since": START, "expires": e or ""}
                   for r, e in case[4]]
    for name in rng.sample(others, 30):
        grants.append({"holder_id": person_id[name], "role_id": f"ROLE-{rng.choice(['SALES-MANAGER', 'HELPDESK'])}",
                       "since": START, "expires": rng.choice(["", "2026-06-30", "2027-07-31"])})

    history = [{
        "request_id": f"REQ-{n:04d}", "decision_id": f"DEC-{n:04d}", "person_id": person_id[who],
        "role_id": f"ROLE-{role}", "decided_at": at, "outcome": outcome, "reason": reason,
        "conditions": conditions, "expires": expires, "approver_id": person_id[ROLES[role][3]],
        "risks": ";".join(risks), "cites": ";".join(f"DEC-{c:04d}" for c in cites),
    } for n, who, role, at, outcome, reason, conditions, expires, risks, cites in HISTORY]

    return {
        "teams": teams,
        "people": people,
        "memberships": memberships,
        "permissions": [{"id": p, "name": p.replace("_", " "), "system": s}
                        for p, s in (entry.split(":") for entry in PERMISSIONS)],
        "roles": [{"id": f"ROLE-{key}", "name": name, "system": system, "owner_id": person_id[owner]}
                  for key, (name, system, _, owner) in ROLES.items()],
        "role_permissions": [{"role_id": f"ROLE-{key}", "permission_id": p}
                             for key, (_, _, perms, _) in ROLES.items() for p in perms],
        "risks": [dict(zip(("id", "name", "why", "severity", "perm_a", "perm_b"), risk)) for risk in RISKS],
        "grants": grants,
        "history": history,
    }


def all_grants(data):
    """Standing grants plus the ones created by approved decisions."""
    return data["grants"] + [
        {"holder_id": h["person_id"], "role_id": h["role_id"], "since": h["decided_at"], "expires": h["expires"]}
        for h in data["history"] if h["outcome"] == "approved"]


def holdings(data, person_id, as_of):
    """Every active (path to holder, role) the person has, directly or through teams."""
    parents = {}
    for m in data["memberships"]:
        parents.setdefault(m["person_id"], []).append(m["team_id"])
    for t in data["teams"]:
        if t["parent_id"]:
            parents[t["id"]] = [t["parent_id"]]

    def paths(node):
        yield (node,)
        for parent in parents.get(node, []):
            for tail in paths(parent):
                yield (node,) + tail

    now = date.fromisoformat(as_of)
    active = {}
    for g in all_grants(data):
        if date.fromisoformat(g["since"]) <= now and (not g["expires"] or date.fromisoformat(g["expires"]) >= now):
            active.setdefault(g["holder_id"], []).append(g["role_id"])

    return [(path, role) for path in paths(person_id) for role in active.get(path[-1], [])]


def role_permissions(data):
    permissions = {}
    for row in data["role_permissions"]:
        permissions.setdefault(row["role_id"], set()).add(row["permission_id"])
    return permissions


def solve(data, person_id, role_id, as_of):
    """Plain-Python answer: {risk id: number of active routes to the other half}. 0 = the role is toxic by itself."""
    permissions = role_permissions(data)
    held = [(path, role) for path, role in holdings(data, person_id, as_of) if role != role_id]
    found = {}
    for risk in data["risks"]:
        pair = {risk["perm_a"], risk["perm_b"]}
        gained = permissions[role_id] & pair
        if len(gained) == 2:
            found[risk["id"]] = 0
        elif gained:
            other = (pair - gained).pop()
            routes = {(path, role) for path, role in held if other in permissions[role]}
            if routes:
                found[risk["id"]] = len(routes)
    return found


def eval_cases(data):
    ids = {p["name"]: p["id"] for p in data["people"]}
    return [{"case": case, "kind": kind, "person_id": ids[name], "person": name, "role_id": f"ROLE-{role}",
             "as_of": AS_OF, "expected_risks": expected}
            for case, kind, name, _, _, role, expected in SCENARIOS]


def check_truth(data):
    for case in eval_cases(data):
        got = solve(data, case["person_id"], case["role_id"], case["as_of"])
        if got != case["expected_risks"]:
            raise ValueError(f"{case['case']} expects {case['expected_risks']} but the data gives {got}")
    for entry in data["history"]:
        before = dict(data, history=[h for h in data["history"] if h["decided_at"] < entry["decided_at"]])
        got = set(solve(before, entry["person_id"], entry["role_id"], entry["decided_at"]))
        stated = set(filter(None, entry["risks"].split(";")))
        if got != stated:
            raise ValueError(f"{entry['decision_id']} states risks {stated} but the data gives {got}")


def generate(csv_dir=db.CSV_DIR, eval_file=db.EVAL_FILE, seed=42):
    data = build_rows(seed)
    check_truth(data)
    csv_dir.mkdir(parents=True, exist_ok=True)
    for name, table in data.items():
        with open(csv_dir / f"{name}.csv", "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(table[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(table)
    eval_file.parent.mkdir(parents=True, exist_ok=True)
    eval_file.write_text(json.dumps(eval_cases(data), indent=2) + "\n", encoding="utf-8", newline="\n")
    return data
