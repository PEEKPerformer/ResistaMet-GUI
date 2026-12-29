import type { App } from "./harness/app.ts";
import { expect, test } from "./harness/test.ts";

/** Every wiring reads V/I = 100 Ω on the simulator, where van der Pauw's
 *  equation has the closed form Rs = (π / ln 2) · 100 Ω = 453.24 Ω/sq. */
const RS = (Math.PI / Math.LN2) * 100;

const step = (app: App) => app.main.getByRole("heading", { level: 2 }).first();
const measure = (app: App) => app.main.getByRole("button", { name: /^Measure/ });
const result = (app: App) => app.main.getByRole("region", { name: "Result" });

async function atTheBench(app: App, sample = "film 3"): Promise<void> {
  await app.open({ operator: "Ada", sample, view: "vdp" });
  await expect(app.main).toContainText("First wiring");
}

test("four wirings, told as moves of the leads, give a sheet resistance", async ({ app, backend }) => {
  await atTheBench(app);
  await app.startRun();
  await expect(step(app)).toHaveText("Connect the four leads");
  await expect(app.runBar).toContainText("Off");
  await app.measureWiring(1);

  await expect(step(app)).toHaveText("Move every lead one corner counter-clockwise");
  const leads = app.main.getByRole("listitem").filter({ hasText: /^(Force|Sense) (HI|LO)/ });
  // Not only told to go off: the instrument has said so.
  await expect(app.runBar).toContainText(/read back [\d:]+\s*Off/);
  // From F76's V 21,34 to its V 32,41.
  for (const [lead, from, to] of [["Force HI", 2, 3], ["Force LO", 1, 2], ["Sense HI", 3, 4], ["Sense LO", 4, 1]] as const) {
    await expect(leads.filter({ hasText: lead }).getByLabel(`from contact ${from} to contact ${to}`)).toBeVisible();
  }
  const voltages = app.main.getByRole("region", { name: "Voltages" });
  await expect(voltages.getByRole("row").filter({ hasText: "V 21,34" })).toContainText("100.00 mV");
  await expect(voltages.getByRole("row").filter({ hasText: "V 12,34" })).toContainText("−100.00 mV");

  for (const wiring of [2, 3, 4]) await app.measureWiring(wiring);
  await expect(result(app)).toContainText("453.2");
  await expect(result(app)).toContainText("needs thickness");
  await expect(result(app)).toContainText(/A against B\s*0.00 %\s*F76 limit 10 %/);
  await expect(app.main).not.toContainText(/homogen/i);
  // Ready for the next one: its name is there, and Enter starts.
  await expect(app.sample).toHaveValue("film 4");
  await expect(app.startButton).toBeEnabled();
  await expect(app.startButton).toHaveAttribute("aria-keyshortcuts", "Enter");

  const file = await backend.dataFile("Ada");
  expect(file.header).toMatchObject({ user: "Ada", sample: "film 3" });
  expect(file.rows.map((row) => row.group)).toEqual(["A", "A", "B", "B"]);
  expect(Number(file.footer["vdp_result.sheet_resistance"])).toBeCloseTo(RS, 2);
});

test("a double press cannot say that leads were moved", async ({ app, backend }) => {
  await atTheBench(app);
  await app.startRun();
  await expect(measure(app)).toBeEnabled();
  await app.page.keyboard.press("Enter");
  await expect(app.wiring(1)).toContainText("Ω");
  // The second press lands on the next question, the moment it is there.
  await expect(step(app)).toHaveText(/^Move every lead/);
  await app.page.keyboard.press("Enter");
  await measure(app).click({ force: true });
  await expect(measure(app)).toBeEnabled();
  await expect(app.wiring(2)).not.toContainText("Ω");
  expect((await backend.dataFile("Ada")).rows).toHaveLength(1);
  // Nor does Enter on another key.
  await app.main.getByRole("button", { name: "Retake wiring 1" }).focus();
  await app.page.keyboard.press("Enter");
  await expect(step(app)).toHaveText("Put the leads on wiring 1 as drawn");
  expect((await backend.dataFile("Ada")).rows).toHaveLength(1);
});

