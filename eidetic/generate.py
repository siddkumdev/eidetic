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

SAP, WORKDAY, OKTA, SALESFORCE, KYRIBA = "SAP S/4HANA", "Workday", "Okta", "Salesforce", "Kyriba"

# Permission ids look like the real thing: SAP transaction codes, and scope-style names elsewhere.
PERMISSIONS = {
    "FK01": ("Create vendor", SAP), "F110": ("Run automatic payments", SAP),
    "ME21N": ("Create purchase order", SAP), "ME28": ("Release purchase order", SAP),
    "MIGO": ("Post goods receipt", SAP), "MRBR": ("Release blocked invoices", SAP),
    "FB50": ("Post G/L journal entry", SAP), "FBV0": ("Post parked journal", SAP),
    "MIRO": ("Enter supplier invoice", SAP), "FBL3N": ("Display G/L line items", SAP),
    "FS10N": ("Display G/L balances", SAP), "MI07": ("Post inventory differences", SAP),
    "wd.comp.edit": ("Edit worker pay", WORKDAY), "wd.payroll.complete": ("Complete payroll run", WORKDAY),
    "wd.payroll.view": ("View payroll results", WORKDAY),
    "okta.groups.manage": ("Manage group membership", OKTA), "okta.users.reset": ("Reset passwords", OKTA),
    "okta.users.read": ("View the directory", OKTA),
    "kyriba.pay.release": ("Release bank payments", KYRIBA),
    "sf.account.edit": ("Edit customer accounts", SALESFORCE), "sf.order.create": ("Create sales orders", SALESFORCE),
    "sf.discount.approve": ("Approve quote discounts", SALESFORCE),
}

# role id: (name, system, permissions, owner name)
ROLES = {
    "VENDOR-ADMIN": ("Vendor Admin", SAP, ["FK01", "FBL3N"], "Dana Whitfield"),
    "PAY-APPROVER": ("Payment Approver", SAP, ["F110", "FBL3N"], "Dana Whitfield"),
    "BUYER": ("Buyer", SAP, ["ME21N", "FS10N"], "Marcus Bell"),
    "PO-APPROVER": ("Purchase Order Approver", SAP, ["ME28", "FS10N"], "Marcus Bell"),
    "GOODS-RECEIVER": ("Goods Receiver", SAP, ["MIGO", "MI07"], "Marcus Bell"),
    "INVOICE-APPROVER": ("Invoice Approver", SAP, ["MRBR", "FBL3N"], "Dana Whitfield"),
    "AP-CLERK": ("AP Clerk", SAP, ["MIRO", "FBL3N"], "Dana Whitfield"),
    "ACCOUNTANT": ("Accountant", SAP, ["FB50", "FBL3N"], "Dana Whitfield"),
    "CONTROLLER": ("Journal Approver", SAP, ["FBV0", "FS10N"], "Dana Whitfield"),
    "PAYROLL-ADMIN": ("Payroll Admin", WORKDAY, ["wd.comp.edit", "wd.payroll.view"], "Helen Okafor"),
    "PAYROLL-APPROVER": ("Payroll Approver", WORKDAY, ["wd.payroll.complete", "wd.payroll.view"], "Helen Okafor"),
    "IT-ADMIN": ("IT Admin", OKTA, ["okta.groups.manage", "okta.users.reset"], "Tomas Lind"),
    "TREASURY": ("Treasury Operator", KYRIBA, ["kyriba.pay.release", "FBL3N"], "Dana Whitfield"),
    "HELPDESK": ("Helpdesk Agent", OKTA, ["okta.users.reset", "okta.users.read"], "Tomas Lind"),
    "SALES-REP": ("Sales Representative", SALESFORCE, ["sf.order.create", "sf.account.edit"], "Rosa Imani"),
    "SALES-MANAGER": ("Sales Manager", SALESFORCE, ["sf.discount.approve", "FS10N"], "Rosa Imani"),
    "EMPLOYEE": ("Employee", OKTA, ["okta.users.read"], "Tomas Lind"),
    "AP-SUPERUSER": ("AP Superuser", SAP, ["FK01", "F110"], "Dana Whitfield"),
}

