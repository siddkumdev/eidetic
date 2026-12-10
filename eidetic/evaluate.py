"""Compare three ways of answering the same 24 requests.

graph: Eidetic's check command (the Relate query).
files: Claude reading the CSV files pasted into the prompt, with no tools.
code:  Claude with the CSV files in an otherwise empty folder, allowed to write and run Python.

The answer key is computed in plain Python from the generated rows, not from the graph query.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

from . import db
from .build import build
from .check import check
from .generate import AS_OF, build_rows, conflicts, holdings, role_permissions, self_paid
from .queries import SELF_PAID

EVAL_DIR = db.ROOT / "eval"
OUT = EVAL_DIR / "out"
PROMPT = EVAL_DIR / "prompt.md"
RESULTS = EVAL_DIR / "RESULTS.md"
MODEL = "claude-sonnet-5-5"
SIDES = {"graph": "Eidetic (graph query)", "files": "Claude reading the files",
         "code": "Claude with files and code"}


def cases():
    return json.loads(db.EVAL_FILE.read_text(encoding="utf-8"))


def answer_key(data, case):
    """{risk id: {"routes": set of name tuples, "past_decisions": set of ids}}"""
    names = {x["id"]: x["name"] for table in ("people", "teams", "roles") for x in data[table]}
    permissions = role_permissions(data)
    asked = case["role_id"]
    held = [(path, role) for path, role in holdings(data, case["person_id"], case["as_of"]) if role != asked]
    key = {}
    for risk in data["risks"]:
        pair = {risk["perm_a"], risk["perm_b"]}
        gained = permissions[asked] & pair
        routes = set()
        if len(gained) == 1:
            other = (pair - gained).pop()
            routes = {tuple(names[n] for n in path) + (names[role], other)
                      for path, role in held if other in permissions[role]}
        if len(gained) == 2 or routes:
            key[risk["id"]] = {"routes": routes, "past_decisions": {
                h["decision_id"] for h in data["history"]
                if risk["id"] in h["risks"].split(";") and h["decided_at"] <= case["as_of"]}}
    return key


def score(answer, key, data):
    """answer is {"risks": [...]} or None when the reply could not be read."""
    names = {x["id"].lower(): x["name"] for table in ("people", "teams", "roles", "permissions") for x in data[table]}

    def plain(step):  # accept an id or a name, or "FK01 Create vendor"
        step = str(step).strip()
        step = names.get(step.lower()) or names.get(step.split(" ")[0].lower()) or step
        return step.lower().replace("_", " ")

    try:
        given = {r["risk"]: {"routes": {tuple(map(plain, route)) for route in r.get("routes") or []},
                             "past_decisions": set(r.get("past_decisions") or [])}
                 for r in answer["risks"]}
    except (TypeError, KeyError, AttributeError):
        given = None
    right = given is not None and set(given) == set(key)
    return {
        "risks": right,
        "routes": right and all(given[r]["routes"] == {tuple(map(plain, x)) for x in key[r]["routes"]} for r in key),
        "past_decisions": right and all(given[r]["past_decisions"] == key[r]["past_decisions"] for r in key),
        "readable": given is not None,
        "false_alarm": bool(given) and not key,
    }


def graph_answers():
    """Run the real check on a freshly built store, so saved decisions of yours cannot change the result."""
    answers = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        build(Path(tmp, "store"))
        conn = db.connect(Path(tmp, "store"), read_only=True)
        try:
            for case in cases():
                started = time.perf_counter()
                found = check(conn, case["person_id"], case["role_id"], case["as_of"], fixes=False)
                seconds = time.perf_counter() - started
                answers[case["case"]] = {"seconds": round(seconds, 4), "answer": {"risks": [
                    {"risk": r["risk"], "routes": [] if r["toxic_role"] else [x["route"] for x in r["routes"]],
                     "past_decisions": [p["decision"] for p in r["precedents"]]} for r in found["risks"]]}}
        finally:
            conn.close()
    return answers


def read_reply(text):
    blocks = re.findall(r"```json\s*(.*?)```", text or "", re.S)
    try:
        return json.loads(blocks[-1])
    except (IndexError, json.JSONDecodeError):
        return None


def ask_claude(side, case, role_name, prompt=None):
    """One request in one fresh folder. The folder never holds the answer key or this package."""
    prompt = prompt or PROMPT.read_text(encoding="utf-8").format(role=role_name, **case)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as work:
        command = [shutil.which("claude"), "-p", "--model", MODEL, "--strict-mcp-config",
                   "--setting-sources", "project", "--disable-slash-commands",
                   "--output-format", "stream-json", "--verbose"]
        if side == "files":
            command += ["--tools", ""]
            for path in sorted(db.CSV_DIR.glob("*.csv")):
                prompt += f"\n\n### {path.name}\n\n```csv\n{path.read_text(encoding='utf-8')}```"
        else:
            for path in db.CSV_DIR.glob("*.csv"):
                shutil.copy(path, work)
            prompt += ("\n\nThe CSV files are in the current folder. You may write and run Python "
                       "(`python`, standard library) to work out the answer. Save a script in the current folder "
                       "with the Write tool and run it as `python name.py`; other shell commands may be blocked.")
            command += ["--tools", "Bash,PowerShell,Read,Write,Edit,Grep,Glob", "--max-turns", "30",
                        "--allowedTools", "Bash(python:*)", "PowerShell(python:*)", "Read", "Write", "Edit",
                        "Grep", "Glob"]
        env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
        env["PATH"] = os.path.dirname(sys.executable) + os.pathsep + env["PATH"]
        done = subprocess.run(command, input=prompt, cwd=Path(work).resolve(), env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=600)
        events = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
        result = next((e for e in events if e.get("type") == "result"), None)
        if result is None or result.get("subtype") == "success" and result.get("is_error"):
            why = result.get("result") if result else (done.stderr or done.stdout)[-800:]
            raise SystemExit(f"Stopped at {side} {case['case']}, nothing saved for it: {why}\n"
                             "Run the same command again later; saved cases are not repeated.")
        tools = [c for e in events if isinstance(e.get("message"), dict)
                 for c in e["message"].get("content") or [] if isinstance(c, dict) and c.get("type") == "tool_use"]
        inputs = json.dumps([c["input"] for c in tools]).lower()
        usage = result.get("usage") or {}
        record = {
            "model": MODEL, "date": date.today().isoformat(), "answer": read_reply(result.get("result")),
            "seconds": round(result.get("duration_ms", 0) / 1000, 1),
            "tokens_in": sum(usage.get(k, 0) for k in
                             ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
            "tokens_out": usage.get("output_tokens", 0), "list_price_usd": result.get("total_cost_usd"),
            "tool_calls": len(tools), "denied": len(result.get("permission_denials") or []),
            "ended": result.get("subtype"),
            # a run that went looking for the project or the key does not count
            "left_folder": any(word in inputs for word in ("accessrecall", "eidetic", "requests.json", "..\\\\", "../")),
        }
    trace = Path(tempfile.gettempdir(), "eidetic-eval", f"{side}-{case['case']}.jsonl")
    trace.parent.mkdir(exist_ok=True)
    trace.write_text(done.stdout, encoding="utf-8")  # full transcript stays on this machine
    return record


def run_claude(side, only=None):
    """Saves one file per case and skips cases already saved, so an interrupted run costs nothing twice."""
    data = build_rows()
    role_names = {r["id"]: r["name"] for r in data["roles"]}
    folder = OUT / side
    folder.mkdir(parents=True, exist_ok=True)
    for case in cases():
        target = folder / f"{case['case']}.json"
        if (only and case["case"] not in only) or target.exists():
            continue
        record = ask_claude(side, case, role_names[case["role_id"]])
        target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
        marks = score(record["answer"], answer_key(data, case), data)
        print(f"{side} {case['case']} {case['kind']}: risks={marks['risks']} routes={marks['routes']} "
              f"decisions={marks['past_decisions']} {record['seconds']}s tools={record['tool_calls']} "
              f"denied={record['denied']} left_folder={record['left_folder']}", flush=True)


def summarise(records, data):
    keys = {c["case"]: answer_key(data, c) for c in cases()}
    kinds = {c["case"]: c["kind"] for c in cases()}
    risky = [c for c in records if keys[c]]
    marks = {c: score(r["answer"], keys[c], data) for c, r in records.items()}
    expired = [c for c in records if kinds[c] == "expired"]
    mean = lambda field: sum(r.get(field) or 0 for r in records.values()) / len(records)
    return {
        "cases": len(records),
        "risks": f"{sum(m['risks'] for m in marks.values())}/{len(records)}",
        "routes": f"{sum(marks[c]['routes'] for c in risky)}/{len(risky)}",
        "decisions": f"{sum(marks[c]['past_decisions'] for c in risky)}/{len(risky)}",
        "expired": f"{sum(marks[c]['false_alarm'] for c in expired)}/{len(expired)}",
        "unreadable": sum(not m["readable"] for m in marks.values()),
        "seconds": mean("seconds"), "tokens": mean("tokens_in") + mean("tokens_out"),
        "price": mean("list_price_usd"),
        "missed": sorted(c for c in records if not (marks[c]["risks"] and (not keys[c] or marks[c]["routes"]
                                                                        and marks[c]["past_decisions"]))),
        "left_folder": sorted(c for c, r in records.items() if r.get("left_folder")),
        "denied": sum(r.get("denied") or 0 for r in records.values()),
    }


def whole_company(data):
    """Relate's scan against plain Python for all 300 people, on every payment-run date and today."""
    from .check import scan_rows
    days = sorted({p["paid_at"] for p in data["payments"]} | {AS_OF})
    conn = db.connect(db.SEED, read_only=True)
    try:
        differ, held = [], 0
        for day in days:
            python = conflicts(data, day)
            held += len(python)
            if {(r["person"], r["risk"]) for r in scan_rows(conn, day)} != python:
                differ.append(day)
        used = {p["id"] for case in db.rows(conn, SELF_PAID, {"asOf": AS_OF}) for p in case["payments"]}
    finally:
        conn.close()
    return {"days": len(days), "held": held, "differ": differ, "used": len(used), "used_agrees": used == self_paid(data)}


