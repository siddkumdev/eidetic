"""Relate connection helpers and project paths."""
import os
from pathlib import Path

# Both must be set before relate is imported or a store is created.
os.environ["RELATE_AGENT_MODE"] = "0"
os.environ["RELATE_SNAPSHOT_FORMAT"] = "json"  # data/seed/graph.json stays readable on GitHub

import relate  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CSV_DIR = ROOT / "data" / "csv"
SEED = ROOT / "data" / "seed"
WORK = ROOT / "data" / "work"
EVAL_FILE = ROOT / "eval" / "requests.json"


def connect(path, read_only=False):
    return relate.connect(str(path), read_only=read_only)


def rows(conn, query, params=None):
    cursor = conn.execute(query, params or {})
    return [dict(row) for row in cursor.fetchall()] if cursor.description else []
