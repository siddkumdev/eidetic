"""The original plain-Python fix finder, kept as an independent answer key for the Relate what-if engine."""
from eidetic import db, queries


def reference_fixes(conn, risks, role, as_of):
    """For each risk, the single changes that would remove it, and who else each one takes access from."""
    routes, names = {}, {}
    for row in db.rows(conn, queries.ALL_ROUTES, {"asOf": as_of}):
        routes.setdefault(row["person"], []).append(row["ids"])
        names.update(zip(row["ids"], row["names"]))
    gives = {}
    for row in db.rows(conn, queries.ROLE_GRANTS):
        gives.setdefault(row["role"], set()).add(row["perm"])
    names.update({p["id"]: p["name"] for p in db.rows(conn, queries.ALL_NAMES_IDS)})
    roots = {r["id"] for r in db.rows(conn, queries.ROOT_TEAMS)}

    def losers(cut):  # people for whom every route to what is cut runs through the cut
        out = []
        for person, held in routes.items():
            reach = [ids for ids in held if cut["reaches"](ids)]
            if reach and all(cut["through"](ids) for ids in reach):
                out.append(person)
        return out

    def lose_text(lose, what, nobody):
        if not lose:
            return nobody
        return f"{len(lose)} {'person loses' if len(lose) == 1 else 'people lose'} {what}: {people(lose)}"

    def people(ids):
        shown = [names[i] for i in sorted(ids, key=lambda i: names[i])[:3]]
        more = len(ids) - len(shown)
        return ", ".join(shown) + (f" and {more} more" if more else "")

    for risk in risks:
        fixes = {}
        if risk["toxic_role"]:  # out of the requested role itself, only when it is risky by itself
            for perm in risk["would_gain"]:
                lose = losers({"reaches": lambda ids, p=perm: p in gives.get(ids[-1], ()),
                               "through": lambda ids: ids[-1] == role["id"]})
                fixes[("perm", role["id"], perm)] = {"cut": [role["name"], perm],
                    "change": f"Take {perm} out of the {role['name']} role", "count": len(lose),
                    "effect": lose_text(lose, perm, f"Nobody holds {role['name']} today, so no one's access changes")}
        for route in risk["routes"]:
            ids = route["ids"]  # person, teams..., role, permission
            person, holder, via, perm = ids[0], ids[-3], ids[-2], ids[-1]
            if len(ids) > 3:
                team = ids[1]
                mine = routes.get(person, [])
                # roles every one of whose routes runs through this team; company-wide roles come back with any team
                lost = sorted({x[-1] for x in mine if all(len(y) > 2 and y[1] == team for y in mine if y[-1] == x[-1])
                               and not any(y[-2] in roots for y in mine if y[-1] == x[-1])}, key=names.get)
                fixes.setdefault(("member", person, team), {"cut": [names[person], names[team]],
                    "change": f"Take {names[person]} out of {names[team]}", "count": 1,
                    "effect": f"Only {names[person]}, who loses every role that comes through {names[team]}: "
                              + ", ".join(names[r] for r in lost) if lost else
                              f"Only {names[person]}, and nothing is lost: every role also comes through another team"})
            lose = losers({"reaches": lambda ids, v=via: ids[-1] == v, "through": lambda ids, h=holder: ids[-2] == h})
            granted = f" (granted by {route['decision']})" if route["decision"] else ""
            fixes.setdefault(("grant", holder, via), {"cut": [names[holder], names[via]],
                "change": f"Take {names[via]} away from {names[holder]}{granted}", "count": len(lose),
                "effect": lose_text(lose, names[via], f"Nobody loses {names[via]}: everyone who has it this way also has it another way")})
            lose = losers({"reaches": lambda ids, p=perm: p in gives.get(ids[-1], ()),
                           "through": lambda ids, v=via: ids[-1] == v})
            fixes.setdefault(("perm", via, perm), {"cut": [names[via], perm],
                "change": f"Take {perm} out of the {names[via]} role", "count": len(lose),
                "effect": lose_text(lose, perm, f"Nobody loses {perm}: everyone who has it this way also has it another way")})
        for key, fix in fixes.items():  # a change removes the conflict only if every route runs through it
            fix["removes"] = (risk["toxic_role"] or all(crosses(key, r["ids"]) for r in risk["routes"])
                              or (key[0] == "perm" and key[1] == role["id"] and risk["would_gain"] == [key[2]]))
        risk["fixes"] = sorted(fixes.values(), key=lambda f: (not f["removes"], f["count"]))


def crosses(key, ids):
    kind, a, b = key
    if kind == "member":
        return ids[0] == a and len(ids) > 3 and ids[1] == b
    if kind == "grant":
        return ids[-3] == a and ids[-2] == b
    return ids[-2] == a and ids[-1] == b


