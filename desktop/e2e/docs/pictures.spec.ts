// The pictures of the documentation, each a scene played on the simulated
// instrument (npm run docs:pictures). The clock starts at the same minute and
// the readings scatter the same way every time; how many readings a run had
// when its picture was taken can differ by one or two.

import { join } from "node:path";
import type { Page } from "@playwright/test";
import type { App } from "../harness/app.ts";
import { Backend } from "../harness/backend.ts";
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

// Smaller than the window opens: a page of the documentation is some 700 px wide, and what
// stands in the picture has to be read there.
test.use({ instrument: { ohms: 680, noise: 2e-4, clock: CLOCK }, viewport: { width: 1198, height: 812 } });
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

  await app.nameSample("resistor 1");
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

test("a resistance that is followed over time, with a mark", async ({ app, backend, page }) => {
  await app.open({ ...ADA, sample: "foil 1" });
  await app.main.getByRole("radio", { name: "Fixed" }).check({ force: true });
  await app.main.getByRole("radio", { name: "4-wire" }).check({ force: true });
  await app.startRun();
  await app.measureMore(20);
  await app.mark();
  await settling(app, backend, 680, 683.2);
  await picture(page, "resistance_over_time");
});

/** The sample goes from one resistance to another, fast and then slowly. */
async function settling(app: App, backend: Backend, from: number, to: number): Promise<void> {
  for (let k = 1; k <= 30; k++) {
    await backend.connectSample(to + (from - to) * Math.exp(-k / 9));
    await app.measureMore(2);
  }
}

/** Five spots on the film that is on the screen, each with its V/I. */
async function fiveSpots(app: App, backend: Backend, ratios: readonly number[]): Promise<void> {
  await app.page.getByRole("radio", { name: "5 points" }).click();
  for (const [i, ohms] of ratios.entries()) {
    await backend.connectSample(ohms);
    await app.main.getByRole("button", { name: `Start spot ${i + 1}`, exact: true }).click();
    await expect(app.main.getByRole("button", { name: `Start spot ${i + 2}`, exact: true })).toBeEnabled();
  }
}

test("a film of five spots", async ({ app, backend, page }) => {
  await app.open({ ...ADA, sample: "wafer 07", view: "four_point" });
  await app.main.getByRole("combobox", { name: "Film" }).selectOption("circle");
  await app.setField("Diameter", "50.8");
  await app.setField("Thickness", "200 nm");
  await app.setField("Current", "1 mA");
  await fiveSpots(app, backend, [80.2, 80.9, 79.6, 80.4, 82.3]);
  await picture(page, "four_point_film");
});

test.describe("a film on glass", () => {
  test.use({ instrument: { ohms: 22.4, noise: 1.2e-3, clock: CLOCK } });

  test("a square of 25 mm, read both ways at five places", async ({ app, backend, page }) => {
    await app.open({ ...ADA, sample: "film 3", view: "four_point" });
    await app.main.getByRole("combobox", { name: "Film" }).selectOption("square");
    await app.setField("Side", "25");
    await app.setField("Thickness", "150 nm");
    await app.setField("Current", "1 mA");
    await app.main.getByRole("button", { name: "More", exact: true }).click();
    await app.field("Read at +I and −I").click();
    await app.main.getByRole("button", { name: "Less", exact: true }).click();
    // The four away from the middle read high by about their edge effect.
    await fiveSpots(app, backend, [22.4, 22.78, 22.86, 22.71, 22.9]);
    // It says so of the last; the table and the drawing say it of each.
    await app.main.getByRole("button", { name: "Seen" }).click();
    await picture(page, "four_point_square");
  });
});

test("a constant voltage, and the current over time", async ({ app, backend, page }) => {
  await app.open({ ...ADA, sample: "film 3", view: "source_v" });
  await app.startRun();
  await app.measureMore(5);
  await settling(app, backend, 680, 668);
  await picture(page, "source_running");
});

test("what a ready-made test presets, and why", async ({ app, page }) => {
  await app.open({ ...ADA, sample: "R-17" });
  await app.openTest("Standard-resistor check");
  await page.getByRole("button", { name: /preset settings$/ }).click();
  await expect(app.dialog).toContainText("What it does not do");
  await picture(page, "test_presets");
});

test.describe("the lamp", () => {
  test.use({ deviceScaleFactor: 2 });

  const lamp = (app: App, name: string) => app.runBar.locator("[data-edge]").first().screenshot({ path: join(SCREENSHOTS, `lamp_${name}.png`) });

  test("off, on, and on above 30 V", async ({ app }) => {
    await app.open({ ...ADA, sample: "film 3", view: "source_v" });
    await expect(app.runBar).toContainText(/read back [\d:]+\s*Off/);
    await lamp(app, "off");
    await app.startRun();
    await app.measureMore(3);
    await lamp(app, "on");
    await app.stop();
    await expect(app.startButton).toBeEnabled();
    await app.setField("Voltage", "60 V");
    await app.startRun();
    await app.answerPrompt("Turn on 60 V");
    await app.measureMore(3);
    await lamp(app, "above");
  });

  test("not connected", async ({ app, page }) => {
    await page.route("**/instruments/identify", (route) => route.fulfill({ status: 503, json: { detail: "no answer" } }));
    await app.open(ADA);
    await expect(app.runBar).toContainText("Not connected");
    await lamp(app, "not_connected");
  });

  test("another ResistaMet has the instrument", async ({ app }, testInfo) => {
    await app.open(ADA);
    await expect(app.runBar).toContainText(/read back [\d:]+\s*Off/);
    // Its locks are in the same home, as for two programs of one person.
    const other = new Backend(testInfo.outputPath("backend"));
    await other.start();
    await other.call("POST", "/session/start", { mode: "resistance", username: "Ada", sample_name: "film 9" });
    await expect(app.runBar).toContainText(/by another ResistaMet\s*On/);
    await lamp(app, "in_use");
    await other.close();
  });

  test("an output nobody knows of", async ({ app, backend }) => {
    await app.open({ ...ADA, sample: "film 3" });
    await app.startRun();
    await app.measureMore(2);
    await backend.restart();
    await expect(app.main).toContainText("may still be on");
    await lamp(app, "unknown");
  });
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
