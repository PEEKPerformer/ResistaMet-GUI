// The three small pictures of the README: a part of the smallest window the app
// allows, so that something can be read at a third of a page.

import { join } from "node:path";
import type { Page } from "@playwright/test";
import { expect, test } from "../harness/test.ts";

const SCREENSHOTS = join(import.meta.dirname, "..", "..", "..", "docs", "screenshots");
const CLOCK = "2026-01-14T10:20:00Z";

test.use({ instrument: { ohms: 680, noise: 2e-4, clock: CLOCK }, viewport: { width: 1024, height: 720 }, deviceScaleFactor: 2 });
test.beforeEach(({ page }) => page.clock.install({ time: CLOCK }));

for (const theme of ["light", "dark"] as const) {
const ADA = { operator: "Ada", theme };

async function picture(page: Page, name: string, top: number): Promise<void> {
  await page.mouse.move(0, 0);
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: join(SCREENSHOTS, "parts", `${name}${theme === "dark" ? "_dark" : ""}.png`), caret: "hide", clip: { x: 174, y: top, width: 578, height: 406 } });
}

test(`resistance over time, ${theme}`, async ({ app, backend, page }) => {
  await app.open({ ...ADA, sample: "foil 1" });
  await app.startRun();
  for (const ohms of [680, 680.6, 681.5, 682.3, 682.8, 683.1]) {
    await backend.connectSample(ohms);
    await app.measureMore(12);
  }
  await picture(page, "resistance", 77);
});

test(`a sweep, ${theme}`, async ({ app, page }) => {
  await page.setViewportSize({ width: 1024, height: 940 });       // a plot as tall as the picture
  await app.open({ ...ADA, sample: "contact 7", view: "sweep" });
  await app.main.getByRole("button", { name: "Same range below zero as above" }).click();
  await app.setField("Sweep to ±", "1 V");
  await app.main.getByRole("button", { name: "More", exact: true }).click();
  await app.main.getByRole("radio", { name: "Up and back" }).check({ force: true });
  await app.main.getByRole("button", { name: "Less", exact: true }).click();
  await app.setField("Points/leg", "21");
  await app.startRun();
  await expect(app.result).toContainText("Up against back");
  await expect(app.startButton).toBeEnabled();
  await picture(page, "sweep", 324);
});

test(`a van der Pauw wiring, ${theme}`, async ({ app, page }) => {
  await app.open({ ...ADA, sample: "film 3", view: "vdp" });
  await app.startRun();
  await expect(app.main.getByText("wiring 1 of 4")).toBeVisible();
  await expect(app.main.getByRole("button", { name: /^Measure/ })).toBeEnabled();
  await picture(page, "van_der_pauw", 132);
});
}
