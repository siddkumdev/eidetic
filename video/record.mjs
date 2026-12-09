// Drives the real Eidetic page like a person would (a visible cursor, real clicks and typing), records every painted
// frame through Chrome's screencast, and logs the beats SCRIPT.md needs to run/events.txt. Then builds run/raw.mp4.
//   node record.mjs   (needs `python -m eidetic ui` running on :8457 and a fresh `python -m eidetic reset`)
import { chromium } from 'playwright-core';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const URL = 'http://127.0.0.1:8457';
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
    '.vr{position:fixed;z-index:99998;pointer-events:none;width:36px;height:36px;margin:-18px 0 0 -18px;border:2px solid #0072b2;border-radius:50%;animation:vr .5s ease-out forwards}' +
    '@keyframes vr{from{transform:scale(.3);opacity:.9}to{transform:scale(1.4);opacity:0}}';
  document.head.append(s);
  const c = document.createElement('div'); c.id = 'vc';
  c.innerHTML = '<svg width="22" height="22" viewBox="0 0 22 22"><path d="M3 2 L3 18 L7.5 14 L10.5 20.5 L13 19.4 L10.1 13 L16 13 Z" fill="#14161a" stroke="#fff" stroke-width="1.4" stroke-linejoin="round"/></svg>';
  document.body.append(c);
  addEventListener('mousemove', (e) => { c.style.transform = 'translate(' + (e.clientX - 3) + 'px,' + (e.clientY - 2) + 'px)'; }, true);
  addEventListener('mousedown', (e) => { const r = document.createElement('div'); r.className = 'vr'; r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px'; document.body.append(r); setTimeout(() => r.remove(), 600); }, true);
});`;

const browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ['--hide-scrollbars'] });
const context = await browser.newContext({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 1.2 });
await context.addInitScript(CURSOR);
const page = await context.newPage();
const cdp = await context.newCDPSession(page);

let t0 = null, n = 0;
const frames = [];
const events = [];
const now = () => (Date.now() - t0) / 1000;
cdp.on('Page.screencastFrame', async ({ data, sessionId }) => {
  const t = Date.now();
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
await page.goto('about:blank');
await page.setContent('<body style="margin:0;background:#f5f4f0"></body>');
await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 92, maxWidth: 1920, maxHeight: 1080, everyNthFrame: 1 });
await wait(0.5);

// 1 hook: Priya's request draws itself
await page.goto(`${URL}/?ticket=AR-2051`);
await page.waitForSelector('#figure svg');
mark('route', 'Priya route starts drawing');
await wait(6.5);

// 3 the hidden half: isolate the held route
mark('hover');
const [hx, hy] = await linePoint('#figure .e[data-kind="held"] .edge');
await moveTo(hx, hy, 900);
await wait(3.2);
await moveTo(1180, 640, 600);
await wait(1.5);

// 4 the query lights up as the route redraws
await click(page.locator('#result details.query summary'));
await wait(0.8);
await click(page.locator('#replay'));
mark('replay');
await wait(0.3);
await page.evaluate(() => document.querySelector('#cypher').scrollIntoView({ behavior: 'smooth', block: 'end' }));
await moveTo(1500, 700, 600);
mark('query');
await wait(5.5);

// 5 the fixes: point at each, the cut shows on the diagram
await page.locator('#result details.query').evaluate((d) => { d.open = false; });
await scrollTo('#figure', 'start');
mark('fixes');
const fixes = page.locator('#figure .fixes li');
for (let i = 0; i < 3; i++) { await hover(fixes.nth(i), 650); await wait(1.9); }
await moveTo(1450, 380, 500);

// 6 memory
await scrollTo('#beforeCard', 'center');
mark('ledger');
await hover(page.locator('#register li').nth(0).locator('.why'), 900);
await wait(2.5);

// 7 a person decides
mark('decide');
await click(page.locator('#register .cite').first());
await wait(0.6);
await click(page.locator('.seg label', { hasText: 'Deny' }));
await click(page.locator('#reason'));
await page.keyboard.type('Already creates suppliers through AP Processing', { delay: 38 });
await wait(0.4);
await click(page.locator('#save'));
await page.waitForSelector('#record .receipt');
await scrollTo('#decideCard', 'center');
mark('saved');
await wait(3.5);

// 8 the next reviewer
await click(page.locator('#record .btn.primary'));
await page.waitForFunction(() => document.querySelector('#rtitle')?.textContent.includes('Nikhil'));
mark('next');
await wait(5.5);
await scrollTo('#beforeCard', 'center');
mark('recall');
await hover(page.locator('#register li.fresh'), 900);
await wait(3.5);

// 9 conflicts across the company
await click(page.locator('#scanBtn'));
await wait(1.2);
mark('scan');
await click(page.locator('#scanList summary', { hasText: 'Ibrahim' }));
mark('ibrahim');
await wait(7.5);

// 10 the whole graph
await moveTo(1300, 60, 700);
await click(page.locator('#graphBtn'));
mark('graph');
await moveTo(1500, 820, 900);
await wait(15);
mark('end');

await cdp.send('Page.stopScreencast');
await browser.close();

// ---- frames -> constant 30 fps video ------------------------------------------------------------------------------
const end = now();
const list = frames.map(([t, f], i) => `file 'frames/${f}'\nduration ${((frames[i + 1]?.[0] ?? end) - t).toFixed(4)}`).join('\n');
fs.writeFileSync(path.join(RUN, 'frames.txt'), list + `\nfile 'frames/${frames.at(-1)[1]}'\n`);
fs.writeFileSync(path.join(RUN, 'events.txt'), events.join('\n') + '\n');
execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', 'frames.txt',
  '-vf', 'fps=30,scale=1920:1080:flags=lanczos,format=yuv420p', '-c:v', 'libx264', '-crf', '16', '-preset', 'medium', 'raw.mp4'], { cwd: RUN, stdio: 'inherit' });
console.log(`frames: ${frames.length} over ${end.toFixed(1)} s -> run/raw.mp4`);
