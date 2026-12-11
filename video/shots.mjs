// Stills of the live page for the README, the link preview and the Devpost gallery:
//   node shots.mjs [kit folder]     (serve docs/ first: python -m http.server 8470 --directory docs)
// docs/hero.png, docs/shots/*.png and docs/og-card.png are committed; the kit folder (1600x900 gallery shots and a
// 1200x800 thumbnail) is not. Every image is the real page, driven like the video (record.mjs), on invented data.
import { chromium } from 'playwright-core';
import fs from 'node:fs';
import path from 'node:path';

const URL = process.env.EIDETIC_URL || 'http://127.0.0.1:8470/demo/';
const CHROME = process.env.CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const DOCS = path.resolve('..', 'docs');
const KIT = process.argv[2] ? path.resolve(process.argv[2]) : null;
// the cards are blank pages, which may not fetch fonts from the server: the bundled files go in as data
const font = (f) => `data:font/woff2;base64,${fs.readFileSync(path.resolve('..', 'eidetic', 'static', 'fonts', f)).toString('base64')}`;

const browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ['--hide-scrollbars'] });
const page = await (await browser.newContext({ viewport: { width: 1600, height: 900 } })).newPage();
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));
page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));

async function open(query) {
  await page.goto(URL + query);
  await page.waitForSelector('#loading.gone', { state: 'attached', timeout: 60000 });
  await page.waitForTimeout(1800);  // the routes draw in
}
const noTour = () => page.addStyleTag({ content: '#tour, #spot { display: none !important; }' });
const click = async (sel) => { await page.locator(sel).first().click(); await page.waitForTimeout(1500); };
const button = async (text) => { await page.getByRole('button', { name: text }).first().click(); await page.waitForTimeout(2000); };
const shot = async (...files) => { for (const f of files) { fs.mkdirSync(path.dirname(f), { recursive: true }); await page.screenshot({ path: f }); } };
const docs = (f) => path.join(DOCS, f), kit = (f) => (KIT ? [path.join(KIT, f)] : []);

// 1. Priya's request: the routes, the lock and the switches; one switch hovered for its card
await open('?ticket=AR-2051');
await shot(docs('hero.png'));
await page.locator('#tracks .lever').nth(1).hover(); await page.waitForTimeout(500);
await shot(...kit('01-interlock-and-switches.png'));
// 2. the board map
await page.mouse.move(5, 5);
await click('.tabs [data-tab="guide"]');
await shot(...kit('02-board-guide-map.png'));
// 3. the breach traced, with its query in the terminal
await open('?ticket=AR-2051');
await button('See what happened');
await page.waitForTimeout(2500);
await button('Run the whole query in the Cypher terminal');
await shot(docs('shots/trace.png'), ...kit('03-contagion-trace.png'));
// 4. Solve proved clear, and the second-approver line moved to $4,700 (arrow keys on the strip, as a person can)
await open('?ticket=AR-2051');
await click('[data-act="solve"]');
await page.locator('#graph .limitHandle').focus();
for (let i = 0; i < 6; i++) { await page.keyboard.press('ArrowDown'); await page.waitForTimeout(150); }
await page.mouse.move(800, 600);
await page.waitForTimeout(1500);
await shot(docs('shots/solve.png'), ...kit('04-rewrite-and-solve.png'));
// 5. the agent firewall, all four verdicts
await open('?ticket=AR-2051&tab=agent');
await button('Run the agent');
await page.waitForTimeout(4000);
await shot(docs('shots/agent.png'), ...kit('05-agent-firewall.png'));
// 6. the AWS lab: the company audit with the exact plan
await open('?world=iam-vulnerable&ticket=IAM-101&tab=survey');
await button('Solve: fewest changes that clear them all');
await page.waitForTimeout(1500);
await shot(docs('shots/aws.png'), ...kit('06-real-aws-iam-solve.png'));

// the link preview (1200x630) and the gallery thumbnail (1200x800): the real board, cut close, on a titled plate
const sharp = await (await browser.newContext({ viewport: { width: 1220, height: 760 }, deviceScaleFactor: 2 })).newPage();  // narrower: the drawing is taller for its width
await sharp.goto(URL + '?ticket=AR-2051');
await sharp.waitForSelector('#loading.gone', { state: 'attached', timeout: 60000 });
await sharp.waitForTimeout(2500);
const clip = await sharp.evaluate(() => {  // just the drawing: every shape on the board, with a margin
  const rs = [...document.querySelectorAll('#tracks path, #tracks text, #tracks rect, #tracks circle')].map((e) => e.getBoundingClientRect()).filter((r) => r.width || r.height);
  const x = Math.min(...rs.map((r) => r.left)) - 24, y = Math.min(...rs.map((r) => r.top)) - 24;
  return { x, y, width: Math.max(...rs.map((r) => r.right)) + 24 - x, height: Math.max(...rs.map((r) => r.bottom)) + 24 - y };
});
const board = (await sharp.screenshot({ clip })).toString('base64');
async function card(w, h, file, foot) {
  const p = await (await browser.newContext({ viewport: { width: w, height: h } })).newPage();
  await p.setContent(`<!doctype html><style>
    @font-face { font-family: B612; src: url(${font('b612-latin-700-normal.woff2')}); font-weight: 700; }
    @font-face { font-family: B612; src: url(${font('b612-latin-400-normal.woff2')}); font-weight: 400; }
    @font-face { font-family: "B612 Mono"; src: url(${font('b612-mono-latin-400-normal.woff2')}); }
    body { margin: 0; width: ${w}px; height: ${h}px; background: #16191a; color: #e9e5d8; font-family: B612; display: flex; flex-direction: column;
      background-image: linear-gradient(#202526 1px, transparent 1px), linear-gradient(90deg, #202526 1px, transparent 1px); background-size: 24px 24px; }
    header { padding: 44px 56px 0; } b { font: 700 64px/1 B612; letter-spacing: .2em; } .rule { height: 5px; width: 150px; background: #d7261e; margin: 20px 0 14px; }
    .sub { font: 400 26px/1.3 B612; max-width: 1060px; } .board { flex: 1; display: grid; place-items: center; padding: 0 20px; }
    img { width: 100%; height: 100%; object-fit: contain; } footer { font: 400 17px "B612 Mono"; letter-spacing: .16em; color: #9a9c92; padding: 0 56px 34px; text-transform: uppercase; }
    footer i { color: #f2a900; font-style: normal; }</style>
    <header><b>EIDETIC</b><div class="rule"></div><div class="sub">Before you grant access, see what it combines with and what you decided last time.</div></header>
    <div class="board"><img src="data:image/png;base64,${board}"></div><footer>${foot}</footer>`);
  await p.evaluate(() => document.fonts.ready);
  await p.waitForTimeout(300);
  await p.screenshot({ path: file });
  await p.close();
}
await card(1200, 630, docs('og-card.png'), 'Separation of duties and decision memory · <i>live in your browser on Relate</i>');
if (KIT) await card(1200, 800, path.join(KIT, '00-devpost-thumbnail-1200x800.png'), 'Separation of duties and decision memory<br><i>live in your browser on Relate, Neo4j\'s embedded graph database</i>');

await browser.close();
if (errors.length) { console.error('page errors:\n' + errors.join('\n')); process.exit(1); }
console.log('wrote docs/hero.png, docs/shots/*.png, docs/og-card.png' + (KIT ? ` and ${KIT}` : ''));