def report():
    data = build_rows()
    graph = graph_answers()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "graph.json").write_text(json.dumps(graph, indent=2) + "\n", encoding="utf-8", newline="\n")
    results = {"graph": summarise(graph, data)}
    stamps = set()
    for side in ("files", "code"):
        saved = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((OUT / side).glob("*.json"))}
        if saved:
            results[side] = summarise(saved, data)
            stamps |= {f"{r['model']} on {r['date']}" for r in saved.values()}

    rows = [("Requests answered", "cases"), ("Exactly the right risks", "risks"),
            ("Every route complete, none invented", "routes"), ("Right list of past decisions", "decisions"),
            ("False alarms on expired access", "expired"), ("Unreadable answers", "unreadable"),
            ("Average seconds", "seconds"), ("Average tokens", "tokens"), ("Average list price, USD", "price")]
    shown = {"seconds": lambda v: f"{v:.3f}" if v < 1 else f"{v:.0f}", "tokens": lambda v: f"{v:,.0f}",
             "price": lambda v: f"{v:.3f}"}
    lines = ["# Results", "",
             "Written by `python -m eidetic eval`. Claude runs: " + (", ".join(sorted(stamps)) or "none") + ".", "",
             "| | " + " | ".join(SIDES[s] for s in results) + " |", "|---|" + "---|" * len(results)]
    for label, field in rows:
        lines.append(f"| {label} | " + " | ".join(shown.get(field, str)(results[s][field]) for s in results) + " |")
    lines += [""]
    for side, r in results.items():
        lines.append(f"- {SIDES[side]}: cases not fully right: {', '.join(r['missed']) or 'none'}."
                     + (f" Blocked tool calls: {r['denied']}." if side == "code" else "")
                     + (f" Runs that looked outside their folder: {', '.join(r['left_folder'])}."
                        if r["left_folder"] else ""))
    whole = whole_company(data)
    lines += ["", "## Whole company, checked against plain Python", "",
              f"Relate's company-wide scan and a plain-Python reference that never touches the graph were run for all "
              f"{len(data['people'])} people on {whole['days']} dates (every weekly payment run and today). "
              + ("They agree on every date: " if not whole["differ"] else f"They differ on {', '.join(whole['differ'])}: ")
              + f"{whole['held']} person-days of holding both halves of a forbidden pair. Payments released by the "
              f"person who created the supplier: {whole['used']}, "
              + ("the same set both ways." if whole["used_agrees"] else "NOT the same set both ways.")]
    lines += ["", "## Read before quoting these numbers", "",
              "- The company, records and risk rules are invented, and the same author wrote the data, the answer "
              "key and the tool. The key is computed in Python without the graph, but not by an independent person.",
              "- Eidetic was developed and tested against these 24 requests, so its score shows the query is "
              "correct on them, not how it would do on new ones.",
              "- 24 requests, one run each, one model. Claude's answers can differ between runs.",
              "- Claude Code's safety check refused some shortcut commands in the code setup; Claude carried on "
              "another way, which adds to that setup's time and tokens.",
              "- Eidetic's time is the query alone, with no language model. Asking through Claude Code adds "
              "Claude's own time and tokens.",
              "- Both Claude setups got the same rules as Eidetic, in [prompt.md](prompt.md). "
              "Per-request answers are in [out/](out/).", ""]
    RESULTS.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print("\n".join(lines))
    return results
