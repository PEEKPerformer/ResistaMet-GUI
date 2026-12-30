import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import type { Locator, Page } from "@playwright/test";
import { parseDataFile } from "./harness/dataFile.ts";
import { recordedRun, type RecordedFile } from "./harness/recordedRuns.ts";
import { expect, test } from "./harness/test.ts";

const NOW = Math.floor(Date.now() / 1000);
const DAY = 86_400;

const list = (page: Page): Locator => page.getByRole("table", { name: "Runs" });
/** A run's row, by the sample it is of. */
const row = (page: Page, sample: string): Locator => list(page).getByRole("row").filter({ has: page.getByRole("button", { name: sample, exact: true }) });
const run = (page: Page, sample: string): Locator => row(page, sample).getByRole("button", { name: sample, exact: true });
const card = (page: Page): Locator => page.getByRole("region", { name: "Result" });
const search = (page: Page): Locator => page.getByRole("searchbox", { name: "Search runs" });

test("a run just measured is at the top of the record with the number in its file", async ({ app, backend, page }) => {
  await backend.leaveRuns("Ada", [recordedRun({ sample: "older", at: NOW - DAY })]);
  await app.open({ operator: "Ada", view: "results" });
  await expect(run(page, "older")).toBeVisible();

  await backend.call("POST", "/session/start", { mode: "resistance", username: "Ada", sample_name: "film 3" });
  await expect(row(page, "film 3")).toContainText("Going now");
  await expect.poll(async () => (await backend.call("GET", "/session/events?limit=5000")).events.filter((e: any) => e.type === "sample").length).toBeGreaterThan(5);
  await backend.call("POST", "/session/stop");

  await expect(row(page, "film 3")).toContainText("Stopped");
  const name = (await backend.dataFiles("Ada")).find((file) => file.includes("film_3"))!;
  const { footer } = parseDataFile(await backend.dataText("Ada", name));
  const mean = Number(footer["statistics.r.mean"]);
  const shown = await row(page, "film 3").getByRole("cell").nth(4).textContent();
  const [, value, u] = /^([\d.]+) ± ([\d.]+) Ω$/.exec(shown!)!;
  expect(Math.abs(Number(value) - mean)).toBeLessThanOrEqual(Number(u) / 10);
  await expect(list(page).getByRole("row").nth(2)).toContainText("film 3");
});

test("beside a mode stand its runs of today, and one of them opens in the record", async ({ app, backend, page }) => {
  await backend.leaveRuns("Ada", [recordedRun({ sample: "this morning", at: NOW - 1, mean: 101 }), recordedRun({ sample: "last week", at: NOW - 7 * DAY })]);
  await app.open({ operator: "Ada", view: "resistance" });
  const today = page.getByRole("region", { name: "Resistance, today's samples" });
  await expect(today).toContainText("101.000 ± 0.050 Ω");
  await expect(today).not.toContainText("last week");

  await backend.call("POST", "/session/start", { mode: "resistance", username: "Ada", sample_name: "film 3" });
  await expect.poll(async () => (await backend.call("GET", "/session/events?limit=5000")).events.filter((e: any) => e.type === "sample").length).toBeGreaterThan(5);
  await backend.call("POST", "/session/stop");
  await expect(today).toContainText("film 3");

  await today.getByRole("button", { name: /this morning/ }).click();
  await expect(card(page)).toContainText("this morning");
  await expect(card(page)).toContainText("101.000 ± 0.050 Ω");
});

test("a window left open overnight does not show yesterday's samples as today's", async ({ app, backend, page }) => {
  await backend.leaveRuns("Ada", [recordedRun({ sample: "film 3", at: NOW - 1 })]);
  await page.clock.install();
  await app.open({ operator: "Ada", view: "resistance" });
  const today = page.getByRole("region", { name: "Resistance, today's samples" });
  await expect(today).toContainText("film 3");
  await page.clock.setSystemTime(Date.now() + DAY * 1000);
  await expect(today).toContainText("None yet.");
});

