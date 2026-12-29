import type { App } from "./harness/app.ts";
import type { Backend } from "./harness/backend.ts";
import { expect, test } from "./harness/test.ts";

const QUICK = { measurement: { sampling_rate: 20, settling_time: 0 } };

async function begin(app: App, backend: Backend, title: string, sample = "R-17"): Promise<void> {
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", QUICK);
  await app.open({ operator: "Ada", sample });
  await app.openTest(title);
}

/** The simulated resistor is 100 Ω. */
async function checkResistor(app: App, nominal: string): Promise<void> {
  await app.setField("Nominal value", nominal);
  await app.setField("Tolerance of the resistor", "0.1");
  await app.setField("Readings", "5");
  await app.startRun();
  await expect(app.dialog).toContainText("Is the resistor connected, with four leads?");
  await app.answerPrompt("Proceed");
  await expect(app.testResult).toContainText(/Pass|Fail/);
}

test("every shipped test opens on its mode's screen, with what it is for and what it presets", async ({ app, backend }) => {
  await backend.addOperator("Ada");
  await app.open({ operator: "Ada", sample: "film 3" });
  const { tests } = await backend.call("GET", "/tests?user=Ada");
  expect(tests.length).toBeGreaterThan(5);
  for (const { definition } of tests) {
    await app.openTest(definition.title);
    await expect(app.main).toContainText(definition.purpose);
    await expect(app.main.getByRole("button", { name: `${Object.keys(definition.fixed).length} preset settings` })).toBeVisible();
    const entered = app.main.getByRole("group", { name: "Entered for the test" });
    for (const { label } of Object.values<{ label: string }>(definition.inputs)) await expect(entered).toContainText(label);
  }
});

test("a resistor check asks for the resistor, ends by itself and gives its verdict with what decides it", async ({ app, backend }) => {
  await begin(app, backend, "Standard-resistor check");
  await expect(app.main).toContainText("Nominal value: enter a value");
  await expect(app.startButton).toHaveAttribute("aria-disabled", "true");
  await checkResistor(app, "100");

  await expect(app.testResult).toContainText("Pass");
  await expect(app.testResult).toContainText(/Deviation .*Ω, limit ±.*Ω/);
  await expect(app.testResult).toContainText("k = 1 times the scatter of the mean");
  await expect(app.testResult).toContainText("It is not a calibration.");
  // Under it, what a plain resistance run would show.
  await expect(app.result).toContainText(/100\.\d+ ± 0\.\d+ Ω/);
  const file = await backend.dataFile("Ada");
  expect(file.header).toMatchObject({ "test.id": "standard_resistor_check", "test.inputs.nominal_ohm": "100.0" });
  expect(file.footer).toMatchObject({ "test_result.verdict": "pass", end_reason: "target_samples" });
  expect(file.rows).toHaveLength(5);
});

test("the instrument's checks are kept as a log, and the run bar says how the last one went", async ({ app, backend }) => {
  await begin(app, backend, "Standard-resistor check");
  await expect(app.runBar).not.toContainText("Checked");
  await checkResistor(app, "100");
  await expect(app.runBar).toContainText(/Checked .*passed/);
  // The same resistor again: its name is not counted up.
  await expect(app.sample).toHaveValue("R-17");
  await checkResistor(app, "120");
  await expect(app.testResult).toContainText("Fail");
  await expect(app.runBar).toContainText(/Checked .*failed/);
  await expect(app.main.getByRole("img", { name: /^2 checks from .*, 1 failed$/ })).toBeVisible();
});

test("a check that is stopped early says so where its verdict would be, and is no pass", async ({ app, backend }) => {
  await begin(app, backend, "Standard-resistor check");
  await app.setField("Nominal value", "100");
  await app.setField("Tolerance of the resistor", "0.1");
  await app.setField("Readings", "5000");
  await app.startRun();
  await app.answerPrompt("Proceed");
  await app.expectMeasuring();
  await app.stop();
  await expect(app.testResult.locator("strong")).toHaveText(/^Stopped at \d+ of 5000$/);
  await expect(app.testResult).not.toContainText("Pass");
  await expect(app.runBar).toContainText(/Checked .*stopped at \d+ of 5000/);
});

