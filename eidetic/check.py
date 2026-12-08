"""What would this role combine with, and how was that decided before? Reads only."""
import difflib

from . import db, queries


class BadInput(Exception):
    pass


def find(conn, kind, text):
    """One person or role by id or exact name (any case)."""
    matches = db.rows(conn, queries.Q6_PERSON if kind == "person" else queries.Q6_ROLE, {"text": text})
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise BadInput(f"'{text}' matches several {kind}s; use an id: {', '.join(m['id'] for m in matches)}")
    names = {r["name"].lower(): r["name"] for r in db.rows(conn, queries.ALL_NAMES[kind])}
    close = [names[n] for n in difflib.get_close_matches(text.lower(), names, n=3)]
    hint = f" Did you mean: {', '.join(close)}?" if close else ""
    raise BadInput(f"No {kind} '{text}'.{hint}")


def check(conn, person_text, role_text, as_of):
    person, role = find(conn, "person", person_text), find(conn, "role", role_text)
    ask = {"person": person["id"], "role": role["id"], "asOf": as_of}
    risks = {}

    def entry(row):
        return risks.setdefault(row["risk"], {
            "risk": row["risk"], "name": row["name"], "why": row["why"], "severity": row["severity"],
            "toxic_role": False, "already_exists": False, "would_gain": [], "routes": []})

    for row in db.rows(conn, queries.Q2_TOXIC_ROLE, {"role": role["id"]}):
        risk = entry(row)
        risk["toxic_role"] = True
        risk["would_gain"] = [row["perm_a"], row["perm_b"]]
    for row in db.rows(conn, queries.Q1_RISKS, ask):
        risk = entry(row)
        risk["already_exists"] = risk["already_exists"] or row["already_exists"]
        if row["would_gain"] not in risk["would_gain"]:
            risk["would_gain"].append(row["would_gain"])
        risk["routes"].append({
            "already_has": row["already_has"], "route": row["route"], "expires": row["existing_expires"],
            "decision": row["granted_by_decision"], "reason": row["existing_reason"],
            "conditions": row["existing_conditions"]})
    for risk in risks.values():
        risk["precedents"] = db.rows(conn, queries.Q4_PRECEDENTS,
                                     dict(ask, risk=risk["risk"], dept=person["dept"]))
        for past in risk["precedents"]:
            past["cites"].sort()  # collect() has no fixed order

    holds = db.rows(conn, queries.Q3_HOLDS_ROLE, ask)
    owner = db.rows(conn, queries.Q5_OWNER, {"role": role["id"]})
    return {
        "person": person, "role": role, "as_of": as_of,
        "owner": owner[0] if owner else None,
        "holds_role": {"route": holds[0]["route"], "expires": holds[0]["expires"]} if holds else None,
        "risks": [risks[key] for key in sorted(risks)],
    }


def render(result):
    person, role = result["person"], result["role"]
    out = [f"Request: {person['name']} ({person['id']}, {person['dept']}) asks for {role['name']} ({role['id']})",
           f"As of: {result['as_of']}    Role owner: {result['owner']['name'] if result['owner'] else 'none'}"]
    held = result["holds_role"]
    if held:
        until = f"until {held['expires']}" if held["expires"] else "with no expiry"
        out += ["", f"ALREADY HAS THIS ROLE, {until}", "  Route: " + " -> ".join(held["route"])]

    for risk in result["risks"]:
        out += ["", f"RISK  {risk['risk']} {risk['name']}  ({risk['severity']})", f"      {risk['why']}"]
        if risk["already_exists"]:
            out.append("      ALREADY EXISTS: this person holds both halves today")
        if risk["toxic_role"]:
            out.append(f"      The role gives both halves by itself: {' + '.join(risk['would_gain'])}")
        else:
            label = "Role also gives" if risk["already_exists"] else "Would gain"
            out.append(f"      {label}: {', '.join(risk['would_gain'])}")
        for route in risk["routes"]:
            out.append(f"      Already has: {route['already_has']}")
            out.append("      Route: " + " -> ".join(route["route"]))
            if route["decision"]:
                out.append(f"      Granted by {route['decision']}: {route['reason']} "
                           f"({route['conditions']}; until {route['expires']})")
        if len(risk["routes"]) > 1:
            out.append(f"      Reached by {len(risk['routes'])} routes: check every one before removing anything.")

        out += ["", f"PAST DECISIONS ON {risk['risk']}"]
        if not risk["precedents"]:
            out.append("  none recorded")
        for past in risk["precedents"]:
            tags = [text for flag, text in (("same_role", "same role"), ("same_team", "same team"),
                                            ("same_dept", "same department")) if past[flag]]
            links = ([f"cited {past['times_cited']}x"] if past["times_cited"] else []) + (
                [f"cites {', '.join(past['cites'])}"] if past["cites"] else [])
            out.append(f"  {past['decision']}  {past['outcome']}  {past['decided_at']}  {past['person']}, "
                       f"{past['role']}" + (f"  ({', '.join(tags)})" if tags else "")
                       + (f"  [{' | '.join(links)}]" if links else ""))
            out.append(f"      reason: {past['reason']}")
            if past["approver"]:
                out.append(f"      decided by: {past['approver']}")
            if past["conditions"]:
                out.append(f"      conditions: {past['conditions']}")
            if past["outcome"] == "approved":
                state = "still active until" if past["still_active"] else "expired on"
                out.append(f"      {state} {past['expires']}")

    count = len(result["risks"])
    out += ["", f"Result: {count} risk{'' if count == 1 else 's'} found."
            + (" A person must decide." if count else "")]
    return "\n".join(out)