test("today's list says that it is being read, not that there is nothing, until it has been", async ({ app, backend, page }) => {
  await backend.leaveRuns("Ada", [recordedRun({ sample: "this morning", at: NOW - 1, mean: 101 })]);
  let letGo = (): void => undefined;
  const held = new Promise<void>((resolve) => (letGo = resolve));
  await page.route(/\/results\/runs/, async (route) => {
    await held;
    await route.continue();
  });
  await app.open({ operator: "Ada", view: "resistance" });
  const today = page.getByRole("region", { name: "Resistance, today's samples" });
  await expect(today).toContainText("Looking for runs");
  await expect(today).not.toContainText("None yet");
  letGo();
  await expect(today).toContainText("this morning");
});

test("the arrow keys go through the runs and into a film, and Space ticks what is compared", async ({ app, backend, page }) => {
  await backend.leaveRuns("Ada", [
    recordedRun({ sample: "a", at: NOW - 10, mean: 100 }),
    recordedRun({ sample: "b", at: NOW - 20, mean: 102 }),
    recordedRun({ sample: "c", at: NOW - 30, mean: 107 }),
    recordedRun({ sample: "film", at: NOW - 40, mean: 440, spot: { film: "film-1", index: 1 } }),
    recordedRun({ sample: "film", at: NOW - 50, mean: 460, spot: { film: "film-1", index: 2 } }),
  ]);
  await app.open({ operator: "Ada", view: "results" });
  await expect(card(page)).toContainText("100.000 ± 0.050 Ω");

  await search(page).press("ArrowDown");
  await expect(run(page, "a")).toBeFocused();
  for (const _ of ["b", "c", "film"]) await page.keyboard.press("ArrowDown");
  await expect(run(page, "film")).toBeFocused();
  // The film: the mean of its spots' 440 and 460.
  await expect(card(page)).toContainText("450.00 Ω/sq");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("ArrowDown");
  await expect(run(page, "spot 1")).toBeFocused();
  await expect(card(page)).toContainText("440.000 ± 0.050 Ω/sq");
  await page.keyboard.press("ArrowLeft");
  await expect(run(page, "film")).toBeFocused();
  await expect(run(page, "spot 1")).toBeHidden();

  await page.keyboard.press("Home");
  await page.keyboard.press("Space");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Space");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Space");
  const pane = page.getByRole("complementary");
  // 100, 102 and 107: mean 103, SD sqrt((9 + 1 + 16) / 2) = 3.6.
  await expect(pane).toContainText("3 runs");
  await expect(pane).toContainText("103.00 Ω");
  await expect(pane).toContainText(/Between samples, SD\s*3\.6 Ω/);
});