test("a preset setting can be changed: it is named before the run, on the result and in the file", async ({ app, backend, page }) => {
  await begin(app, backend, "Resistance over time");
  await app.setField("Window at each end", "0.2");
  await page.getByRole("button", { name: /^3 preset settings/ }).click();
  await expect(app.dialog.getByRole("region", { name: "Preset by this test" })).toContainText("A moving filter carries earlier readings into later ones.");
  await expect(app.dialog.getByRole("region", { name: "Yours to set" })).toBeVisible();
  await app.dialog.getByRole("button", { name: "Change Filter type" }).click();
  await app.dialog.getByRole("radio", { name: "Moving" }).check({ force: true });
  await app.dialog.getByRole("button", { name: "Close" }).click();
  const said = "Departs from the test: Filter type Moving, not Repeat";
  await expect(app.main).toContainText(said);

  await app.startRun();
  await app.measureMore(15);
  await app.stop();
  await expect(app.testResult).toContainText(said);
  const { header } = await backend.dataFile("Ada");
  expect(header).toMatchObject({ "test.departures.filter_type.test": "repeat", "test.departures.filter_type.used": "moving" });

  await app.main.getByRole("button", { name: "Back to the plane" }).click();
  await app.main.getByRole("button", { name: "Put back" }).click();
  await expect(app.main).not.toContainText("Departs from the test");
});

test("strain steps are typed and entered with Enter, one row each, and give the gauge factor", async ({ app, backend, page }) => {
  await backend.connectSample(100);
  await begin(app, backend, "Piezoresistive response");
  await app.setField("Baseline", "0.5");
  await app.setField("Settling after each step", "1");
  await app.startRun();
  await app.measureMore(12);
  const step = app.main.getByRole("form", { name: "Next strain step" });
  await expect(step.getByRole("textbox")).toBeFocused();
  // 100 Ω at rest, 102 Ω at 1 %, 105 Ω at 2 %: with (0, 0), dR/R0 is 0, 0.02 and
  // 0.05. Sxx = 2e-4 and Sxy = 5e-4, so the slope is 2.5; the residuals are
  // 1/600, -1/300 and 1/600, so its standard error is sqrt(1/12) = 0.29.
  // 20 is typed for 2 and withdrawn: with it the slope would be a tenth of that.
  for (const [percent, ohms] of [["1", 102], ["20", 105], ["2", 105]] as const) {
    await page.keyboard.type(percent);
    await expect(step.getByRole("button", { name: /^Record/ })).toHaveText(`Record strain = ${percent} %`);
    // The second press finds an empty field.
    await page.keyboard.press("Enter");
    await page.keyboard.press("Enter");
    await expect(step.getByRole("list")).toContainText(`${percent} %`);
    if (percent === "20") {
      await step.getByRole("button", { name: "Step 2, 20 %" }).click();
      await step.getByRole("button", { name: "Withdraw 20 %" }).click();
      await expect(step.getByRole("button", { name: "Step 2, 20 %, withdrawn" })).toBeDisabled();
      await expect(step.getByRole("textbox")).toBeFocused();
      continue;
    }
    // Within the settling time, whose rows are left out; then past it.
    await backend.connectSample(ohms);
    await app.measureMore(35);
  }
  await expect(app.testResult).toContainText("Gauge factor");
  await expect(app.testResult).toContainText("so far");
  await app.stop();

  await expect(app.testResult).not.toContainText("so far");
  await expect(app.testResult).toContainText("2.50 ± 0.29");
  await expect(app.testResult).toContainText("standard error of the slope");
  await expect(app.main).toContainText("r² of the fitted line");
  const file = await backend.dataFile("Ada");
  expect(file.rows.map((row) => row.event).filter(Boolean)).toEqual(["strain = 1 %", "strain = 20 %", "step 2 withdrawn: strain = 20 %", "strain = 2 %"]);
  expect(file.footer["test_result.step_strain_pct"]).toBe("[1.0, 2.0]");
  expect(Number(file.footer["test_result.value"])).toBeCloseTo(2.5, 3);
  await expect(app.testResult).toContainText("Without a withdrawn step: 20 %");

  // Afterwards, in Results. Without 2 % the slope is 0.02 / 0.01.
  await app.goTo("Results");
  await app.main.getByRole("button", { name: "Step 3, 2 %" }).click();
  await app.main.getByRole("button", { name: "Withdraw 2 %" }).click();
  await expect(app.result).toContainText("2 steps withdrawn");
  await expect(app.result).toContainText("2.000");
  await app.main.getByRole("button", { name: "Count 2 % again" }).click();
  await expect(app.result).toContainText("2.50 ± 0.29");
  expect(await backend.dataFile("Ada")).toEqual(file);
});

