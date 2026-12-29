// The pictures of the documentation, each a scene played on the simulated
// instrument (npm run docs:pictures). The clock starts at the same minute and
// the readings scatter the same way every time; how many readings a run had
// when its picture was taken can differ by one or two.

import { join } from "node:path";
import type { Page } from "@playwright/test";
import type { Backend } from "../harness/backend.ts";
import { DesktopShell } from "../harness/desktopShell.ts";
import { expect, test } from "../harness/test.ts";

const SCREENSHOTS = join(import.meta.dirname, "..", "..", "..", "docs", "screenshots");
const CLOCK = "2026-01-14T10:20:00Z";
const ADA = { operator: "Ada", theme: "light" } as const;
const HOME = "C:\\Users\\ada";
const FOLDER = {
  managed: true,
  folder: `${HOME}\\Documents\\ResistaMet`,
  chosen: false,
  default_folder: `${HOME}\\Documents\\ResistaMet`,
  default_is_fallback: false,
  unavailable: null,
  legacy: null,
};

test.use({ instrument: { ohms: 680, noise: 2e-4, clock: CLOCK } });
test.beforeEach(({ page }) => page.clock.install({ time: CLOCK }));

async function picture(page: Page, name: string): Promise<void> {
  // Nothing under the pointer, and no caret: neither belongs to the scene.
  await page.mouse.move(0, 0);
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: join(SCREENSHOTS, `${name}.png`), caret: "hide" });
}

/** The installed app, as far as the page can tell. */
const installed = (page: Page, backend: Backend) => DesktopShell.around(page, backend, { data_folder_state: () => FOLDER });

test("a first start and a first measurement", async ({ app, backend, page }) => {
  await installed(page, backend);
  await app.open({ theme: "light" });
  await expect(app.dialog).toContainText(`Files go to ${FOLDER.folder}`);
  await app.dialog.getByRole("textbox", { name: "Name" }).fill("Ada");
  await picture(page, "first_start");
  await page.keyboard.press("Enter");
  await expect(app.runBar).toContainText(/read back [\d:]+\s*Off/);

  await app.sample.fill("resistor 1");
  await expect(app.startButton).toBeEnabled();
  await picture(page, "resistance_ready");

  await app.startRun();
  await app.measureMore(60);
  await picture(page, "resistance_running");
  await app.stop();
  await app.expectEnded("user stop");
  await expect(app.runBar).toContainText(/read back [\d:]+\s*Off/);
  await expect(app.startButton).toBeEnabled();
  await picture(page, "resistance_result");
});

test("a film of five spots", async ({ app, backend, page }) => {
  // A little taller than the window opens, for the whole of the fifth row.
  await page.setViewportSize({ width: 1440, height: 924 });
  await app.open({ ...ADA, sample: "wafer 07", view: "four_point" });
  await app.main.getByRole("combobox", { name: "Film" }).selectOption("circle");
  await app.setField("Diameter", "50.8");
  await app.setField("Thickness", "200 nm");
  await app.setField("Current", "1 mA");
  await page.getByRole("radio", { name: "5 points" }).click();
  for (const [i, ohms] of [80.2, 80.9, 79.6, 80.4, 82.3].entries()) {
    await backend.connectSample(ohms);
    await app.main.getByRole("button", { name: `Start spot ${i + 1}`, exact: true }).click();
    await expect(app.main.getByRole("button", { name: `Start spot ${i + 2}`, exact: true })).toBeEnabled();
  }
  await picture(page, "four_point_film");
});

test("a sweep up and back", async ({ app, page }) => {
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
  await picture(page, "sweep_result");
});

test("the first wiring of a van der Pauw run", async ({ app, page }) => {
  await app.open({ ...ADA, sample: "film 3", view: "vdp" });
  await app.startRun();
  await expect(app.main.getByText("wiring 1 of 4")).toBeVisible();
  await expect(app.main.getByRole("button", { name: /^Measure/ })).toBeEnabled();
  await picture(page, "van_der_pauw_wiring");
});

test("the question before a high voltage", async ({ app, page }) => {
  await app.open({ ...ADA, sample: "contact 7", view: "source_v" });
  await app.setField("Voltage", "60 V");
  await app.startRun();
  // It can be pressed only after the question has been there for a moment.
  await expect(app.dialog.getByRole("button", { name: "Turn on 60 V" })).toBeEnabled();
  await picture(page, "voltage_question");
});

/** A run from its start to its end, without the window. */
async function measured(backend: Backend, ohms: number, request: Record<string, unknown>): Promise<void> {
  await backend.connectSample(ohms);
  const { run_id } = await backend.call("POST", "/session/start", { username: "Ada", ...request });
  const readings = async () => (await backend.call("GET", `/session/events?run_id=${run_id}&limit=5000`)).events.filter((event: any) => event.type === "sample").length;
  if (request.mode === "resistance") {
    await expect.poll(readings).toBeGreaterThanOrEqual(20);
    await backend.call("POST", "/session/stop");
  }
  await expect.poll(async () => (await backend.call("GET", "/session")).state).toBe("idle");
}

test("the record of runs", async ({ app, backend, page }) => {
  await backend.addOperator("Ada");
  await measured(backend, 680, { mode: "sweep", sample_name: "contact 7" });
  for (const [i, ohms] of [80.2, 80.9, 79.6].entries()) {
    const spot = { map_id: "wafer-07", index: i + 1, label: `spot ${i + 1}` };
    await measured(backend, ohms, { mode: "four_point", sample_name: "wafer 07", overrides: { fpp_current: 1e-3, fpp_samples: 5 }, spot });
  }
  for (const [i, ohms] of [101.2, 100.4, 104.9].entries()) await measured(backend, ohms, { mode: "resistance", sample_name: `foil ${i + 1}` });
  await app.open({ ...ADA, view: "results" });
  await page.getByRole("button", { name: "foil 2", exact: true }).click();
  await expect(app.result).toContainText("100.4");
  await expect(app.main.getByText(/^Reading \d+_foil/)).toBeHidden();
  await expect(app.main.getByRole("img", { name: /^foil 2/ })).toBeVisible();
  await picture(page, "results");
});

test("the instrument in Settings", async ({ app, page }) => {
  await app.open({ ...ADA, sample: "film 3" });
  await expect(app.runBar).toContainText("Keithley 2420");
  await app.openSettings("Instrument");
  await picture(page, "settings_instrument");
});

test("what version 1 would bring", async ({ app, backend, page }) => {
  await DesktopShell.around(page, backend);
  const v1 = join(import.meta.dirname, "..", "..", "..", "tests", "fixtures", "v1_config", "v1.13.1.json");
  // The path in the picture is a lab PC's, and not that of whoever takes it.
  await page.route("**/settings/import/preview", (route) => route.continue({ postData: JSON.stringify({ path: v1 }) }));
  await app.open({ ...ADA });
  await app.openSettings("Version 1 settings");
  await app.box("config.json of version 1").fill("C:\\ResistaMet\\config.json");
  await app.main.getByRole("button", { name: "Show what is in it" }).click();
  await expect(app.main.getByRole("button", { name: /^Bring in Ana/ })).toBeVisible();
  await picture(page, "version_1_settings");
});
