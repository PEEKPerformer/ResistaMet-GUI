// Goes through the demo as a visitor would, in a real browser, and checks what it
// says and measures. Build first.
//   node tests/tab.mjs [chromium|chrome|firefox|webkit] [--pictures]
// --pictures also takes the two pictures of the app that a phone is shown.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createReadStream, existsSync, readFileSync, rmSync } from "node:fs";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import { extname, join } from "node:path";

const dist = new URL("../dist", import.meta.url).pathname;
const playwright = createRequire(new URL("../../desktop/package.json", import.meta.url))("@playwright/test");
const name = process.argv[2]?.startsWith("--") ? "chromium" : process.argv[2] ?? "chromium";
const pictures = process.argv.includes("--pictures");

const TYPES = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".wasm": "application/wasm", ".json": "application/json", ".woff2": "font/woff2", ".webp": "image/webp", ".png": "image/png" };
const server = createServer(({ url }, reply) => {
  const path = join(dist, decodeURIComponent(new URL(url, "http://here").pathname).replace(/\/$/, "/index.html"));
  if (!existsSync(path)) return reply.writeHead(404).end();
  reply.writeHead(200, { "Content-Type": TYPES[extname(path)] ?? "application/octet-stream" });
  createReadStream(path).pipe(reply);
});
await new Promise((ready) => server.listen(0, "127.0.0.1", ready));
const address = `http://127.0.0.1:${server.address().port}/`;

const browser = await (name === "chrome" ? playwright.chromium.launch({ channel: "chrome" }) : playwright[name].launch());
const problems = [];
const began = Date.now();
const done = (what) => console.log(`${((Date.now() - began) / 1000).toFixed(1).padStart(5)} s  ${what}`);

async function open(options) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 800 }, ...options });
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => message.type() === "error" && problems.push(message.text()));
  await page.goto(address);
  return page;
}
const caption = (page) => page.textContent("#caption");
const says = (page, words) => page.waitForFunction((text) => document.getElementById("caption").textContent.includes(text), words, { timeout: 15_000 });
const running = (page) => page.waitForSelector("iframe.shown", { timeout: 60_000 });

async function push(page, strain) {
  await page.locator("#lever").evaluate((lever, value) => {
    lever.value = value;
    lever.dispatchEvent(new Event("input", { bubbles: true }));
  }, strain);
}