test("a plain resistance run is not the test's, nor the test's a plain one", async ({ app, backend }) => {
  await begin(app, backend, "Resistance over time");
  await app.startRun();
  await app.measureMore(2);
  await expect(app.runBar).toContainText(/Resistance over time\s*R-17/);
  await app.goTo("Resistance");
  await expect(app.main).toContainText("The Resistance over time run has to end first.");
  await app.stop();
  await expect(app.runBar).toContainText(/Output, read back \d/);
  await expect(app.result).toBeHidden();
  await app.startRun();
  await app.measureMore(2);
  await app.stop();
  await app.expectEnded("user stop");
  await expect(app.testResult).toBeHidden();
  await app.openTest("Resistance over time");
  await expect(app.result).toBeHidden();
});

test("the van der Pauw test is measured wiring by wiring, and its result is not said twice", async ({ app, backend }) => {
  await begin(app, backend, "Van der Pauw (F76)", "film 3");
  await app.startRun();
  for (let n = 1; n <= 4; n++) await app.measureWiring(n);
  await expect(app.testResult).toContainText("It does not measure the Hall coefficient.");
  await expect(app.main.getByText("Sheet resistance", { exact: true })).toHaveCount(1);
  const { header, footer } = await backend.dataFile("Ada");
  expect(header["test.id"]).toBe("van_der_pauw");
  expect(footer["test_result.value"]).toBe(footer["vdp_result.sheet_resistance"]);
});

test("the I-V check shows the sweep's own curve and figures, and a manual sweep's not at all", async ({ app, backend }) => {
  await backend.addOperator("Ada");
  await app.open({ operator: "Ada", sample: "film 3", view: "sweep" });
  await app.startRun();
  await expect(app.result).toBeVisible();
  await app.openTest("I-V / contact check");
  await expect(app.result).toBeHidden();

  await app.startRun();
  await expect(app.testResult).toContainText("It gives no pass or fail.");
  await expect(app.result).toContainText("Non-linearity");
  const files = await backend.dataFiles("Ada");
  expect(files).toHaveLength(2);
  const { runs } = await backend.call("GET", "/results/runs?user=Ada&test=iv_contact_check");
  expect(runs).toHaveLength(1);
  // The sample is 100 Ω.
  expect(runs[0].figure.value).toBeCloseTo(100, 3);
  await app.goTo("I-V sweep");
  await expect(app.result).toBeHidden();
});

test("a test this window has never heard of is in the rail and runs", async ({ app, backend, page }) => {
  await begin(app, backend, "Resistance over time");
  // Saved by somebody else, on another window.
  await backend.addOperator("Ben");
  const saved = await backend.call("POST", "/tests", {
    username: "Ben",
    title: "Foam under load",
    shared: true,
    based_on: { id: "resistance_over_time" },
    settings: { sampling_rate: 25 },
    inputs: { window_s: 0.1 },
  });
  await page.reload();
  await app.openTest("Foam under load");
  await expect(app.field("Rate")).toHaveValue("25.0");
  await app.startRun();
  await app.measureMore(10);
  await app.stop();
  await expect(app.result).toBeVisible();
  await expect(app.testResult).toContainText("Change in resistance");
  const { header, footer } = await backend.dataFile("Ada");
  expect(header).toMatchObject({ "test.id": saved.definition.id, "test.definition": saved.hash });
  expect(footer["test_result.valid"]).toBe("true");
});

