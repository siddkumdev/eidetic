"""Turn BishopFox/iam-vulnerable (MIT) into an Eidetic world: real, public IAM users, groups and policies.

Reads only modules/free-resources/privesc-paths/*.tf: users, groups, group memberships, customer-managed policies and
their attachments to users and groups. What it leaves out, said plainly in world.json:
- IAM roles as principals (their trust policies name the deploying account, not these users);
- resource and condition constraints (Eidetic works at the level of actions);
- escalations that need a single permission (iam:CreatePolicyVersion and the like): Eidetic's rules are pairs.
The forbidden pairs are two-permission escalations from Rhino Security Labs' public list, which iam-vulnerable follows.
"""
import fnmatch
import re
from pathlib import Path

SOURCE = "https://github.com/BishopFox/iam-vulnerable"
# (id, name, why, permission a, permission b)
PAIRS = [
    ("ESC-01", "EC2 with a passed role", "Launch an instance that runs as a more privileged role", "iam:PassRole", "ec2:RunInstances"),
    ("ESC-02", "Lambda with a passed role", "Create a function that runs as a more privileged role", "iam:PassRole", "lambda:CreateFunction"),
    ("ESC-03", "Glue endpoint with a passed role", "Create a dev endpoint that runs as a more privileged role", "iam:PassRole", "glue:CreateDevEndpoint"),
    ("ESC-04", "CloudFormation with a passed role", "Create a stack that acts as a more privileged role", "iam:PassRole", "cloudformation:CreateStack"),
    ("ESC-05", "Data Pipeline with a passed role", "Create a pipeline that runs as a more privileged role", "iam:PassRole", "datapipeline:CreatePipeline"),
    ("ESC-06", "CodeBuild with a passed role", "Create a build project that runs as a more privileged role", "iam:PassRole", "codebuild:CreateProject"),
    ("ESC-07", "SageMaker notebook with a passed role", "Create a notebook that runs as a more privileged role", "iam:PassRole", "sagemaker:CreateNotebookInstance"),
    ("ESC-08", "SageMaker training with a passed role", "Start a training job that runs as a more privileged role", "iam:PassRole", "sagemaker:CreateTrainingJob"),
    ("ESC-09", "SageMaker processing with a passed role", "Start a processing job that runs as a more privileged role", "iam:PassRole", "sagemaker:CreateProcessingJob"),
    ("ESC-10", "Rewrite a role's trust, then assume it", "Let yourself assume any role, then become it", "iam:UpdateAssumeRolePolicy", "sts:AssumeRole"),
    ("ESC-11", "Rewrite and run an existing Lambda", "Replace a privileged function's code, then run it", "lambda:UpdateFunctionCode", "lambda:InvokeFunction"),
]


def blocks(text, kind):
    """Each `resource "<kind>" "<name>" { ... }` as (name, body), braces matched."""
    for m in re.finditer(r'resource\s+"%s"\s+"([^"]+)"\s*\{' % re.escape(kind), text):
        depth, i = 1, m.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        yield m.group(1), text[m.end():i - 1]


def actions(body):
    """Every Allow action in a policy body (iam-vulnerable's privesc paths use only Allow, on Resource "*")."""
    out = []
    for m in re.finditer(r'"?Action"?\s*[=:]\s*(\[[^\]]*\]|"[^"]*")', body):
        out += re.findall(r'"([^"]+)"', m.group(1))
    return out