async function story() {
  const page = await open();
  await push(page, 12);         // the foam gives way before the program is there
  await push(page, 0);
  await running(page);
  done("the app is up and measuring");
  const app = page.frameLocator("#window iframe");
  const press = (label) => app.getByRole("button", { name: label }).first().click({ timeout: 8000 });

  await push(page, 20);
  await says(page, "goes back up");
  await push(page, 0);
  await says(page, "pull the cable");
  const marks = await page.locator(".marks path").count();
  // The press takes five seconds; how many readings fit in depends on the computer.
  assert(marks >= 10, `${marks} marks for a whole press`);
  done(`one press, ${marks} readings`);

  await page.locator(".plug").press("Enter");
  await says(page, "lamp is still on");
  await app.getByText("may still be on").first().waitFor({ timeout: 8000 });
  assert(await page.locator("#drawing.on").count(), "the lamp stays lit without a cable");
  await page.locator(".plug").press("Enter");
  await press("Turn it off");
  await says(page, "it is off");
  assert.equal(await page.locator("#drawing.on").count(), 0);
  done("the cable");

  const clip = async (sample) => {
    await page.click(`#shelf [data-sample=${sample}]`);
    await page.waitForSelector(`#shelf [data-sample=${sample}][aria-pressed=true]:enabled`);
    await running(page);
  };
  const written = async () => (await page.locator(".notebook text").allTextContents()).join(" ");

  await clip("resistor");
  await press(/^Start/);
  await page.waitForTimeout(1200);
  await press(/^Stop/);
  await says(page, "The leads were in that reading");
  await app.getByRole("radio", { name: "4-wire" }).first().check({ force: true });
  await press(/^Start/);
  await page.waitForTimeout(1200);
  await press(/^Stop/);
  await says(page, "two thin wires");
  assert.match(await written(), /two wires 10\.(49|50)\d Ω four wires (10\.00|9\.99)\d Ω/);
  done(await written());

  await clip("contact");
  await press(/^Start/);
  await says(page, "It bends");
  assert.match(await written(), /curved 9\d\d\.\d+ Ω/);
  done(await written());

  await clip("square");
  await press(/^Start/);
  for (let wiring = 0; wiring < 4; wiring++) await press(/^Measure/);
  await says(page, "conductivity in the paper");
  assert.match(await written(), /93\d Ω per square conductivity 10[67]\d S\/cm/);
  done(await written());

  await clip("film");
  await app.getByRole("radio", { name: "5 points" }).first().check({ force: true });
  for (let spot = 1; spot <= 2; spot++) {
    await press(new RegExp(`^Start spot ${spot}`));
    await page.waitForFunction((count) => document.querySelectorAll(".spots text").length === count, spot, { timeout: 15_000 });
  }
  const sheets = (await page.locator(".spots text").allTextContents()).map(Number);
  assert(sheets[1] > sheets[0] * 1.15, `thin place: ${sheets}`);
  done(`film ${sheets.join(", ")} Ω per square`);

  await clip("resistor");
  await press(/^Start/);
  await page.waitForTimeout(700);
  await press(/^Stop/);
  const download = page.waitForEvent("download");
  await press("Open folder");
  const file = await download;
  assert.match(file.suggestedFilename(), /resistor.*\.csv$/);
  const text = readFileSync(await file.path(), "utf8");
  assert.match(text, /^# simulated: true$/m);
  assert.match(text, /^# instrument: .*SIMULATED/m);
  done("a file to keep");
  await page.click("#listen");
  assert.match(await page.textContent("#tape"), /:READ\?/);
  await page.close();
}

/** The visitor puts the probe down, writes with whatever keys, and an agent measures. */
async function conversation() {
  const page = await open();
  await page.waitForSelector("#shelf [data-sample=chip]:enabled", { timeout: 60_000 });
  await page.click("#shelf [data-sample=chip]");
  await says(page, "put it down on the film");
  await running(page);
  const app = page.frameLocator("#window iframe");
  const probe = await page.locator("#drawing .head .steel").boundingBox();
  const [x, y] = [probe.x + probe.width / 2, probe.y + probe.height / 2];
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x, y + 25, { steps: 5 });
  await page.mouse.up();
  await says(page, "whatever keys you press");
  const recorded = JSON.parse(readFileSync(join(dist, "conversations.json"), "utf8"));
  const typed = page.locator(".typed");
  await page.keyboard.type("qwerty");
  const begun = await typed.textContent();
  assert(begun.length > 6 && recorded.chip.question.startsWith(begun), begun);
  await page.keyboard.press("Backspace");
  assert((await typed.textContent()).length < begun.length, "a letter can be taken back");
  assert(await page.locator(".send").isDisabled(), "half a question is not sent");
  await page.keyboard.press("Enter");
  assert.equal(await typed.textContent(), recorded.chip.question);
  await page.keyboard.press("Enter");
  await app.getByText("AI agent", { exact: true }).first().waitFor({ timeout: 20_000 });
  assert(await page.locator("#drawing.on").count(), "the lamp is on while the agent measures");
  await page.waitForSelector(".after button", { timeout: 60_000 });
  const answer = await page.locator(".reply").innerText();
  // The words were recorded, the number beside them was measured just now.
  const [now] = (await page.locator(".steps li").last().innerText()).match(/\d+\.\d\d ± \d\.\d\d/);
  assert(answer.includes(`${now} Ω/□`), `${now} is not in: ${answer.slice(0, 300)}`);
  await app.getByText("ITO_glass_10x10mm").first().waitFor({ timeout: 8000 });
  done(`an agent, asked: ${now} Ω/□`);

  await page.click(".after button");
  await says(page, "You are at home");
  let lit = false;
  const watch = setInterval(async () => { lit ||= (await page.locator("#drawing.on").count().catch(() => 0)) > 0; }, 100);
  await page.keyboard.press("Enter");
  await page.keyboard.press("Enter");
  await page.waitForSelector(".after a", { timeout: 60_000 });
  clearInterval(watch);
  assert.match(await page.locator(".steps .no").innerText(), /no, 30 V at most/);
  assert.match(await page.locator(".reply").innerText(), /I haven't measured anything yet/);
  assert(!lit, "the lamp stays off");
  done("an agent, refused 60 V");
  await page.close();
}

/** A run of the agent is a run like any other: who stops it gets no recorded result. */
async function stopped() {
  const page = await open();
  await page.waitForSelector("#shelf [data-sample=chip]:enabled", { timeout: 60_000 });
  await page.click("#shelf [data-sample=chip]");
  await running(page);
  await page.locator("#drawing .head").press("Enter");
  await says(page, "whatever keys you press");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Enter");
  await page.waitForFunction(() => /[1-9]\d* readings/.test(document.querySelector(".steps")?.textContent ?? ""), null, { timeout: 30_000 });
  await page.frameLocator("#window iframe").getByRole("button", { name: /^Stop/ }).first().click();
  await says(page, "it stays stopped");
  assert.equal(await page.locator(".reply").innerText(), "");
  await page.click(".after button");
  await says(page, "put it down on the film");
  done("an agent, stopped");
  await page.close();
}

async function phone() {
  const page = await open({ viewport: { width: 390, height: 844 } });
  const asked = [];
  page.on("request", (request) => asked.push(request.url()));
  await says(page, "taken by the program before");
  await push(page, 20);
  await page.waitForFunction(() => document.querySelectorAll(".marks path").length > 15);
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "nothing sticks out sideways");
  assert(!asked.some((url) => /python/.test(url)), "no 12 MB on a phone");
  if (pictures) await page.screenshot({ path: join(dist, "../.cache/phone.png"), fullPage: true });
  done("a phone");
  await page.close();
}

async function picture(colorScheme) {
  const page = await open({ colorScheme, viewport: { width: 1384, height: 700 }, deviceScaleFactor: 2 });
  await running(page);
  await push(page, 20);
  await says(page, "goes back up");
  await page.waitForTimeout(1500);
  const png = join(dist, `../.cache/app-${colorScheme}.png`);
  await page.locator("#window").screenshot({ path: png });
  execFileSync("cwebp", ["-quiet", "-q", "82", "-resize", "1200", "0", png, "-o", new URL(`../page/app-${colorScheme}.webp`, import.meta.url).pathname]);
  rmSync(png);
  done(`picture, ${colorScheme}`);
  await page.close();
}

try {
  await (pictures ? Promise.all([picture("dark"), picture("light")]).then(phone) : Promise.all([story(), phone()]).then(conversation).then(stopped));
  assert.deepEqual(problems.filter((text) => !/404/.test(text)), []);
  console.log(`${name}: all as it should be`);
} catch (error) {
  const pages = browser.contexts().flatMap((context) => context.pages());
  await Promise.all(pages.map((page, index) => page.screenshot({ path: join(dist, `../.cache/failed-${name}-${index}.png`) }).catch(() => {})));
  console.log(problems.join("\n"));
  throw error;
} finally {
  await browser.close();
  server.close();
}
