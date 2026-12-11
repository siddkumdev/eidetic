// Times the browser engine (relate-wasm, run in Node) on world files written by `python -m eidetic benchmark`.
// Usage: node tests/bench.mjs <world.json>...   Prints one JSON line per world.
import fs from "node:fs";
import { pathToFileURL } from "node:url";

const local = (rel) => new URL(rel, import.meta.url).pathname.replace(/^\/(\w:)/, "$1");
const pkg = local("../node_modules/@relate/relate-wasm/relate.js");
globalThis.EIDETIC_RELATE = pathToFileURL(pkg).href;
globalThis.EIDETIC_WASM = fs.readFileSync(pkg.replace(/relate\.js$/, "relate_bg.wasm"));
globalThis.EIDETIC_NO_AUTOSTART = true;
const { open } = await import(pathToFileURL(local("../eidetic/static/api.js")).href);
const best = (f, k = 3) => { let t = Infinity; for (let i = 0; i < k; i++) { const s = performance.now(); f(); t = Math.min(t, performance.now() - s); } return Math.round(t * 10) / 10; };
for (const file of process.argv.slice(2)) {
  const world = JSON.parse(fs.readFileSync(file, "utf8"));
  const s = performance.now();
  const api = await open(world);
  const load = Math.round(performance.now() - s);
  const asOf = world.as_of;
  const scan = best(() => api(`/api/scan?as_of=${asOf}`), 1);
  const check = best(() => api(`/api/check?person=Priya+Nair&role=Payment+Approver&as_of=${asOf}`));  // by name, as benchmark.py
  const solve = best(() => api(`/api/solve?as_of=${asOf}`), 1);
  console.log(JSON.stringify({ file, load, scan, check, solve }));
}