test("a comparison has its numbers and its keys in sight in a small window", async ({ app, backend, page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  const names = [1, 2, 3].map((n) => `annealed 120 C, second batch, ${n}`);
  await backend.leaveRuns("Ada", names.map((sample, i) => recordedRun({ sample, at: NOW - 10 * (i + 1), mean: 1.2345e6 + 1e5 * i })));
  await app.open({ operator: "Ada", view: "results" });
  for (const sample of names) await row(page, sample).getByRole("checkbox").check();

  const compared = page.getByRole("table", { name: "The compared runs" });
  await expect(compared.getByRole("row")).toHaveCount(4);
  // Its pane's edge, which cuts what is wider.
  const [table, pane] = await compared.evaluate((node) => [node, node.parentElement!].map((e) => e.getBoundingClientRect().right));
  expect(table).toBeLessThanOrEqual(pane!);
  await compared.getByRole("button", { name: /^Leave .* 3, .* out of the comparison$/ }).click();
  await expect(compared.getByRole("row")).toHaveCount(3);
});

test("a van der Pauw run opens on its sheet resistance and its four wirings", async ({ app, backend, page }) => {
  await backend.addOperator("Ada");
  await backend.call("POST", "/session/start", { mode: "vdp", username: "Ada", sample_name: "square 1" });
  const asked = async (): Promise<string | null> => (await backend.call("GET", "/session")).pending_prompt?.prompt_id ?? null;
  let answered: string | null = null;
  for (let wiring = 1; wiring <= 4; wiring += 1) {
    await expect.poll(async () => ![null, answered].includes(await asked())).toBe(true);
    answered = await asked();
    await backend.call("POST", "/session/prompt", { prompt_id: answered, choice: "proceed" });
  }
  await expect.poll(async () => (await backend.call("GET", "/session")).state).toBe("idle");
  await app.open({ operator: "Ada", view: "results" });
  // (π / ln 2) · 100 Ω, the simulator's sample.
  await expect(card(page)).toContainText(/453\.2\d* ± [\d.]+ Ω\/sq/);
  const wirings = page.getByRole("table", { name: "The four wirings" });
  await expect(wirings.getByRole("row")).toHaveCount(5);
  await expect(wirings).toContainText(/V_21,34 100\.0\d* mV/);
});

test("a run is found by sample, day or operator, and what is not listed is counted", async ({ app, backend, page }) => {
  await backend.leaveRuns("Ada", Array.from({ length: 205 }, (_, i) => recordedRun({ sample: `wafer ${i}`, at: NOW - i })));
  await backend.leaveRuns("Ben", [recordedRun({ sample: "contact", operator: "Ben", at: Date.UTC(2025, 2, 14, 12) / 1000 })]);
  await backend.addOperator("Ben");
  await app.open({ operator: "Ada", view: "results" });
  await expect(app.main).toContainText("205 runs");
  await expect(app.main).toContainText("and 5 more");
  await page.getByRole("button", { name: "Show 5 more" }).click();
  await expect(run(page, "wafer 204")).toBeVisible();
  await expect(app.main).not.toContainText("and 5 more");

  await search(page).fill("WAFER 17");
  // 17, 117 and 170 to 179.
  await expect(app.main).toContainText("12 runs match");
  await search(page).fill("ben");
  await expect(app.main).toContainText("No run matches.");
  await page.getByRole("radio", { name: "Everyone's" }).check({ force: true });
  await expect(run(page, "contact")).toBeVisible();
  await search(page).fill("14 march 2025");
  await expect(app.main).toContainText("1 run matches");
  await search(page).press("Escape");
  await expect(app.main).toContainText("206 runs");
});

test("a file that is cut off or cannot be read is listed and says so", async ({ app, backend, page }) => {
  await backend.leaveRuns("Ada", [
    recordedRun({ sample: "whole", at: NOW - 10 }),
    recordedRun({ sample: "short", at: NOW - 20, cutOff: true }),
    { name: `${NOW - 30}_broken_R_1.00mA.csv.gz`, text: "not an archive" },
  ]);
  await app.open({ operator: "Ada", view: "results" });
  await expect(row(page, "short")).toContainText("Cut off");
  await run(page, "short").click();
  // Its own rows are all there is: 700, 702, 704.
  await expect(card(page)).toContainText("702.000 ± 0.060 Ω");
  await expect(card(page)).toContainText("worked out now from the rows");
  await expect(row(page, "broken")).toContainText("Not readable");
  await run(page, "broken").click();
  await expect(card(page)).toContainText("damaged or cut off");
});

test("a file from elsewhere is shown without being put into the record", async ({ app, backend, page }) => {
  await backend.leaveRuns("Ada", [recordedRun({ sample: "mine", at: NOW })]);
  await app.open({ operator: "Ada", view: "results" });
  await expect(run(page, "mine")).toBeVisible();
  const before = await backend.dataFolder();
  const { name, text } = recordedRun({ sample: "a colleague's", at: NOW - DAY, mean: 55.5 });
  const picker = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: "Open a file" }).click();
  await (await picker).setFiles({ name, mimeType: "text/csv", buffer: Buffer.from(text) });
  await expect(card(page)).toContainText("55.500 ± 0.050 Ω");
  await expect(card(page)).toContainText("Not in the data folder");
  await expect(card(page).getByRole("button", { name: "Open folder" })).toBeHidden();
  expect(await backend.dataFolder()).toEqual(before);

  const again = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: "Open a file" }).click();
  await (await again).setFiles({ name: "gases.csv", mimeType: "text/csv", buffer: Buffer.from("date,bottle\n1,N2\n") });
  await expect(page.getByRole("alert")).toContainText("gases.csv is not a run's file");
});