test("a wiring measured again replaces its reading, and the file keeps both", async ({ app, backend }) => {
  await atTheBench(app);
  await app.startRun();
  await app.measureWiring(1);
  await app.measureWiring(2);

  await app.main.getByRole("button", { name: "Retake wiring 1" }).click();
  // The leads may have been moved to wiring 3 already: no move is told.
  await expect(step(app)).toHaveText("Put the leads on wiring 1 as drawn");
  await expect(app.main.getByLabel(/^from contact/)).toHaveCount(0);
  await app.main.getByRole("button", { name: /^Measure again/ }).click();
  await expect(app.main).toContainText("Wiring 1 measured again.");
  await expect(step(app)).toHaveText("Move every lead to the opposite corner");
  await app.measureWiring(3);
  await app.measureWiring(4);

  await expect(result(app)).toContainText("453.2");
  const file = await backend.dataFile("Ada");
  expect(file.rows.map((row) => [row.geometry, row.replaces_row])).toEqual([
    ["Geometry 1 of 4", ""],
    ["Geometry 2 of 4", ""],
    ["Geometry 1 of 4", "1"],
    ["Geometry 3 of 4", ""],
    ["Geometry 4 of 4", ""],
  ]);
  expect(file.footer.replaced_rows).toBe("1");
});

test("a reading that is the limit is asked for again, and never looks like a result", async ({ app, backend }) => {
  await atTheBench(app);
  // 60 mA through 100 Ω needs 6 V of the 5 V there are.
  await app.setField("Current", "60 mA");
  await app.startRun();
  await measure(app).click();
  await expect(step(app)).toHaveText("Check wiring 1 and measure it again");
  await expect(app.main).toContainText(/At V\s21,34, V\s12,34 the voltage limit was reached: those readings are the 5 V limit/);
  await expect(app.main.getByRole("row").filter({ hasText: "V 21,34" })).toContainText("at the voltage limit");
  // Less than the 60 mA flowed, so V / I is only a bound.
  await expect(app.wiring(1)).toContainText("≥ 83.3 Ω");
  for (const wiring of [2, 3, 4]) {
    await app.main.getByRole("button", { name: /^Keep .* and go on$/ }).click();
    await expect(app.main.getByText(`wiring ${wiring} of 4`)).toBeVisible();
    await measure(app).click();
    await expect(step(app)).toHaveText(`Check wiring ${wiring} and measure it again`);
  }
  await app.main.getByRole("button", { name: /^Keep/ }).click();

  await expect(app.main).toContainText("No result for film 3");
  await expect(app.main).toContainText(/at V\s21,34, .*the voltage limit was reached/i);
  await expect(result(app)).toHaveCount(0);
  await expect(app.main.getByText(/Ω\/sq/)).toHaveCount(0);
  // The same sample again, not the next.
  await expect(app.sample).toHaveValue("film 3");
  expect((await backend.dataFile("Ada")).footer["vdp_result.valid"]).toBe("false");
});

test("the wiring waits while other views and the settings are open, and after a reload", async ({ app }) => {
  await atTheBench(app);
  await app.startRun();
  await app.measureWiring(1);
  await expect(step(app)).toHaveText(/^Move every lead/);

  await app.goTo("Results");
  // Said on the view that is open, without answering it.
  await expect(app.dialog).toContainText("Output is off.");
  await app.dialog.getByRole("button", { name: "Open van der Pauw" }).click();
  await expect(step(app)).toHaveText("Move every lead one corner counter-clockwise");
  await expect(app.wiring(1)).toContainText("Ω");

  await app.page.reload();
  await expect(step(app)).toHaveText("Move every lead one corner counter-clockwise");
  await expect(app.wiring(1)).toContainText("Ω");
  for (const wiring of [2, 3, 4]) await app.measureWiring(wiring);
  await expect(result(app)).toContainText("453.2");
});

test("Abort asks once there is a reading, Stop never does, and both say what was kept", async ({ app, backend }) => {
  await atTheBench(app);
  await app.startRun();
  await app.measureWiring(1);
  await app.main.getByRole("button", { name: "Abort" }).click();
  await expect(app.dialog).toContainText("Wiring 1 is in the file.");
  await app.dialog.getByRole("button", { name: "Go on" }).click();
  await app.measureWiring(2);
  await app.main.getByRole("button", { name: "Abort" }).click();
  await app.dialog.getByRole("button", { name: "Abort" }).click();
  await expect(app.main).toContainText("Stopped");
  await expect(app.main).toContainText("Wirings 1 and 2 are in the file.");
  const file = await backend.dataFile("Ada");
  expect(file.rows).toHaveLength(2);
  expect(file.footer.end_reason).toBe("user_stop");

  // The voltage of the next run is said beside the last one's readings too.
  await app.setField("Voltage limit", "60 V");
  // As far as a 2420 goes when a sense lead is off: no protection of it is above 60 V.
  await expect(app.main).toContainText("Up to 63 V on the leads you move.");
  await app.setField("Voltage limit", "5 V");
  await expect(app.main).not.toContainText("on the leads you move");
  await app.startRun();
  await expect(step(app)).toHaveText("Connect the four leads");
  await app.stop();
  await expect(app.main).toContainText("Nothing was measured.");
});

