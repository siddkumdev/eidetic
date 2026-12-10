// Drives the real Eidetic page like a person would (a visible cursor, real clicks and typing), records every painted
// frame through Chrome's screencast, and logs the beats SCRIPT.md needs to run/events.txt. Then builds run/raw.mp4.
//   node record.mjs   (needs the static build served, e.g. the eidetic-pages preview on :8470; EIDETIC_URL overrides)
import { chromium } from 'playwright-core';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const URL = process.env.EIDETIC_URL || 'http://127.0.0.1:8470/demo/';
const RUN = path.resolve('run');
const FRAMES = path.join(RUN, 'frames');
const CHROME = process.env.CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
fs.rmSync(RUN, { recursive: true, force: true });
fs.mkdirSync(FRAMES, { recursive: true });

// a cursor and click ripple drawn into the page, since a headless screencast has no pointer
const CURSOR = `
addEventListener('DOMContentLoaded', () => {
  const s = document.createElement('style');
  s.textContent = 'html{scrollbar-width:none}::-webkit-scrollbar{display:none}' +
    '#vc{position:fixed;left:0;top:0;z-index:99999;pointer-events:none;width:22px;height:22px;transform:translate(-100px,-100px)}' +
    '.vr{position:fixed;z-index:99998;pointer-events:none;width:36px;height:36px;margin:-18px 0 0 -18px;border:2px solid #f2a900;border-radius:50%;animation:vr .5s ease-out forwards}' +
    '@keyframes vr{from{transform:scale(.3);opacity:.9}to{transform:scale(1.4);opacity:0}}';
  document.head.append(s);
  const c = document.createElement('div'); c.id = 'vc';
  c.innerHTML = '<svg width="22" height="22" viewBox="0 0 22 22"><path d="M3 2 L3 18 L7.5 14 L10.5 20.5 L13 19.4 L10.1 13 L16 13 Z" fill="#14161a" stroke="#fff" stroke-width="1.4" stroke-linejoin="round"/></svg>';
  document.body.append(c);
  addEventListener('mousemove', (e) => { c.style.transform = 'translate(' + (e.clientX - 3) + 'px,' + (e.clientY - 2) + 'px)'; }, true);
  addEventListener('mousedown', (e) => { const r = document.createElement('div'); r.className = 'vr'; r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px'; document.body.append(r); setTimeout(() => r.remove(), 600); }, true);
});
// what changed on screen, checked every painted frame and logged with the wall clock, so sfx.py can put a sound on it
(() => {
  const seen = { lock: 0, steps: 0, stamps: 0, amber: 0, solve: false, signed: false, verdict: '', limit: null, out: '' };
  const ev = (name, v = '') => console.debug('EV|' + name + '|' + v + '|' + Date.now());
  const vis = (e) => { let o = 1; for (; e && e.id !== 'tracks'; e = e.parentElement) o *= +getComputedStyle(e).opacity; return o > 0.5; };  // opacity is not inherited: multiply up the tree
  const tick = () => {
    const locks = [...document.querySelectorAll('#tracks .lock')].filter(vis).length;
    if (locks > seen.lock) ev('lock', locks); seen.lock = locks;
    const steps = [...document.querySelectorAll('#tracks .tr-step')].filter(vis).length;
    if (steps > seen.steps) ev('step', steps); seen.steps = steps;
    const v = (document.querySelector('.verdict')?.textContent || '').trim().slice(0, 60);
    if (v !== seen.verdict) ev('verdict', v.split('|').join('/')); seen.verdict = v;
    const lim = window.eideticState?.limit ?? null;
    if (lim !== seen.limit && lim !== null) ev('limit', lim); seen.limit = lim;
    const stamps = document.querySelectorAll('.agentlog .stamp');
    if (stamps.length > seen.stamps) ev('stamp', stamps[stamps.length - 1].textContent); seen.stamps = stamps.length;
    const amber = document.querySelectorAll('#graph circle[stroke="var(--amber)"]').length;
    if (amber > seen.amber) ev('amber', amber); seen.amber = amber;
    const solve = [...document.querySelectorAll('.proof b')].some((b) => b.textContent.startsWith('SOLVE'));
    if (solve && !seen.solve) ev('solve'); seen.solve = solve;
    const signed = [...document.querySelectorAll('button')].some((b) => b.textContent.startsWith('Download the working paper'));
    if (signed && !seen.signed) ev('signed'); seen.signed = signed;
    const out = document.querySelector('#cypherOut table')?.textContent || '';
    if (out && out !== seen.out) ev('query'); seen.out = out;
    requestAnimationFrame(tick);
  };
  addEventListener('mousedown', (e) => ev('click', e.clientX + ',' + e.clientY), true);
  addEventListener('DOMContentLoaded', () => requestAnimationFrame(tick));
})();`;

const browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ['--hide-scrollbars'] });
const context = await browser.newContext({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 1.2 });
await context.addInitScript(CURSOR);
const page = await context.newPage();
const cdp = await context.newCDPSession(page);

let t0 = null, n = 0;
const frames = [];
const events = [];
const now = () => (Date.now() - t0) / 1000;
const pageEvents = [];
page.on('console', (m) => { const s = m.text(); if (s.startsWith('EV|')) pageEvents.push(s.split('|')); });
cdp.on('Page.screencastFrame', async ({ data, sessionId, metadata }) => {
  const t = metadata.timestamp ? metadata.timestamp * 1000 : Date.now();  // when Chrome painted it, on the same clock as the page's events
  if (t0 === null) t0 = t;
  const file = `${String(n++).padStart(6, '0')}.jpg`;
  fs.writeFileSync(path.join(FRAMES, file), Buffer.from(data, 'base64'));
  frames.push([(t - t0) / 1000, file]);
  await cdp.send('Page.screencastFrameAck', { sessionId }).catch(() => {});
});
const mark = (name, text = '') => { events.push(`${now().toFixed(2)} ${name} ${text}`.trim()); console.log('event', name, now().toFixed(1)); };
const wait = (s) => page.waitForTimeout(s * 1000);

// ---- moving like a person ------------------------------------------------------------------------------------
let mx = 800, my = 450;
async function moveTo(x, y, ms = 700) {
  const steps = Math.max(8, Math.round(ms / 16));
  const sx = mx, sy = my;
  for (let i = 1; i <= steps; i++) {
    const k = i / steps, e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;  // ease in-out
    await page.mouse.move(sx + (x - sx) * e, sy + (y - sy) * e);
    await page.waitForTimeout(16);
  }
  mx = x; my = y;
}
async function centre(locator) {
  await locator.scrollIntoViewIfNeeded();
  const b = await locator.boundingBox();
  return [b.x + b.width / 2, b.y + b.height / 2];
}
async function click(locator, ms = 700) {
  const [x, y] = await centre(locator);
  await moveTo(x, y, ms);
  await wait(0.15);
  await page.mouse.down(); await page.mouse.up();
}
async function hover(locator, ms = 700) { const [x, y] = await centre(locator); await moveTo(x, y, ms); }
async function scrollTo(selector, block = 'start') {
  await page.evaluate(([s, b]) => document.querySelector(s).scrollIntoView({ behavior: 'smooth', block: b }), [selector, block]);
  await wait(1.0);
}
// a point halfway along an SVG line, in page coordinates
async function linePoint(selector) {
  return page.evaluate((s) => {
    const p = document.querySelector(s), m = p.getScreenCTM(), pt = p.getPointAtLength(p.getTotalLength() * 0.5);
    return [m.a * pt.x + m.c * pt.y + m.e, m.b * pt.x + m.d * pt.y + m.f];
  }, selector);
}

// ---- the run ------------------------------------------------------------------------------------------------
// The live demo build: Relate runs in the tab (relate-wasm), so decisions made here vanish on reload; nothing to reset.
const svgPoint = (sel) => page.evaluate((s) => { const b = document.querySelector(s).getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; }, sel);
const ready = () => page.waitForFunction(() => document.querySelectorAll('#tracks path').length > 2, null, { timeout: 30000 });

await page.goto('about:blank');
await page.setContent('<body style="margin:0;background:#16191a"></body>');
await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 92, maxWidth: 1920, maxHeight: 1080, everyNthFrame: 1 });
await wait(0.5);

// 1 Priya's request: the route draws itself and locks
await page.goto(`${URL}?ticket=AR-2051`);
await ready();
mark('route', 'Priya route draws');
await wait(4.5);
const [lx, ly] = await svgPoint('#tracks .lock');
await moveTo(lx, ly, 900);
mark('lock');
await wait(3.0);