test("a file that was changed after its run says so, and one that was not does not", async ({ app, backend, page }) => {
  const sealed = ({ name, text }: RecordedFile) => ({ name, text: `${text}# sha256: ${createHash("sha256").update(text).digest("hex")}\n` });
  const edited = sealed(recordedRun({ sample: "edited", at: NOW - 10, mean: 55.5 }));
  await backend.leaveRuns("Ada", [sealed(recordedRun({ sample: "whole", at: NOW })), { ...edited, text: edited.text.replace(",702,", ",701,") }]);
  await app.open({ operator: "Ada", view: "results" });
  await run(page, "edited").click();
  await expect(card(page)).toContainText("The file was changed after the run");
  await expect(card(page)).toContainText("55.500 ± 0.050 Ω");
  await run(page, "whole").click();
  await expect(card(page)).toContainText("100.000 ± 0.050 Ω");
  await expect(card(page)).not.toContainText("changed");
});

test("an old run whose current was recorded late says how far it is off and what is right", async ({ app, backend, page }) => {
  // 20 mV at 2 mA is 45.32 Ω/sq; the first row was divided by 1 mA.
  const text = ["# resistamet_format_version: 2.0", "# user: Ada", "# sample: old film", "# mode: four_point", "# software_version: 1.13.1", "# params.source_current_A: 0.002",
    "elapsed_s,V,I,V_over_I,Rs_ohm_sq,rho_ohm_cm,sigma_S_cm,V_unc_V,I_unc_A,compliance,event",
    "0.1,0.02,0.001,20,90.64,0,nan,1e-5,3e-7,OK,", "0.2,0.02,0.002,10,45.32,0,nan,1e-5,3e-7,OK,", "# --- run completed ---", "# total_samples: 2", ""].join("\n");
  await backend.leaveRuns("Ada", [{ name: `${NOW - 10}_old_film_4PP_1.csv`, text }]);
  await app.open({ operator: "Ada", view: "results" });
  await expect(row(page, "old film")).toContainText("Reads 50 % high, late current");
  await run(page, "old film").click();
  await expect(card(page)).toContainText("68 ± 23 Ω/sq");
  await expect(card(page)).toContainText("With the current that was set, 2 mA, the mean sheet resistance is 45.32 Ω/sq");
  await expect(card(page)).toContainText("Which old data to correct");
});

test("looking, comparing and exporting change nothing in the data folder", async ({ app, backend, page }) => {
  const files = [recordedRun({ sample: "a", at: NOW - 10, mean: 100 }), recordedRun({ sample: "b", at: NOW - 20, mean: 104 })];
  await backend.leaveRuns("Ada", files);
  const before = await backend.dataFolder();
  await app.open({ operator: "Ada", view: "results" });
  await run(page, "b").click();
  await expect(card(page)).toContainText("104.000");
  await page.getByRole("radio", { name: "File header" }).check({ force: true });
  await expect(app.main).toContainText("statistics.r.mean");
  for (const sample of ["a", "b"]) await row(page, sample).getByRole("checkbox").check();
  await expect(app.main).toContainText("Between samples, SD");

  const saved = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export table" }).click();
  const table: string = await readFile((await (await saved).path())!, "utf8");
  for (const { name, text } of files) {
    const line = table.split(/\r?\n/).find((one) => one.includes(name))!;
    expect(line).toContain(createHash("sha256").update(text).digest("hex"));
  }
  expect(await backend.dataFolder()).toEqual(before);
});

test("a list that cannot be read again says so and keeps what it had", async ({ app, backend, page }) => {
  await backend.leaveRuns("Ada", [recordedRun({ sample: "a", at: NOW })]);
  await app.open({ operator: "Ada", view: "results" });
  await expect(run(page, "a")).toBeVisible();
  await backend.kill();
  await search(page).fill("b");
  await expect(app.main.getByRole("alert").filter({ hasText: "The runs could not be listed" })).toBeVisible();
  await expect(run(page, "a")).toBeVisible();
});