test("a thickness is typed in the unit of the film and gives a resistivity", async ({ app, backend }) => {
  await atTheBench(app);
  const thickness = app.main.getByLabel("Thickness");
  await thickness.click();
  // A film's 150 and a wafer's are a thousandfold apart: nobody guesses.
  await thickness.pressSequentially("150");
  await thickness.press("Tab");
  await expect(app.row("Thickness")).toContainText("Add the unit: 150 nm or 150 µm");
  await expect(app.startButton).toHaveAttribute("aria-disabled", "true");
  await thickness.click();
  await thickness.pressSequentially("150 nm");
  await thickness.press("Tab");
  await expect(app.row("Thickness")).toContainText("nm");
  await app.startRun();
  for (const wiring of [1, 2, 3, 4]) await app.measureWiring(wiring);
  // 453.24 Ω/sq over 150 nm: 6.7985 mΩ·cm.
  await expect(result(app)).toContainText(/Resistivity\s*6\.79\d* ± [\d.]+ mΩ·cm\s*at 150 nm/);
  const file = await backend.dataFile("Ada");
  expect(Number(file.footer["vdp_result.thickness_cm"])).toBe(0.000015);
  expect(Number(file.footer["vdp_result.rho_avg"])).toBeCloseTo(RS * 1.5e-5, 7);
});

test("the bench's cable colours are on the drawing and stay on this PC", async ({ app, backend }) => {
  await atTheBench(app);
  await app.main.getByRole("button", { name: "More" }).click();
  await app.main.getByRole("combobox", { name: "Force HI" }).selectOption("red");
  await app.startRun();
  const lead = app.main.getByRole("listitem").filter({ hasText: "Force HI" });
  await expect(lead).toContainText("red");
  await app.stop();
  await expect(app.startButton).toBeVisible();

  await backend.addOperator("Ben");
  await app.page.reload();
  await app.selectOperator("Ben");
  await app.main.getByRole("button", { name: "More" }).click();
  await expect(app.main.getByRole("combobox", { name: "Force HI" })).toHaveValue("red");
  await expect(app.main.getByRole("combobox", { name: "Force LO" })).toHaveValue("");
});

test("all eight voltages are in sight in the smallest window", async ({ app }) => {
  await app.page.setViewportSize({ width: 1024, height: 640 });
  await atTheBench(app);
  await app.startRun();
  await app.measureWiring(1);
  const rows = app.main.getByRole("region", { name: "Voltages" }).getByRole("row");
  await expect(rows).toHaveCount(8);
  await expect(rows.last()).toBeInViewport({ ratio: 1 });
});

test("in a low window all four leads stand clear of the wirings under them", async ({ app, page }) => {
  // What is left of 1920 x 1080 at 150 % under Windows' own bars.
  await page.setViewportSize({ width: 1280, height: 640 });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openTest("Van der Pauw (F76)");
  // The strip has its full height once the settings have been checked.
  await expect(app.startButton).toBeEnabled();
  const last = (await app.main.getByRole("listitem").filter({ hasText: "Sense LO" }).boundingBox())!;
  expect(last.y + last.height).toBeLessThanOrEqual((await app.wiring(1).boundingBox())!.y + 1);
});

test("the lamp does not say On before the first wiring has been measured", async ({ app }) => {
  await atTheBench(app);
  await expect(app.startButton).toBeEnabled();
  const said = await app.runBar.evaluateHandle((bar) => {
    const lines: string[] = [];
    new MutationObserver(() => lines.push(bar.querySelector('[role="status"]')!.textContent!)).observe(bar, { subtree: true, childList: true, characterData: true });
    return lines;
  });
  await app.startRun();
  await expect(app.main.getByText("wiring 1 of 4")).toBeVisible();
  const before = await said.jsonValue();
  expect(before).toContain("Instrument connecting");
  expect(before).not.toContain("Output on");
  await app.measureWiring(1);
  expect(await said.jsonValue()).toContain("Output on");
});