test("the values of a screen are saved as one's own test, then as its next version, renamed and taken off", async ({ app, backend }) => {
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { ...QUICK.measurement, res_auto_range: false } });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.setField("Current", "2m");
  await app.saveAsTest("Thick films");
  await expect(app.main).toContainText(/2\smA\s*up\sto/);

  await app.setField("Current", "3m");
  await app.main.getByRole("button", { name: "Save as a test" }).click();
  await app.dialog.getByRole("button", { name: "Save as version 2" }).click();
  await expect(app.dialog).toBeHidden();
  const { tests } = await backend.call("GET", "/tests?user=Ada");
  expect(tests[0]).toMatchObject({ scope: "personal", saved_by: "Ada", definition: { title: "Thick films", version: 2, open: { res_test_current: { suggested: 0.003 } } } });

  await app.rail.getByRole("button", { name: "All tests" }).click();
  await expect(app.main.getByRole("row", { name: /Thick films/ })).toContainText(/saved by Ada on/);
  await app.main.getByRole("button", { name: "Rename Thick films" }).click();
  await app.main.getByRole("textbox", { name: "Name" }).fill("Anneal series");
  await app.main.getByRole("button", { name: "Rename", exact: true }).click();
  await expect(app.railEntry("Anneal series")).toBeVisible();
  await expect(app.railEntry("Thick films")).toBeHidden();
  // The same list, in Settings.
  await app.openSettings("Tests");
  const off = app.main.getByRole("button", { name: "Take Anneal series off the list" });
  // In sight, beside the longest of the shipped tests' purposes.
  await expect(off).toBeInViewport({ ratio: 1 });
  await off.click();
  await app.main.getByRole("button", { name: "Take off", exact: true }).click();
  await expect(app.railEntry("Anneal series")).toBeHidden();
});

test("with thirty saved tests the rail keeps the last few, the rest are on a page, and the modes stay in reach", async ({ app, backend, page }) => {
  await backend.addOperator("Ada");
  for (let i = 1; i <= 30; i++) {
    await backend.call("POST", "/tests", { username: "Ada", title: `Recipe ${i}`, mode: "resistance", settings: { sampling_rate: 5 } });
  }
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.rail.getByRole("button", { name: /^Recipe/ })).toHaveCount(4);
  await app.rail.getByRole("button", { name: "All tests, 26 more" }).click();
  await app.main.getByRole("textbox", { name: "Search" }).fill("recipe 7");
  await app.main.getByRole("button", { name: "Recipe 7", exact: true }).click();
  await expect(app.railEntry("Recipe 7")).toHaveAttribute("aria-current", "page");
  // In the smallest window the tests scroll by themselves, to the one that is
  // open, and the modes are there.
  await page.setViewportSize({ width: 1024, height: 640 });
  await page.reload();
  for (const entry of ["Resistance", "Voltage source", "Current source", "Four-point probe", "I-V sweep", "van der Pauw", "Results"]) {
    await expect(app.railEntry(entry)).toBeInViewport({ ratio: 1 });
  }
  // Scrolled into view by a script, which WebKit does to the nearest whole pixel.
  await expect(app.railEntry("Recipe 7")).toBeInViewport({ ratio: 0.98 });
});

test("with scroll bars that take room the four-point test's screen stands still", async ({ app, backend, page }) => {
  // As on Windows. On a Mac, and headless, they lie over the page.
  await page.addInitScript(() => {
    document.addEventListener("DOMContentLoaded", () => {
      const sheet = new CSSStyleSheet();
      sheet.replaceSync("* { scrollbar-width: auto !important } *::-webkit-scrollbar { width: 15px }");
      document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
    });
  });
  await backend.addOperator("Ada");
  await app.open({ operator: "Ada", sample: "film 3" });
  for (const [width, height] of [[1280, 800], [1440, 900]] as const) {
    await page.setViewportSize({ width, height });
    await app.openTest("Film sheet resistance (four-point)");
    await expect(app.startButton).toBeEnabled();
    const places = await app.main.getByRole("button", { name: "Map", exact: true }).evaluate(async (key) => {
      const seen = new Set<number>();
      for (let frame = 0; frame < 30; frame += 1) {
        await new Promise(requestAnimationFrame);
        seen.add(key.getBoundingClientRect().y);
      }
      return [...seen];
    });
    expect(places).toHaveLength(1);
    await app.goTo("Resistance");
  }
});
