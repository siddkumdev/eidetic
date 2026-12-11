// The page's own help, in a real browser: every tour step keeps the proof box on screen and spotlights its subject,
// the guide opens with ? and closes with Escape, and the first-visit bar never shows on a link or to a script.
// Usage: node tests/ui.mjs <url of docs/demo/>   (playwright-core from video/node_modules; Chrome from CHROME)
import { createRequire } from "node:module";
const require = createRequire(new URL("../video/package.json", import.meta.url));
const { chromium } = require("playwright-core");

const URL_ = process.argv[2];
const browser = await chromium.launch({ executablePath: process.env.CHROME, headless: true });
const page = await (await browser.newContext({ viewport: { width: 1366, height: 768 } })).newPage();
const errors = [], fails = [];
page.on("pageerror", (e) => errors.push(e.message));
page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
const check = (ok, what) => ok || fails.push(what);
const open = async (q) => {
  await page.goto(URL_ + q);
  await page.waitForSelector("#loading.gone", { state: "attached", timeout: 60000 });
  await page.waitForTimeout(1200);
};
const shown = (sel) => page.$eval(sel, (e) => { const r = e.getBoundingClientRect(); return getComputedStyle(e).display !== "none" && r.height > 0 && r.bottom > 0 && r.top < innerHeight; });

for (let n = 0; n <= 7; n++) {
  await open(`?step=${n}`);
  await page.waitForTimeout(2500);  // steps 2-4 run their what-if first
  check(await page.$eval("#tour", (e) => e.classList.contains("on")), `step ${n}: tour card open`);
  check(await page.$eval("#tour [aria-current]", (e) => e.textContent.trim()).catch(() => null) === String(n + 1), `step ${n}: pill ${n + 1} marked`);
  check(await page.$$eval("#spot .f", (fs) => fs.length) > 0, `step ${n}: spotlight drawn`);
  if (await page.$eval("#readout", (e) => e.textContent.trim().length > 0)) check(await shown("#readout"), `step ${n}: proof box on screen`);
}
await page.keyboard.press("Escape");
check(!(await page.$eval("#tour", (e) => e.classList.contains("on"))), "Escape closes the tour");

await open("?ticket=AR-2051");
await page.locator("body").click({ position: { x: 5, y: 300 } });
await page.keyboard.press("?");
check(await page.$eval("#guide", (e) => e.classList.contains("on")), "? opens the guide");
check(await page.$$eval("#guide .card", (cs) => cs.length) === 7, "the guide has 7 cards");
await page.keyboard.press("Escape");
check(!(await page.$eval("#guide", (e) => e.classList.contains("on"))), "Escape closes the guide");
check(!(await page.$eval("#welcome", (e) => e.classList.contains("on"))), "no first-visit bar on a link");
await open("");
check(!(await page.$eval("#welcome", (e) => e.classList.contains("on"))), "no first-visit bar for a script");

await browser.close();
console.log(JSON.stringify({ fails, errors }));
