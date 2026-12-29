// What the lamp, the line beside Start, the notices, the questions and the
// drawings say at one moment has to be one story, whoever changed what last.

import type { Page } from "@playwright/test";
import type { App } from "./harness/app.ts";
import { Backend } from "./harness/backend.ts";
import { expect, test } from "./harness/test.ts";

const READ_OFF = /Output, read back \d[\d:]*\s*Off/;

/** The instrument has been switched off: what the backend then answers. */
const switchedOff = (page: Page) =>
  page.route("**/instruments/identify", (route) =>
    route.fulfill({
      status: 503,
      json: {
        detail: "Nothing answers",
        diagnosis: { address: "GPIB0::24::INSTR", code: "no_answer", detail: "", identity: null, next_step: "Check that the instrument is on.", on_bus: null, title: "Nothing answers at GPIB0::24::INSTR" },
      },
    }),
  );

async function useUnasked(app: App, address: string): Promise<void> {
  await app.openSettings("Instrument");
  await app.box("Address").fill(address);
  await app.main.getByRole("button", { name: "Use without asking" }).click();
}

test.describe("with a second ResistaMet on this PC", () => {
  let other: Backend;
  test.beforeEach(async ({ app }, testInfo) => {
    await app.open({ operator: "Ada", sample: "film 3" });
    await expect(app.runBar).toContainText(READ_OFF);
    other = new Backend(testInfo.outputPath("backend"));
    await other.start();
    await other.call("POST", "/session/start", { mode: "resistance", username: "Ada", sample_name: "film 9" });
    await expect(app.runBar).toContainText(/Output, by another ResistaMet\s*On/);
  });
  test.afterEach(() => other.close());

  test("it is not in the way at an address that it does not use", async ({ app }) => {
    await useUnasked(app, "GPIB0::25::INSTR");
    // A listing would still go over the bus that the other one measures on.
    await expect(app.main.getByRole("button", { name: "Find instruments" })).toBeDisabled();
    await app.goTo("Resistance");
    await expect(app.runBar).toContainText(/GPIB0::25::INSTR\s*Not connected/);
    await expect(app.startButton).toBeEnabled();
    await expect(app.main).not.toContainText("Another ResistaMet");
  });

  test("nobody is told to put the probe down under its output", async ({ app }) => {
    await app.goTo("Four-point probe");
    await expect(app.main).toContainText("Another ResistaMet is using the instrument.");
    await expect(app.main).not.toContainText("Put the probe on the film");
    await other.call("POST", "/session/stop");
    await expect(app.main).toContainText("Put the probe on the film");
  });
});

test("an instrument that answered before and does not now is said to be silent in Settings", async ({ app, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.runBar).toContainText(READ_OFF);
  await switchedOff(page);
  await app.openSettings("Instrument");
  await app.main.getByRole("button", { name: "Ask again" }).click();
  await expect(app.main).toContainText("Nothing answers at GPIB0::24::INSTR");
  await expect(app.main).toContainText("Check that the instrument is on.");
  // Until a run has got there.
  await app.goTo("Resistance");
  await app.startRun();
  await app.measureMore(1);
  await app.stop();
  await expect(app.runBar).toContainText(READ_OFF);
  await app.openSettings("Instrument");
  await expect(app.main).toContainText("Keithley 2420");
  await expect(app.main).not.toContainText("Nothing answers");
});

test("beside Not connected no instrument is named, neither after another address nor after a reload", async ({ app, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.runBar).toContainText("Keithley 2420");
  await page.reload();
  // With its address: before the settings are read Connect leads to them.
  await expect(app.runBar).toContainText(/GPIB0::24::INSTR\s*Not connected/);
  await expect(app.runBar).not.toContainText("Keithley");
  await app.runBar.getByRole("button", { name: /Connect/ }).click();
  await expect(app.runBar).toContainText("Keithley 2420");
  await useUnasked(app, "GPIB0::25::INSTR");
  await expect(app.runBar).toContainText(/GPIB0::25::INSTR\s*Not connected/);
  await expect(app.runBar).not.toContainText("Keithley");
});

test.describe("an output that somebody has turned on", () => {
  test.use({ instrument: { outputOn: true } });

  test("is said to be on in one notice, and in none once it is off", async ({ app }) => {
    await app.open({ operator: "Ada", sample: "film 3" });
    await expect(app.main).toContainText("may still be on");
    await expect(app.main).toContainText("It is not known what turned it on.");
    await app.main.getByRole("button", { name: "Turn it off" }).click();
    await expect(app.runBar).toContainText(READ_OFF);
    await expect(app.main).not.toContainText(/output is on|may still be on/);
  });
});