// 2 trace: one query walks from the approval that went wrong to today's request
const button = (text) => page.locator('button', { hasText: text }).first();
await click(button('See what happened'));
mark('trace');
await wait(7.5);
await click(button('Back to the request'));
await wait(1.0);

// 3 the $5,000 line: drag it down until it would have caught Lena's payments
const [hx, hy] = await svgPoint('#graph .limitHandle');
await moveTo(hx, hy, 900);
await page.mouse.down();
mark('line');
const ty = await page.evaluate(() => {  // the page y of $4,700 on the strip's scale
  const s = window.eideticState.limitScale, svg = document.getElementById('graph'), b = svg.getBoundingClientRect();
  return b.top + s.y(4700) * b.height / svg.viewBox.baseVal.height;
});
await moveTo(hx, ty, 1600);
await page.mouse.up();
await wait(0.4);
console.log('line at', await page.evaluate(() => window.eideticState.limit));
await wait(4.5);

// 4 rewrite history: what if DEC-0001 had been denied?
await click(page.locator('.tabs [data-tab="register"]'));
await wait(1.2);
await click(page.locator('#drawerBody button', { hasText: 'What if this had been denied?' }).last());
mark('rewrite');
await wait(6.0);
await click(button('Back to what happened'));
await wait(0.8);
await click(page.locator('.tabs [data-tab="register"]'));  // closes the drawer
await wait(0.8);

// 5 a CUT switch, then Solve: each change runs in a transaction that is rolled back
const lever = page.locator('#tracks .lever[aria-label*="Clears"]').first();
await hover(lever, 900);
await wait(1.0);
await page.mouse.down(); await page.mouse.up();
mark('cut');
await wait(3.5);
await click(page.locator('[data-act="solve"]'));
mark('solve');
await wait(4.5);

// 6 the agent firewall
await click(page.locator('.tabs [data-tab="agent"]'));
await wait(1.0);
await click(page.locator('#drawerBody button', { hasText: 'Run the agent' }));
mark('agent');
await wait(9.0);

// 7 decide: deny, with a reason, citing the decision that went wrong
await click(page.locator('.tabs [data-tab="sign"]'));
mark('sign');
await wait(0.8);
await click(page.locator('.outcome [data-v="denied"]'), 600);
await click(page.locator('#reason'), 500);
await page.keyboard.type('DEC-0001 ended in $29,375 to a supplier Lena set up. Aisha Patel covers instead.', { delay: 22 });
const cite = page.locator('input[name="cite"][value="DEC-0001"]');
if (await cite.count()) await click(cite, 500);
await click(page.locator('form.sign button[type="submit"]'), 600);
mark('signed');
await wait(3.5);

// 8 the terminal: any read-only Cypher, with Relate's plan
await page.keyboard.press('Backquote');
mark('terminal');
await wait(2.5);
await click(page.locator('#presets button').nth(2), 700);
await wait(3.0);

// 9 another world: real AWS IAM from iam-vulnerable
await page.goto(`${URL}?world=iam-vulnerable&ticket=IAM-100`);
await ready();
mark('aws');
await wait(5.0);

await cdp.send('Page.stopScreencast');
await browser.close();

// ---- frames -> constant 30 fps video ------------------------------------------------------------------------------
const end = now();
const list = frames.map(([t, f], i) => `file 'frames/${f}'\nduration ${((frames[i + 1]?.[0] ?? end) - t).toFixed(4)}`).join('\n');
fs.writeFileSync(path.join(RUN, 'frames.txt'), list + `\nfile 'frames/${frames.at(-1)[1]}'\n`);
fs.writeFileSync(path.join(RUN, 'events.txt'), events.join('\n') + '\n');
// screen changes for sfx.py: seconds into raw.mp4, name, value
fs.writeFileSync(path.join(RUN, 'screen.txt'), pageEvents.map(([, name, v, at]) => `${((+at - t0) / 1000).toFixed(3)}\t${name}\t${v}`).join('\n') + '\n');
execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', 'frames.txt',
  '-vf', 'fps=30,scale=1920:1080:flags=lanczos,format=yuv420p', '-c:v', 'libx264', '-crf', '16', '-preset', 'medium', 'raw.mp4'], { cwd: RUN, stdio: 'inherit' });
console.log(`frames: ${frames.length} over ${end.toFixed(1)} s -> run/raw.mp4`);
