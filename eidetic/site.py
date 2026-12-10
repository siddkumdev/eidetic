"""Write docs/demo: the browser view as a static site, with Relate running in the tab (relate-wasm)."""
import datetime
import hashlib
import json
import shutil

from . import db, decide, queries, web

OUT = db.ROOT / "docs" / "demo"
LOAD = '<script>window.EIDETIC_API = import("./api.js").then((m) => m.ready);</script>\n'
BANNER = ('<div style="position:fixed;bottom:0;left:0;right:0;z-index:99;background:#1a1a1a;color:#f4f1ea;'
          'font:12px/1.6 \'IBM Plex Mono\',monospace;padding:4px 12px;text-align:center">'
          'Live demo: Relate runs in this tab (relate-wasm). Decisions you record last until you reload. '
          '<a style="color:inherit" href="https://github.com/siddkumdev/eidetic">Source</a></div>\n')
ASSETS = ("api.js", "panel.js")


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
    kit = web.kit()
    found = kit["queries"]
    extra = {"columns": kit["columns"], "steps": kit["steps"], "explore": web.explore()}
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
            json.dumps({"world": w, "worlds": listing, "as_of": w["as_of"], "inbox": w["inbox"], "queries": found, "graph": graph, **extra}),
            encoding="utf-8")
    # Pages caches files for 10 minutes: every script and world URL carries a hash of this build, so a visitor
    # never mixes a new page with an old api.js or world file
    source = {name: (web.STATIC / name).read_text(encoding="utf-8") for name in ASSETS}
    v = hashlib.sha256("".join(source.values()).encode() + b"".join(f.read_bytes() for f in sorted((out / "worlds").glob("*.json")))).hexdigest()[:10]
    stamp = lambda text, old, new: (text.count(old) == 1 or exit(f"site: expected one {old!r}")) and text.replace(old, new)
    load = stamp(LOAD, 'import("./api.js")', f'import("./api.js?v={v}")')
    page = web.PAGE.read_text(encoding="utf-8")
    assert page.count("<!--EIDETIC_HOOK-->") == 1, "the panel marks where Relate is loaded"
    page = stamp(page, 'src="panel.js"', f'src="panel.js?v={v}"')
    (out / "index.html").write_text(page.replace("<!--EIDETIC_HOOK-->", load), encoding="utf-8", newline="\n")
    classic = web.CLASSIC.read_text(encoding="utf-8")  # the earlier view, kept at classic.html
    assert classic.count("<script>") == 1, "the hook goes before the classic page's one script"
    (out / "classic.html").write_text(classic.replace("<script>", load + BANNER + "<script>"), encoding="utf-8", newline="\n")
    source["panel.js"] = stamp(source["panel.js"], 'import("./api.js")', f'import("./api.js?v={v}")')
    source["api.js"] = stamp(source["api.js"], "`worlds/${named()}.json`", f"`worlds/${{named()}}.json?v={v}`")
    for name, text in source.items():
        (out / name).write_text(text, encoding="utf-8", newline="\n")
    shutil.copytree(web.STATIC / "fonts", out / "fonts", dirs_exist_ok=True)
    (out.parent / ".nojekyll").touch()  # serve docs/ as plain files
    return out
