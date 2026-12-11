import argparse
import json
import sys
from datetime import date
from pathlib import Path

from . import db
from .build import build, reset
from .check import BadInput, check, cover, find, payment, rehearse, render, scan, search, taint
from .decide import decide
from .evaluate import report, run_claude
from .generate import AS_OF, generate


def iso_date(text):
    return date.fromisoformat(text).isoformat()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m eidetic")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("generate", help="write the invented company to data/csv")
    commands.add_parser("build", help="load data/csv into data/seed").add_argument("--force", action="store_true")
    commands.add_parser("reset", help="make data/work a fresh copy of the seed data")
    ask = commands.add_parser("check", help="what would this role combine with, and what was decided before?")
    ask.add_argument("person", help="name or id")
    ask.add_argument("role", help="name or id")
    ask.add_argument("--as-of", type=iso_date, default=AS_OF, help=f"YYYY-MM-DD (default {AS_OF}, the sample company's today)")
    ask.add_argument("--store", type=Path, help="graph folder (default data/work)")
    ask.add_argument("--json", action="store_true")
    ask.add_argument("--fail-on-risk", action="store_true", help="exit 1 if a risk is found")
    sweep = commands.add_parser("scan", help="who already holds both halves of a forbidden pair?")
    sweep.add_argument("--as-of", type=iso_date, default=AS_OF, help=f"YYYY-MM-DD (default {AS_OF}, the sample company's today)")
    sweep.add_argument("--store", type=Path, help="graph folder (default data/work)")
    paid = commands.add_parser("payment", help="who could have made this payment alone, on the day it went out?")
    paid.add_argument("payment", help="payment id, e.g. PAY-0043")
    paid.add_argument("--store", type=Path, help="graph folder (default data/work)")
    save = commands.add_parser("decide", help="save a person's decision on a request")
    save.add_argument("person", help="name or id")
    save.add_argument("role", help="name or id")
    save.add_argument("--outcome", required=True, choices=["approved", "denied"])
    save.add_argument("--reason", required=True)
    save.add_argument("--approver", required=True, help="name or id of the person deciding")
    save.add_argument("--expires", type=iso_date, help="YYYY-MM-DD, required to approve")
    save.add_argument("--conditions", help="required to approve a risky request")
    save.add_argument("--cites", default="", help="past decisions relied on, e.g. DEC-0002,DEC-0003")
    save.add_argument("--note")
    save.add_argument("--as-of", type=iso_date, default=AS_OF, help=f"YYYY-MM-DD (default {AS_OF}, the sample company's today)")
    save.add_argument("--store", type=Path, help="graph folder (default data/work)")
    safe = commands.add_parser("cover", help="who else in the division could take this role with no forbidden pair?")
    safe.add_argument("person", help="the person asking, name or id")
    safe.add_argument("role", help="name or id")
    safe.add_argument("--as-of", type=iso_date, default=AS_OF)
    safe.add_argument("--store", type=Path, help="graph folder (default data/work)")
    rehearse_ = commands.add_parser("whatif", help="try a change in a rolled-back transaction: who loses what, what risks remain")
    rehearse_.add_argument("person", help="the request's person, name or id")
    rehearse_.add_argument("role", help="the requested role, name or id")
    rehearse_.add_argument("--cut", action="append", default=[], metavar="KIND:A:B",
                           help="member:PERSON-OR-TEAM:TEAM, grant:HOLDER:ROLE or perm:ROLE:PERMISSION (ids); repeatable")
    rehearse_.add_argument("--grant", action="append", default=[], metavar="HOLDER:ROLE", help="give a role for 30 days; repeatable")
    rehearse_.add_argument("--as-of", type=iso_date, default=AS_OF)
    rehearse_.add_argument("--store", type=Path, help="graph folder (default data/work)")
    tainted = commands.add_parser("taint", help="approvals that ended in self-paid suppliers, and every decision citing them")
    tainted.add_argument("--as-of", type=iso_date, default=AS_OF)
    tainted.add_argument("--store", type=Path, help="graph folder (default data/work)")
    find_ = commands.add_parser("search", help="search past decisions' reasons and conditions (Relate full-text index)")
    find_.add_argument("text")
    find_.add_argument("--store", type=Path, help="graph folder (default data/work)")
    bench = commands.add_parser("benchmark", help="time Eidetic on generated companies of 300 to 10,000 people; writes eval/FRONTIER.md")
    bench.add_argument("--sizes", default="300,1000,2500,5000,10000", help="comma-separated headcounts")
    vault = commands.add_parser("vault", help="export the graph as a Markdown vault (one note per node, [[links]]) with relate clone")
    vault.add_argument("folder", type=Path)
    vault.add_argument("--store", type=Path, help="graph folder (default data/work)")
    sealed = commands.add_parser("verify", help="check every decision's seal: was anything edited outside Eidetic?")
    sealed.add_argument("--store", type=Path, help="graph folder (default data/work)")
    bring = commands.add_parser("import", help="check a folder of Eidetic CSVs and build it as another world")
    bring.add_argument("folder", type=Path)
    bring.add_argument("--world", required=True, help="a short name, like acme-iam")
    bring.add_argument("--title", help="how the world is shown (default: the name)")
    bring.add_argument("--as-of", type=iso_date, default=AS_OF, help="the world's 'today'")
    commands.add_parser("template", help="write an example org as CSVs, to start an import from").add_argument("folder", type=Path)
    commands.add_parser("aws", help="build the iam-vulnerable world from a checkout of BishopFox/iam-vulnerable").add_argument(
        "repo", type=Path)
    commands.add_parser("ui", help="open the one-screen view in your browser").add_argument(
        "--port", type=int, default=8457)
    commands.add_parser("site", help="write docs/demo: the browser view with Relate running in the tab")
    measure = commands.add_parser("eval", help="score the 24 test requests and write eval/RESULTS.md")
    measure.add_argument("--claude", choices=["files", "code"],
                         help="first ask Claude the requests not yet saved (needs Claude Code; uses your allowance)")
    measure.add_argument("--only", help="case ids, e.g. E10,E15")
    measure.add_argument("--hard", action="store_true", help="the 13 forensic and what-if questions; writes eval/HARD.md")
    args = parser.parse_args(argv)
    if db.WRONG_VERSION:
        print(db.WRONG_VERSION, file=sys.stderr)
        return 2

    if args.command == "generate":
        data = generate()
        print(f"Wrote {len(data['people'])} people, {len(data['teams'])} teams to {db.CSV_DIR}")
    elif args.command == "build":
        build(force=args.force)
        conn = db.connect(db.SEED, read_only=True)
        for row in db.rows(conn, "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY label"):
            print(f"  {row['label']:<11}{row['n']}")
        conn.close()
        print(f"Built {db.SEED}")
    elif args.command == "template":
        from .worlds import template
        args.folder.mkdir(parents=True, exist_ok=True)
        for name, text in template().items():
            (args.folder / f"{name}.csv").write_text(text, encoding="utf-8", newline="")
        print(f"Wrote an example org to {args.folder}. Edit it, then: python -m eidetic import {args.folder} --world my-org")
    elif args.command == "import":
        from .worlds import import_world
        try:
            home = import_world(args.folder, args.world, {"title": args.title or args.world, "as_of": args.as_of,
                                                          "invented": None, "source": f"Imported from {args.folder.name}", "inbox": []})
        except ValueError as error:
            print(error, file=sys.stderr)
            return 2
        print(f"Built {home}. Try: python -m eidetic scan --store {home / 'seed'} --as-of {args.as_of}")
    elif args.command == "aws":
        import tempfile
        from . import aws
        from .worlds import import_world, write_csv
        tables, meta = aws.extract(args.repo)
        with tempfile.TemporaryDirectory() as tmp:
            for name, rows in tables.items():
                write_csv(Path(tmp), name, rows)
            home = import_world(Path(tmp), "iam-vulnerable", dict(meta, inbox=[]))
        conn = db.connect(home / "seed", read_only=True)
        meta["inbox"] = aws.inbox(conn, meta["as_of"])
        conn.close()
        (home / "world.json").write_text(json.dumps(dict(meta, name="iam-vulnerable"), indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"Built {home}: {meta['counts']}, {len(meta['inbox'])} hypothetical requests")
    elif args.command == "ui":
        from .web import serve
        serve(args.port)
    elif args.command == "site":
        from .site import build_site
        print(f"Wrote {build_site()}")
    elif args.command == "eval":
        if args.hard:
            from . import hard
            if args.claude:
                hard.run_claude(args.claude, args.only and args.only.split(","))
            hard.report()
            return 0
        if args.claude:
            run_claude(args.claude, args.only and args.only.split(","))
        report()
    elif args.command == "benchmark":
        from .benchmark import main as bench_main
        try:
            sizes = [int(x) for x in args.sizes.split(",")]
        except ValueError:
            print("--sizes takes whole numbers, like 300,1000", file=sys.stderr)
            return 2
        if any(n < 300 for n in sizes):
            print("--sizes: each company needs at least 300 people (the planted cases)", file=sys.stderr)
            return 2
        print(f"Wrote {bench_main(sizes)}")
    elif args.command == "vault":
        import shutil
        import subprocess
        store = args.store or db.WORK
        if not args.store and not store.exists():
            reset()
        relate_cli = shutil.which("relate")
        if not relate_cli:
            print("eidetic vault needs the relate program (pip does not include it): install it from https://relatedb.ai", file=sys.stderr)
            return 2
        if args.folder.exists() and any(args.folder.iterdir()):
            print(f"{args.folder} is not empty; pick a new folder", file=sys.stderr)
            return 2
        if args.folder.exists():
            args.folder.rmdir()  # relate clone makes the folder itself
        import tempfile
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:  # a copy without the search vectors: 256 numbers per note
            copy = Path(tmp, "copy")
            run = subprocess.run([relate_cli, "clone", str(store), str(copy)], capture_output=True, text=True)
            if run.returncode:
                print(f"relate clone failed: {(run.stderr or run.stdout).strip()[-400:]}", file=sys.stderr)
                return 2
            conn = db.connect(copy)
            try:
                conn.execute("MATCH (d:Decision) REMOVE d.embedding")
                conn.flush()
            finally:
                conn.close()
            run = subprocess.run([relate_cli, "clone", str(copy), str(args.folder), "--to-snapshot-format", "markdown"], capture_output=True, text=True)
        if run.returncode:
            print(f"relate clone failed: {(run.stderr or run.stdout).strip()[-400:]}", file=sys.stderr)
            return 2
        notes = sorted(args.folder.glob("*/*.md"))
        print(f"Wrote {len(notes)} notes to {args.folder} (open it in Obsidian; links look like [[Person/Dana Whitfield]])")
    elif args.command == "reset":
        print(f"{db.WORK}: {reset()}")
    else:
        store = args.store or db.WORK
        if not args.store and not store.exists():
            reset()
        if not store.exists():
            print(f"No graph at {store}", file=sys.stderr)
            return 2
        # before connecting: even opening the committed store for writing would change its files
        if args.command == "decide" and db.SEED.exists() and store.samefile(db.SEED):
            print("data/seed is the committed copy; save decisions to data/work (leave --store out).",
                  file=sys.stderr)
            return 2
        conn = db.connect(store, read_only=args.command != "decide")
        try:
            if args.command == "payment":
                pay = payment(conn, args.payment)
                print(f"{pay['id']}: {pay['amount']:,} to {pay['vendor']} on {pay['paid_at']}, run by {pay['run_by']}; "
                      f"supplier created by {pay['created_by']} on {pay['vendor_created']}")
                print(f"{len(pay['could'])} could have created a supplier and paid it alone that day:")
                for hit in pay["could"]:
                    print(f"  {hit['person']['name']}")
                    for route in hit["routes"]:
                        by = f"  (granted by {route['decision']})" if route["decision"] else ""
                        print("    " + " -> ".join(route["route"]) + by)
                return 0
            if args.command == "scan":
                swept = scan(conn, args.as_of)
                for case in swept["used"]:
                    print(f"USED BOTH HALVES  {case['name']} created {case['vendor_name']} on {case['created_at']} and paid it "
                          f"{len(case['payments'])} times, {case['total']:,} in all")
                found = swept["conflicts"]
                for hit in found:
                    print(f"{hit['severity'].upper():<7}{hit['person']['name']} ({hit['person']['dept']}): {hit['risk']} {hit['name']}")
                    for route in hit["routes"]:
                        by = f"  (granted by {route['decision']})" if route["decision"] else ""
                        print("         " + " -> ".join(route["route"]) + by)
                print(f"{len(found)} people hold both halves of a forbidden pair on {args.as_of}.")
                return 0
            if args.command == "cover":
                found = cover(conn, args.person, args.role, args.as_of)
                print(f"Who could take {found['role']['name']} instead of {found['person']['name']} on {args.as_of}, "
                      f"with no forbidden pair (each proved by granting it in a rolled-back transaction):")
                for c in found["candidates"][:15]:
                    flag = f"  already holds {', '.join(c['proof']['existing'])}" if c["proof"]["existing"] else ""
                    print(f"  {c['name']:<20} {c['title']}, {', '.join(c['teams'])}{'  (same team)' if c['same_team'] else ''}{flag}")
                print(f"{len(found['candidates'])} in all.")
                return 0
            if args.command == "whatif":
                person, role = find(conn, "person", args.person), find(conn, "role", args.role)
                cuts = [tuple(c.split(":", 2)) for c in args.cut]
                grants = [tuple(g.split(":", 1)) for g in args.grant]
                if not cuts and not grants or any(len(c) != 3 for c in cuts) or any(len(g) != 2 for g in grants):
                    raise BadInput("Give at least one --cut KIND:A:B or --grant HOLDER:ROLE")
                run = rehearse(conn, {"person": person["id"], "role": role["id"], "asOf": args.as_of}, cuts, grants)
                print(f"Rolled back after {run['ms']} ms. Nothing was saved.")
                print(f"{person['name']} asking for {role['name']}: risks {', '.join(run['before']['risks']) or 'none'} "
                      f"-> {', '.join(run['after']['risks']) or 'none'}")
                print(f"People holding a forbidden pair: {run['before']['conflicts']} -> {run['after']['conflicts']}")
                for label, rows in (("loses", run["lost"]), ("gains", run["gained"])):
                    for r in rows:
                        print(f"  {r['name']} {label} {', '.join(r['roles'] + r['perms'])}")
                return 0
            if args.command == "verify":
                from .seal import verify
                found = verify(conn)
                print(f"{found['decisions']} decisions; chain head {found['head']}")
                if not found["ok"]:
                    print(f"Seal broken at {found['broken']}: it, or one before it, was changed outside Eidetic", file=sys.stderr)
                    return 1
                print("Every seal matches.")
                return 0
            if args.command == "taint":
                for t in taint(conn, args.as_of):
                    print(f"{t['source']}: {t['name']} then paid {t['vendor']}, a supplier {t['name']} created, "
                          f"{t['payments']} times, {t['total']:,} in all (largest {t['largest']:,})")
                    for chain in t["chains"]:
                        print("  relied on it: " + " -> ".join(chain))
                return 0
            if args.command == "search":
                found = search(conn, args.text)
                if not found:
                    print("No decision's reason or conditions mention that.")
                for r in found:
                    print(f"{r['decision']} {r['outcome']:<8} {r['decided_at']}  {r['person']}, {r['role']}: \"{r['reason']}\""
                          + (f"  (relies on {', '.join(r['relies_on'])})" if r["relies_on"] else ""))
                return 0
            if args.command == "check":
                result = check(conn, args.person, args.role, args.as_of)
            else:
                result = decide(conn, args.person, args.role, outcome=args.outcome, reason=args.reason,
                                approver_text=args.approver, as_of=args.as_of, expires=args.expires,
                                conditions=args.conditions, cites=args.cites.split(","), note=args.note)
        except BadInput as error:
            print(error, file=sys.stderr)
            return 2
        finally:
            conn.close()
        if args.command == "decide":
            until = f" until {result['expires']}" if result["expires"] else ""
            print(f"Saved {result['decision']} ({result['request']}): {result['person']['name']}, "
                  f"{result['role']['name']}: {result['outcome']}{until} by {result['approver']['name']}")
            print(f"Risks recorded: {', '.join(result['risks']) or 'none'}"
                  f"    Cites: {', '.join(result['cites']) or 'none'}")
            return 0
        print(json.dumps(result, indent=2) if args.json else render(result))
        return 1 if args.fail_on_risk and result["risks"] else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
