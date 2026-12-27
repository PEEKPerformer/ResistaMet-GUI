import { readFile } from "node:fs/promises";
import type { Page } from "@playwright/test";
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

test("a finished plot changes with the system's theme, without being redrawn", async ({ app, page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await app.open({ operator: "Ada", sample: "film 3", view: "sweep", theme: "system" });
  await app.startRun();
  await expect(app.badge("Done")).toBeVisible();
  const grid = app.main.locator("svg line").first();
  const colour = () => grid.evaluate((line) => getComputedStyle(line).stroke);
  const dark = await colour();
  await page.emulateMedia({ colorScheme: "light" });
  await expect.poll(colour).not.toBe(dark);
});

test("a plot is saved with its sample, mode and units on it", async ({ app, page }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "sweep" });
  await app.startRun();
  await expect(app.badge("Done")).toBeVisible();

  const saved = async (kind: string) => {
    const download = page.waitForEvent("download");
    await page.getByRole("button", { name: kind, exact: true }).click();
    const file = await download;
    expect(file.suggestedFilename()).toMatch(new RegExp(`^\\d{8}-\\d{6}_film_3_.+\\.${kind.toLowerCase()}$`));
    return readFile((await file.path())!);
  };
  const svg = (await saved("SVG")).toString("utf8");
  for (const text of ["film 3 — I-V sweep", "Ada", "V (V)", "I (mA)"]) expect(svg).toContain(text);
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
  await expect(app.main).toContainText("Run a sweep to see the curve.");
});
