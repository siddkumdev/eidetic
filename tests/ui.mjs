// The page's own help, in a real browser: the tour's steps each spotlight a control and click nothing, every old step link opens its view,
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

// ?step=0 is the tour: four steps, each spotlighting the control it names, the page left as the visitor has it
await open("?step=0");
for (let n = 0; n < 4; n++) {
  if (n) { await page.click('#tour [data-tour="next"]'); await page.waitForTimeout(500); }
  check(await page.$eval("#tour", (e) => e.classList.contains("on")), `tour ${n + 1}: card open`);
  check((await page.$eval("#tour .kick", (e) => e.textContent)) === `${n + 1} of 4`, `tour ${n + 1}: numbered`);
  check(await page.$$eval("#spot .f", (fs) => fs.length) > 0, `tour ${n + 1}: spotlight drawn`);
  check(!(await page.$eval("#drawer", (e) => e.classList.contains("open"))), `tour ${n + 1}: opens nothing by itself`);
}
await page.keyboard.press("Escape");
check(!(await page.$eval("#tour", (e) => e.classList.contains("on"))), "Escape closes the tour");
// the old step links open their view directly, with no tour card
const views = { 1: "#tracks .tr-step", 5: "#drawer.open", 6: "#drawer.open", 7: "#drawer.open" };
for (let n = 1; n <= 7; n++) {
  await open(`?step=${n}`);
  await page.waitForTimeout(2500);  // 2-4 run their what-if first
  check(!(await page.$eval("#tour", (e) => e.classList.contains("on"))), `?step=${n}: no tour card`);
  if (views[n]) check(!!(await page.$(views[n])), `?step=${n}: its view is open`);
  if (await page.$eval("#readout", (e) => e.textContent.trim().length > 0)) check(await shown("#readout"), `?step=${n}: proof box on screen`);
}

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
