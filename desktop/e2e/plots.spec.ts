import { readFile } from "node:fs/promises";
import type { Page } from "@playwright/test";
import type { App } from "./harness/app.ts";
import { expect, test } from "./harness/test.ts";

/** Drag across the plot, from one fraction of its width to another. */
async function dragAcross(page: Page, name: string, from: number, to: number): Promise<void> {
  const box = (await page.getByRole("img", { name }).boundingBox())!;
  const y = box.y + box.height / 3;
  await page.mouse.move(box.x + from * box.width, y);
  await page.mouse.down();
  await page.mouse.move(box.x + ((from + to) / 2) * box.width, y);
  await page.mouse.move(box.x + to * box.width, y);
  await page.mouse.up();
}

test("a zoom into a live run holds while readings arrive, until it is let go", async ({ app, page }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "source_v" });
  await app.startRun();
  await app.measureMore(20);
  const live = page.getByRole("button", { name: "Back to live" });
  await expect(live).toBeHidden();

  await dragAcross(page, "film 3 — Voltage source", 0.3, 0.6);
  await expect(live).toBeVisible();
  // The seconds along the bottom, as drawn.
  const seconds = () => app.main.locator("svg text[text-anchor=middle]").allTextContents();
  const held = await seconds();
  await app.measureMore(20);
  expect(await seconds()).toEqual(held);

  await live.click();
  await expect(live).toBeHidden();
  await expect.poll(seconds).not.toEqual(held);
  await app.stop();
});

/** The plot is there from the start of a sweep, with nothing on it yet. */
const sweepDone = (app: App) => expect(app.main.getByRole("region", { name: "Result" })).toBeVisible();

test("a finished plot changes with the system's theme, without being redrawn", async ({ app, page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await app.open({ operator: "Ada", sample: "film 3", view: "sweep", theme: "system" });
  await app.startRun();
  await sweepDone(app);
  const picture = page.getByRole("img", { name: "film 3 — I-V sweep" });
  // The drawing is under the image that takes the pointer.
  const words = picture.locator("xpath=preceding-sibling::*").locator("text").first();
  const colour = () => words.evaluate((text) => getComputedStyle(text).fill);
  const dark = await colour();
  await page.emulateMedia({ colorScheme: "light" });
  await expect.poll(colour).not.toBe(dark);
});

test("a plot is saved with its sample, mode and units on it", async ({ app, page }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "sweep" });
  await app.startRun();
  await sweepDone(app);

  const saved = async (kind: string) => {
    const download = page.waitForEvent("download");
    await page.getByRole("button", { name: kind, exact: true }).click();
    const file = await download;
    expect(file.suggestedFilename()).toMatch(new RegExp(`^\\d{8}-\\d{6}_film_3_.+\\.${kind.toLowerCase()}$`));
    return readFile((await file.path())!);
  };
  const svg = (await saved("SVG")).toString("utf8");
  // Who, what, and with which settings: a picture that has left the app has
  // only this to be traced back by.
  for (const text of ["film 3 — I-V sweep", "Ada", "0 to 1 V", "limit 100 mA", "21 points", "2-wire", "10 ms delay", "1 NPLC", "0.2 V", "8 mA", "line, 100.0 Ω"]) expect(svg.replace(/\u00a0/g, " ")).toContain(text);
  const png = await saved("PNG");
  expect(png.subarray(1, 4).toString()).toBe("PNG");
  expect(png.length).toBeGreaterThan(10_000);
});

test("the next operator does not find the last one's curve", async ({ app, page }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "sweep" });
  await app.startRun();
  await expect(page.getByRole("img", { name: "film 3 — I-V sweep" })).toBeVisible();
  await app.selectOperator("Ben");
  await expect(page.getByRole("img", { name: "film 3 — I-V sweep" })).toBeHidden();
  await expect(page.getByRole("img", { name: /^Output/ }).first()).toBeVisible();
});

test("a zoom into a curve holds while the settings change, and ends with the next sweep", async ({ app, page }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "sweep" });
  await app.startRun();
  await sweepDone(app);
  const picture = page.getByRole("img", { name: "film 3 — I-V sweep" });
  const whole = page.getByRole("button", { name: "Whole curve" });
  await expect(whole).toBeHidden();

  const box = (await picture.boundingBox())!;
  await page.mouse.move(box.x + 0.3 * box.width, box.y + 0.3 * box.height);
  await page.mouse.down();
  await page.mouse.move(box.x + 0.6 * box.width, box.y + 0.7 * box.height, { steps: 4 });
  await page.mouse.up();
  await expect(whole).toBeVisible();
  const ticks = () => app.main.locator("svg text[text-anchor=middle]").allTextContents();
  const held = await ticks();
  await app.setField("Current limit", "50 mA");
  expect(await ticks()).toEqual(held);

  await app.startRun();
  await expect(page.getByRole("img", { name: "film 4 — I-V sweep" })).toBeVisible();
  await expect(whole).toBeHidden();
});

test("the cursor reads a measured point, not a place on the line", async ({ app, page }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "sweep" });
  await app.startRun();
  await sweepDone(app);
  const picture = page.getByRole("img", { name: "film 3 — I-V sweep" });
  const box = (await picture.boundingBox())!;
  // The middle of the paper is the middle of the sweep: 0.5 V, 5 mA.
  await page.mouse.move(box.x + box.width / 2 + 4, box.y + box.height / 2 + 4);
  await expect(app.main).toContainText(/Up,\spoint\s11\s+500\.00\smV\s+5\.0000\smA/);
});
