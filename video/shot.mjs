// Stills of the panel for the README and JUDGES.md: node shot.mjs URL OUT [width height]
import { chromium } from 'playwright-core';
const [url, out, w = '1600', h = '900'] = process.argv.slice(2);
const browser = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true, args: ['--hide-scrollbars'] });
const page = await browser.newPage({ viewport: { width: +w, height: +h }, deviceScaleFactor: 1, reducedMotion: 'reduce' });
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));
await page.goto(url, { waitUntil: 'networkidle' });
await page.waitForSelector('#tracks path', { timeout: 30000 });
await page.waitForTimeout(2500);
await page.screenshot({ path: out });
console.log(out, errors.length ? 'ERRORS ' + errors.join(' | ') : 'no page errors');
await browser.close();