# Examples of separation of duties, not a standard.
RISKS = [
    ("RISK-01", "Fake supplier", "One person could create a supplier and pay it", "high", "FK01", "F110"),
    ("RISK-02", "Self-approved purchase", "One person could order and approve the same purchase", "medium", "ME21N", "ME28"),
    ("RISK-03", "Phantom delivery", "One person could confirm goods that never came and approve the bill", "high", "MIGO", "MRBR"),
    ("RISK-04", "Hidden journal", "One person could change the books and approve the change", "high", "FB50", "FBV0"),
    ("RISK-05", "Ghost employee", "One person could add a fake employee and approve their pay", "high", "wd.comp.edit", "wd.payroll.complete"),
    ("RISK-06", "Self-granted access", "One person could give themselves bank rights and release money", "high", "okta.groups.manage", "kyriba.pay.release"),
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

TITLES = {
    "Accounts Payable": ["Accounts Payable Specialist", "AP Analyst", "Senior AP Specialist"],
    "General Accounting": ["Staff Accountant", "Senior Accountant", "GL Accountant"],
    "Treasury": ["Treasury Analyst", "Cash Manager"],
    "Procurement": ["Purchasing Specialist", "Procurement Analyst", "Category Manager"],
    "Warehouse": ["Warehouse Associate", "Inventory Controller", "Shift Supervisor"],
    "Logistics": ["Logistics Coordinator", "Transport Planner"],
    "Sales": ["Account Executive", "Sales Development Rep", "Key Account Manager"],
    "Customer Service": ["Customer Service Advisor", "Returns Coordinator"],
    "People": ["HR Generalist", "Payroll Specialist", "Recruiter"],
    "IT": ["Service Desk Analyst", "Systems Engineer", "IT Support Technician"],
}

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

# Requests waiting for a decision: (ticket, person, role, requested on, justification). Shown by the browser view.
INBOX = [
    ("AR-2051", "Priya Nair", "PAY-APPROVER", "2026-12-08", "Covering the payment run while Omar Reyes is on leave, 14 to 28 December."),
    ("AR-2050", "Olga Petrov", "CONTROLLER", "2026-12-08", "Year-end close: I need to approve journals for the Month End team."),
    ("AR-2049", "Quinn Parker", "AP-SUPERUSER", "2026-12-07", "Supplier clean-up project needs full AP access for two weeks."),
    ("AR-2048", "Nikhil Das", "PAY-APPROVER", "2026-12-07", "Backup approver for urgent supplier payments."),
    ("AR-2047", "Marcus Bell", "BUYER", "2026-12-06", "Raise emergency orders myself during the carrier strike."),
    ("AR-2046", "Elif Kaya", "BUYER", "2026-12-06", "Order product samples for Key Accounts customers."),
    ("AR-2045", "Chidi Eze", "PAYROLL-APPROVER", "2026-12-05", "Payroll Office is short-staffed over December."),
    ("AR-2044", "Dmitri Volkov", "IT-ADMIN", "2026-12-04", "Manage Okta groups for the returns kiosk rollout."),
    ("AR-2043", "Pedro Alves", "PO-APPROVER", "2026-12-03", "Approve dispatch purchase orders at weekends."),
    ("AR-2042", "Sven Aalto", "IT-ADMIN", "2026-12-02", "Set up Okta access for the cash collection pilot."),
    ("AR-2041", "Kavya Rao", "PAY-APPROVER", "2026-12-02", "Joining the payments rota from January."),
    ("AR-2040", "Umar Sheikh", "SALES-REP", "2026-12-01", "Moving from Support to North Sales on 1 January."),
]

# who decides when the requester owns the role: nobody approves their own request
COVER = {"Dana Whitfield": "Helen Okafor", "Marcus Bell": "Dana Whitfield"}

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

# Invented suppliers. The last one is the planted fake supplier (see FRAUD).
VENDORS = ("Alder Packaging Co|Bramble Pallet Works|Cinder Road Haulage|Dunmore Office Supply|Eastfield Cleaning Group|"
           "Fallow Print & Label|Granite Forklift Hire|Hollin Cold Storage|Ironbark Fasteners|Juniper Facilities|"
           "Kettle Bay Freight|Lantern Signage|Marlow Shrink Wrap|Northcote Electrical|Oakhurst Uniforms|"
           "Pebble Lane Couriers|Quarry Hill Plastics|Redwick Timber|Saltmarsh Fuel Cards|Thornbury IT Services|"
           "Upland Security Patrols|Vale Street Catering|Willowmere Water|Yarrow Waste Services").split("|")
# (person, supplier, created, [(paid on, amount)]): Lena Fischer held both halves of RISK-01 through DEC-0001,
# whose condition was a second approver on payments over 5000. Every payment stays just under it.
FRAUD = ("Lena Fischer", "Brightwater Freight Services", "2026-03-12",
         [("2026-03-17", 4850), ("2026-03-24", 4920), ("2026-03-24", 4780),
          ("2026-03-31", 4960), ("2026-04-07", 4875), ("2026-04-07", 4990)])
# Who runs the weekly payment run (F110): the standing Payment Approver, or whoever an approved decision put in cover.
PAYERS = [("2026-03-10", "2026-04-10", "Lena Fischer"), ("2026-09-14", "2026-10-14", "Omar Reyes")]
PAYER = "Arjun Mehta"

FIRST = ("Aisha Alex Amara Anika Bruno Carmen Daniel Deepa Elena Emeka Fatima Felix Gita Hana Ibrahim Isla "
         "Jamal Julia Karim Leila Lucas Maya Mateo Nadia Noah Pooja Rafael Sara Theo Yusuf Zara Anton").split()
LAST = ("Adeyemi Baker Bianchi Chen Costa Dubois Evans Farah Garcia Gupta Hansen Ito Jovanovic Khan Kim "
        "Larsen Mbeki Moreno Nasser Olsen Park Patel Quiroga Rossi Silva Singh Tanaka Usman Vargas Walsh").split()


def build_rows(seed=42, headcount=HEADCOUNT):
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
    title = lambda team, n: TITLES[leaf_dept[team]][n % len(TITLES[leaf_dept[team]])]
    placed += [(case[2], title(case[3][0], n), case[3]) for n, case in enumerate(SCENARIOS)]
    taken = {name for name, _, _ in placed}
    pool = [f"{a} {b}" for a in FIRST for b in LAST if f"{a} {b}" not in taken]
    for n in range(2, 2 + headcount // max(1, len(pool))):  # benchmark sizes need more names: "Aisha Adeyemi 2", ...
        pool += [f"{a} {b} {n}" for a in FIRST for b in LAST]
    leaves = list(leaf_dept)
    for index, name in enumerate(rng.sample(pool, headcount - len(placed))):
        leaf = leaves[index % len(leaves)]
        placed.append((name, title(leaf, index // len(leaves)), [leaf]))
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
        "conditions": conditions, "expires": expires,
        "approver_id": person_id[ROLES[role][3] if ROLES[role][3] != who else COVER[who]],
        "risks": ";".join(risks), "cites": ";".join(f"DEC-{c:04d}" for c in cites),
    } for n, who, role, at, outcome, reason, conditions, expires, risks, cites in HISTORY]

    # Suppliers are created by Accounts Payable staff (who hold FK01 through their department).
    ap = {team_id[t] for t in TREE["Finance"]["Accounts Payable"]}
    clerks = sorted({m["person_id"] for m in memberships if m["team_id"] in ap} - {person_id[n] for n in reserved})
    created = sorted(f"2026-{rng.randint(2, 10):02d}-{rng.randint(1, 28):02d}" for _ in VENDORS)
    created[0] = START
    vendors = [{"id": f"V-{n:03d}", "name": name, "created_by": rng.choice(clerks), "created_at": at}
               for n, (name, at) in enumerate(zip(VENDORS, created), 1)]
    who, fake, fake_at, fake_paid = FRAUD
    vendors.append({"id": f"V-{len(vendors) + 1:03d}", "name": fake, "created_by": person_id[who], "created_at": fake_at})

    payments, day = [], date.fromisoformat("2026-02-03")  # a Tuesday: the run is weekly
    extra = {}
    for at, amount in fake_paid:
        extra.setdefault(at, []).append(amount)
    while day <= date.fromisoformat(AS_OF):
        at = day.isoformat()
        payer = next((p for start, end, p in PAYERS if start <= at <= end), PAYER)
        ready = [v for v in vendors[:-1] if v["created_at"] < at]
        paid = [(rng.choice(ready)["id"], rng.randint(9, 460) * 100) for _ in range(rng.randint(3, 6))]
        paid += [(vendors[-1]["id"], amount) for amount in extra.get(at, [])]
        payments += [{"id": f"PAY-{len(payments) + n:04d}", "vendor_id": v, "amount": amount, "paid_at": at,
                      "run_by": person_id[payer]} for n, (v, amount) in enumerate(paid, 1)]
        day = day.fromordinal(day.toordinal() + 7)

    return {
        "vendors": vendors,
        "payments": payments,
        "teams": teams,
        "people": people,
        "memberships": memberships,
        "permissions": [{"id": p, "name": name, "system": system} for p, (name, system) in PERMISSIONS.items()],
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


def conflicts(data, as_of):
    """Plain-Python scan: {(person id, risk id)} for everyone who holds both halves on as_of."""
    permissions = role_permissions(data)
    out = set()
    for person in data["people"]:
        held = set().union(*(permissions[role] for _, role in holdings(data, person["id"], as_of)))
        out |= {(person["id"], k["id"]) for k in data["risks"] if {k["perm_a"], k["perm_b"]} <= held}
    return out


def self_paid(data):
    """Plain-Python: payments run by the same person who created the supplier."""
    made = {v["id"]: v["created_by"] for v in data["vendors"]}
    return {p["id"] for p in data["payments"] if made[p["vendor_id"]] == p["run_by"]}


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
    fake = data["vendors"][-1]["id"]
    planted = {p["id"] for p in data["payments"] if p["vendor_id"] == fake}
    if self_paid(data) != planted or len(planted) != len(FRAUD[3]):
        raise ValueError(f"self-paid payments {sorted(self_paid(data))} are not the planted {sorted(planted)}")
    for p in data["payments"]:  # the planted payer really held both halves every time
        if p["id"] in planted and (p["run_by"], "RISK-01") not in conflicts(data, p["paid_at"]):
            raise ValueError(f"{p['id']}: the payer did not hold both halves of RISK-01 that day")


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
