import argparse

from . import db
from .build import build, reset
from .generate import generate


def main():
    parser = argparse.ArgumentParser(prog="python -m accessrecall")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("generate", help="write the invented company to data/csv")
    commands.add_parser("build", help="load data/csv into data/seed").add_argument("--force", action="store_true")
    commands.add_parser("reset", help="make data/work a fresh copy of the seed data")
    args = parser.parse_args()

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
    else:
        print(f"{db.WORK}: {reset()}")


if __name__ == "__main__":
    main()
