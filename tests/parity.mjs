// Runs eidetic/static/api.js in Node on the local relate-wasm and prints each answer as JSON, one per line.
// Usage: node tests/parity.mjs <world.json> <calls.json>   (calls: [[path, body-or-null], ...])
import fs from "node:fs";
import { pathToFileURL } from "node:url";

const pkg = new URL("../node_modules/@relate/relate-wasm/relate.js", import.meta.url).pathname.replace(/^\/(\w:)/, "$1");
globalThis.EIDETIC_RELATE = pathToFileURL(pkg).href;
globalThis.EIDETIC_WASM = fs.readFileSync(pkg.replace(/relate\.js$/, "relate_bg.wasm"));
globalThis.EIDETIC_NO_AUTOSTART = true;
const { open } = await import(pathToFileURL(new URL("../eidetic/static/api.js", import.meta.url).pathname.replace(/^\/(\w:)/, "$1")).href);
const api = await open(JSON.parse(fs.readFileSync(process.argv[2], "utf8")));
for (const [path, body] of JSON.parse(fs.readFileSync(process.argv[3], "utf8"))) {
  let out;
  try { out = { ok: api(path, body) }; } catch (e) { out = { error: e.message }; }
  process.stdout.write(JSON.stringify(out) + "\n");
}
