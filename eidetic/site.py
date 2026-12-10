"""Write docs/demo: the browser view as a static site, with Relate running in the tab (relate-wasm)."""
import datetime
import json
import shutil

from . import db, decide, queries, web

OUT = db.ROOT / "docs" / "demo"
HOOK = ('<script>window.EIDETIC_API = import("./api.js").then((m) => m.ready);</script>\n'
        '<div style="position:fixed;bottom:0;left:0;right:0;z-index:99;background:#1a1a1a;color:#f4f1ea;'
        'font:12px/1.6 \'IBM Plex Mono\',monospace;padding:4px 12px;text-align:center">'
        'Live demo: Relate runs in this tab (relate-wasm). Decisions you record last until you reload. '
        '<a style="color:inherit" href="https://github.com/siddkumdev/eidetic">Source</a></div>\n')


def export(conn):
    """Every node and link with its properties; dates become ISO strings, listed so the loader can turn them back."""
    def plain(props):
        dates = sorted(k for k, v in props.items() if isinstance(v, datetime.date))
        return {k: v.isoformat() if k in dates else v for k, v in props.items()}, dates

    nodes, rels = [], []
    for r in db.rows(conn, "MATCH (n) RETURN elementId(n) AS k, labels(n) AS l, properties(n) AS p ORDER BY n.id"):
        p, d = plain(r["p"])
        nodes.append({"k": str(r["k"]), "l": r["l"], "p": p, "d": d})
    for r in db.rows(conn, "MATCH (a)-[x]->(b) RETURN elementId(a) AS a, elementId(b) AS b, type(x) AS t, properties(x) AS p"):
        p, d = plain(r["p"])
        rels.append({"a": str(r["a"]), "b": str(r["b"]), "t": r["t"], "p": p, "d": d})
    return {"nodes": nodes, "rels": rels}


def build_site(out=OUT):
    from . import worlds
    found = {k: v for k, v in vars(queries).items() if k.isupper()}
    found |= {k: getattr(web, k) for k in ("NAMES", "DECIDED", "GRAPH_NODES", "GRAPH_LINKS")}
    found |= {k: getattr(decide, k) for k in ("SAVE", "TRIGGERS", "CITES", "GRANT")}
    every = worlds.listed()
    listing = [{k: v for k, v in w.items() if k not in ("seed", "inbox")} for w in every]
    (out / "worlds").mkdir(parents=True, exist_ok=True)
    for old in (out / "worlds").glob("*.json"):
        old.unlink()
    (out / "data.json").unlink(missing_ok=True)
    for w in every:
        conn = db.connect(w.pop("seed"), read_only=True)
        try:
            graph = export(conn)
        finally:
            conn.close()
        (out / "worlds" / f"{w['name']}.json").write_text(
            json.dumps({"world": w, "worlds": listing, "as_of": w["as_of"], "inbox": w["inbox"], "queries": found, "graph": graph}),
            encoding="utf-8")
    page = web.PAGE.read_text(encoding="utf-8")
    assert page.count("<script>") == 1, "the hook goes before the page's one script"
    (out / "index.html").write_text(page.replace("<script>", HOOK + "<script>"), encoding="utf-8", newline="\n")
    shutil.copy(web.STATIC / "api.js", out / "api.js")
    shutil.copytree(web.STATIC / "fonts", out / "fonts", dirs_exist_ok=True)
    (out.parent / ".nojekyll").touch()  # serve docs/ as plain files
    return out
