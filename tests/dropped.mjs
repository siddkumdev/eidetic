// The drag-and-drop importer, run in Node: parse CSV text, check it, load it into relate-wasm, answer calls.
// Usage: node tests/dropped.mjs <job.json>   job: {csv: {name: text}, kit: {columns, steps, queries}, calls: [[path, body]]}
import fs from "node:fs";
import { pathToFileURL } from "node:url";

const local = (rel) => new URL(rel, import.meta.url).pathname.replace(/^\/(\w:)/, "$1");
const pkg = local("../node_modules/@relate/relate-wasm/relate.js");
globalThis.EIDETIC_RELATE = pathToFileURL(pkg).href;
globalThis.EIDETIC_WASM = fs.readFileSync(pkg.replace(/relate\.js$/, "relate_bg.wasm"));
globalThis.EIDETIC_NO_AUTOSTART = true;
const mod = await import(pathToFileURL(local("../eidetic/static/api.js")).href);
const job = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const aws = job.aws ? mod.fromAwsAuth(job.aws, job.kit.queries.AWS_PAIRS) : null;  // an AWS authorization-details dump instead of CSVs
const tables = aws ? aws.tables : Object.fromEntries(Object.entries(job.csv).map(([k, v]) => [k, mod.parseCsv(v)]));
const problems = mod.problems(tables, job.kit.columns);
const out = { problems, answers: [], ...(aws ? { aws } : {}) };
if (!problems.length) {
  const meta = { name: "dropped", title: "Dropped", as_of: job.as_of, inbox: [] };
  const api = await mod.open({ world: meta, worlds: [], as_of: job.as_of, inbox: [], queries: job.kit.queries, tables, steps: job.kit.steps });
  for (const [path, body] of job.calls) {
    try { out.answers.push({ ok: await api(path, body) }); } catch (e) { out.answers.push({ error: e.message }); }
  }
}
console.log(JSON.stringify(out));