test.describe("with an instrument that takes its time", () => {
  test.use({ instrument: { readingS: 3 } });

  test("the lamp says On while the leads are measured", async ({ app }) => {
    await app.open({ operator: "Ada", sample: "film 3" });
    await expect(app.runBar).toContainText(READ_OFF);
    await app.main.getByRole("button", { name: "More" }).click();
    await app.main.getByRole("button", { name: "Measure the leads" }).click();
    await app.main.getByRole("button", { name: "Measure the leads" }).click();
    await expect(app.main.getByRole("button", { name: "Measuring the leads" })).toBeVisible();
    // At once: it is over before the status is next looked at.
    await expect(app.runBar).toContainText(/Output\s*On/, { timeout: 1000 });
    // On another view too, which knows nothing of the key that was pressed.
    await app.goTo("Four-point probe");
    await expect(app.runBar).toContainText(/Output\s*On/, { timeout: 500 });
    await expect(app.main).not.toContainText("Put the probe on the film", { timeout: 500 });
    await expect(app.runBar).toContainText(READ_OFF);
    await expect(app.startButton).toBeEnabled();
  });
});

test.describe("on a film of 100 MΩ", () => {
  test.use({ instrument: { ohms: 1e8 } });

  test("the finder's question calls the output off for as long as that is known", async ({ app, backend, page }) => {
    await backend.addOperator("Ada");
    await backend.call("PATCH", "/profiles/Ada", { measurement: { fpp_autoselect_current: true } });
    await app.open({ operator: "Ada", sample: "film 3", view: "four_point" });
    await app.startRun();
    const question = page.getByRole("alertdialog");
    await expect(question).toContainText("Output is off.");
    await backend.kill();
    await expect(app.runBar).toContainText("Unknown");
    await expect(question).not.toContainText("Output is off.");
    await expect(question).toContainText("An output may still be on: check the front panel.");
  });
});

test("nobody is told to move the leads once the output is no longer known to be off", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "vdp" });
  await app.startRun();
  await app.measureWiring(1);
  await app.goTo("Results");
  await expect(app.dialog).toContainText("connect Force HI");
  await expect(app.dialog).toContainText("Output is off.");
  await backend.kill();
  await expect(app.dialog).toContainText("An output may still be on: check the front panel.");
  await expect(app.dialog).not.toContainText("connect Force HI");
});

test("a run whose events do not get here is not drawn with its output off", async ({ app, backend, page }) => {
  await page.routeWebSocket(/events/, (socket) => socket.close());
  await app.open({ operator: "Ada", sample: "film 3" });
  await backend.call("POST", "/session/start", { mode: "resistance", username: "Ada", sample_name: "film 3" });
  await expect(app.runBar).toContainText(/Output.*On/);
  await app.main.getByRole("radio", { name: "Circuit" }).check({ force: true });
  await expect(app.main.getByRole("img", { name: /^Output on\./ })).toBeVisible();
});

test("a sweep that was open while the instrument was asked is held to that model", async ({ app, backend, page }) => {
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { sweep_measurement_type: "4-wire", sweep_stop: 40, sweep_step: 10 } });
  let answer = (): void => undefined;
  const asked = new Promise<void>((resolve) => (answer = resolve));
  await page.route("**/instruments/identify", async (route) => {
    await asked;
    await route.continue();
  });
  const opened = app.open({ operator: "Ada", sample: "film 3", view: "sweep" });
  // Of the whole family, while nobody knows which one it is.
  const checked = await page.waitForResponse((response) => response.url().endsWith("/settings/resolve"));
  expect((await checked.json()).hazard.voltage_v).toBe(1100);
  answer();
  await opened;
  await expect(app.runBar).toContainText("Keithley 2420");
  // What a 2420's protection allows: the number that the question will have.
  await expect(app.main).toContainText(/Up to 48\sV on the leads if a sense lead comes off/);
});

test("a start that was refused is no news once a run is going, and one run is not started for somebody else", async ({ app, backend, page }) => {
  await backend.addOperator("Bo");
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { res_measurement_type: "4-wire", res_auto_range: false } });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await expect(app.runBar).toContainText(/On\s*[\d.]+ mV/);
  await backend.press("2-wire");
  const again = app.main.getByRole("button", { name: "Start film 3 again" });
  await expect(again).toBeVisible();

  await page.route("**/session/start", (route) => route.fulfill({ status: 409, json: { detail: "The bus is taken." } }), { times: 1 });
  await again.click();
  await expect(app.main).toContainText("The bus is taken.");
  // It would be filed under Ada.
  await app.selectOperator("Bo");
  await expect(app.main).toContainText("Stopped: the instrument reports 2-wire.");
  await expect(again).toBeHidden();
  // Nor is Ada's sample Bo's.
  await expect(app.sample).toHaveValue("");
  await app.nameSample("film 4");
  await app.startRun();
  await app.measureMore(1);
  await expect(app.main).not.toContainText("The bus is taken.");
});