def extract(repo, as_of="2025-09-11"):
    """Eidetic tables plus world.json fields. as_of: the date of the repo's last commit, used as every grant's start
    (the Terraform has no dates)."""
    text = "\n".join(p.read_text(encoding="utf-8") for p in sorted(Path(repo, "modules/free-resources/privesc-paths").glob("*.tf")))
    assert not re.search(r"\bDeny\b|NotAction", text), "a Deny or NotAction would need real policy evaluation"
    users = [n for n, _ in blocks(text, "aws_iam_user")]
    groups = [n for n, _ in blocks(text, "aws_iam_group")]
    policies = {n: actions(b) for n, b in blocks(text, "aws_iam_policy")}
    ref = lambda body, kind, attr: re.search(r'%s\s*=\s*aws_%s\.([^.\s]+)\.' % (attr, kind), body).group(1)
    in_group = {}
    for _, b in blocks(text, "aws_iam_group_membership"):
        for u in re.findall(r"aws_iam_user\.([^.\s]+)\.name", b):
            in_group.setdefault(u, []).append(ref(b, "iam_group", "group"))
    grants = [(f"U:{ref(b, 'iam_user', 'user')}", ref(b, "iam_policy", "policy_arn")) for _, b in blocks(text, "aws_iam_user_policy_attachment")]
    grants += [(f"G:{ref(b, 'iam_group', 'group')}", ref(b, "iam_policy", "policy_arn")) for _, b in blocks(text, "aws_iam_group_policy_attachment")]

    # Permissions: every concrete action named, plus both halves of every pair; a wildcard expands to the ones it covers.
    concrete = sorted({a for acts in policies.values() for a in acts if "*" not in a} | {p for *_, a, b in PAIRS for p in (a, b)})
    expand = lambda a: [c for c in concrete if fnmatch.fnmatchcase(c.lower(), a.lower())]
    grants_by_policy = {p: sorted({c for a in acts for c in expand(a)}) for p, acts in policies.items()}

    tables = {
        "people": [{"id": f"U:{u}", "name": u, "title": "IAM user", "dept": "iam-vulnerable"} for u in users],
        "teams": [{"id": "ACCOUNT", "name": "AWS account (iam-vulnerable)", "level": 0}]
                 + [{"id": f"G:{g}", "name": g, "level": 1, "parent_id": "ACCOUNT"} for g in groups],
        "memberships": [{"person_id": f"U:{u}", "team_id": f"G:{g}"} for u in users for g in in_group.get(u, [])]
                       + [{"person_id": f"U:{u}", "team_id": "ACCOUNT"} for u in users if u not in in_group],
        "permissions": [{"id": c, "name": c.split(":", 1)[1], "system": c.split(":", 1)[0]} for c in concrete],
        "roles": [{"id": f"POL:{p}", "name": p, "system": "AWS IAM policy"} for p in policies],
        "role_permissions": [{"role_id": f"POL:{p}", "permission_id": c} for p, cs in grants_by_policy.items() for c in cs],
        "grants": [{"holder_id": h, "role_id": f"POL:{p}", "since": as_of} for h, p in grants],
        "risks": [{"id": i, "name": n, "why": w, "severity": "high", "perm_a": a, "perm_b": b} for i, n, w, a, b in PAIRS],
    }
    meta = {"title": "iam-vulnerable (AWS IAM)", "as_of": as_of, "invented": False,
            "source": f"{SOURCE} (MIT licence, Bishop Fox). Users, groups and policies from modules/free-resources/privesc-paths.",
            "rules": "Two-permission escalations from Rhino Security Labs' public list of AWS IAM privilege-escalation methods.",
            "limits": "Actions only: resource and condition constraints are ignored. IAM roles as principals, and "
                      "single-permission escalations, are left out. Methods that need three permissions (pass a role, "
                      "create, then invoke) are cut down to their first two, so a pair can flag a user the full method "
                      "would not. The Terraform has no dates: every grant is dated to the repo's last commit "
                      "(2025-09-11). The inbox requests are hypothetical.",
            "counts": {"users": len(users), "groups": len(groups), "policies": len(policies)}}
    return tables, meta


def inbox(conn, as_of, size=8):
    """Hypothetical requests for the inbox, chosen from what the queries find: some create a risk through what the
    user already holds, some ask for a policy that is risky by itself, some are clear."""
    from . import db, queries
    users = [r["id"] for r in db.rows(conn, "MATCH (p:Person) RETURN p.id AS id ORDER BY id")]
    held = {r["person"]: set(r["roles"]) for r in db.rows(conn, queries.HOLDS, {"asOf": as_of})}
    policies = [r["id"] for r in db.rows(conn, "MATCH (r:Role) RETURN r.id AS id ORDER BY id")]
    toxic = {r["role"] for r in db.rows(conn, "MATCH (r:Role)-[:GRANTS]->(a)-[:PART_OF]->(k)<-[:PART_OF]-(b)<-[:GRANTS]-(r) "
                                              "WHERE a <> b RETURN DISTINCT r.id AS role")}
    kinds = {"route": [], "toxic": [], "clear": []}
    for u in users:
        mine = held.get(u, set())
        already = {r["risk"] for r in db.rows(conn, queries.SCAN_ONE, {"person": u, "asOf": as_of})}
        for p in policies:
            if p in mine or p.endswith("high-priv-policy"):  # Action "*": risky for everyone, says nothing
                continue
            found = set(db.rows(conn, queries.RISK_IDS, {"person": u, "role": p, "asOf": as_of})[0]["risks"]) - already
            if not found and already:
                continue  # only clear requests from people with no escalation yet
            kind = "clear" if not found else "toxic" if p in toxic else "route"
            kinds[kind].append((u, p))
    picked, used = [], set()
    for kind, n in (("route", 4), ("toxic", 2), ("clear", 2)):
        for u, p in kinds[kind]:
            if len([x for x in picked if x[2] == kind]) >= n:
                break
            if u not in used:
                picked.append((u, p, kind))
                used.add(u)
    grants = {r["role"]: r["perms"] for r in db.rows(conn, "MATCH (r:Role)-[:GRANTS]->(p) RETURN r.id AS role, collect(p.id) AS perms")}
    why = {"route": "Hypothetical request; with what the user already holds, it would complete an escalation pair.",
           "toxic": "Hypothetical request; the policy holds both halves of an escalation pair by itself.",
           "clear": "Hypothetical request; it completes no escalation pair for this user."}
    return [[f"IAM-{100 + i}", u.split(":", 1)[1], p, as_of,
             f"{why[kind]} It grants: {', '.join(sorted(grants.get(p, [])))}."] for i, (u, p, kind) in enumerate(picked[:size])]
