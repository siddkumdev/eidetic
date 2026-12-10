import argparse
import json
import sys
from datetime import date
from pathlib import Path

from . import db
from .build import build, reset
from .check import BadInput, check, payment, render, scan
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
    commands.add_parser("ui", help="open the one-screen view in your browser").add_argument(
        "--port", type=int, default=8457)
    commands.add_parser("site", help="write docs/demo: the browser view with Relate running in the tab")
    measure = commands.add_parser("eval", help="score the 24 test requests and write eval/RESULTS.md")
    measure.add_argument("--claude", choices=["files", "code"],
                         help="first ask Claude the requests not yet saved (needs Claude Code; uses your allowance)")
    measure.add_argument("--only", help="case ids, e.g. E10,E15")
    args = parser.parse_args(argv)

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
    elif args.command == "ui":
        from .web import serve
        serve(args.port)
    elif args.command == "site":
        from .site import build_site
        print(f"Wrote {build_site()}")
    elif args.command == "eval":
        if args.claude:
            run_claude(args.claude, args.only and args.only.split(","))
        report()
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
