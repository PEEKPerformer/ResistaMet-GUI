import { parseDataFile } from "./harness/dataFile.ts";
import { expect, test } from "./harness/test.ts";

test("a resistance run is paused, marked, stopped, and on disk", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.expectMeasuring();
  await app.measureMore(3);

  await app.pause();
  await app.resume();
  await app.mark();
  await app.measureMore(3);
  await app.stop();
  await app.expectEnded("user stop");
  const onScreen = await app.samples();

  // The simulated resistor is 100 Ω.
  await expect(app.result).toContainText(/100\.\d+ ± 0\.\d+ Ω/);
  const file = await backend.dataFile("Ada");
  expect(Number(file.footer["statistics.r.mean"])).toBeCloseTo(100, 6);
  expect(file.header).toMatchObject({ user: "Ada", sample: "film 3", mode: "resistance" });
  expect(file.footer).toMatchObject({ end_reason: "user_stop", total_samples: String(onScreen) });
  expect(file.rows).toHaveLength(onScreen);
  for (const row of file.rows) expect(Number(row.R_ohm)).toBeCloseTo(100, 6);
  expect(file.rows.map((row) => row.event).filter((event) => event !== "")).toEqual(["MARK"]);
});

test("a mark is made at once and can be labelled afterwards", async ({ app, backend, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.measureMore(2);
  await page.keyboard.press("m");
  await app.measureMore(3);
  await page.keyboard.press("l");
  await page.keyboard.type("tip lifted");
  await page.keyboard.press("Enter");
  // In the file, not by the count on screen, which is some readings behind: a
  // label that no reading follows is in the end block and in no row.
  await expect.poll(async () => (await backend.dataFile("Ada")).rows.some((row) => row.event?.startsWith("tip lifted"))).toBe(true);
  await app.stop();
  await app.expectEnded("user stop");

  const { rows } = await backend.dataFile("Ada");
  const marked = rows.filter((row) => row.event !== "");
  expect(marked.map((row) => row.event)[0]).toBe("MARK");
  // The label is on a later row and names the time of the mark's.
  const at = Number(marked[0]?.elapsed_s).toFixed(3);
  expect(marked[1]?.event).toBe(`tip lifted (mark at ${at} s)`);
});

test("the run bar is on every view, and says a paused run has its output on", async ({ app, page }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "source_v" });
  await app.startRun();
  await app.expectMeasuring();
  await app.pause();
  await page.keyboard.press("Control+7");
  await expect(app.page.getByRole("searchbox", { name: "Search runs" })).toBeVisible();
  await expect(app.runBar).toContainText("Paused, output on");
  await expect(app.runBar).toContainText(/Voltage source\s*film 3/);
  await app.stop();
  await expect(app.runBar).toContainText(/Output, read back \d/);
});

const FIXED = { res_auto_range: false, res_measurement_type: "2-wire", res_test_current: 1e-3, res_voltage_compliance: 5 };

test("the next sample is one name and Enter away, and starts without the last one's number", async ({ app, backend, page }) => {
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { ...FIXED, settling_time: 2 } });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.measureMore(2);
  await app.stop();
  await app.expectEnded("user stop");
  await expect(app.result).toContainText("film 3");
  await expect(app.sample).toHaveValue("film 4");
  await expect(app.sample).not.toBeFocused();

  // A click selects it: typing replaces it.
  await app.sample.click();
  await page.keyboard.type("film 9");
  await expect(app.sample).toHaveValue("film 9");
  await expect(app.startButton).toBeEnabled();
  await page.keyboard.press("Enter");
  await expect(app.main).toContainText("settling");
  await expect(app.result).toBeHidden();
  await expect(app.main).toContainText("no reading");
  await expect(app.main).not.toContainText("100.0");
  await app.measureMore(1);
  await app.stop();
  await app.expectEnded("user stop");
  expect((await backend.dataFiles("Ada")).map((name) => name.replace(/^\d+_/, ""))).toEqual(["film_3_R_1.00mA.csv", "film_9_R_1.00mA.csv"]);
});

test("a name counts up on the screen it was measured on, after a result, and stays the sample's on the others", async ({ app, backend }) => {
  await backend.connectSample(100);
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: FIXED });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.measureMore(2);
  await app.stop();
  await expect(app.sample).toHaveValue("film 4");
  await app.goTo("I-V sweep");
  await expect(app.sample).toHaveValue("film 3");
  await app.goTo("Resistance");
  await expect(app.sample).toHaveValue("film 4");

  // Open leads: every reading is at the limit, and film 4 is still to be measured.
  await backend.connectSample(1e8);
  await app.startRun();
  await app.measureMore(2);
  await app.stop();
  await expect(app.main.getByRole("region", { name: /today's samples/ })).toContainText(/film 4.*at the limit/i);
  await expect(app.sample).toHaveValue("film 4");
});

test("a sample that is measured on two screens has its next name on both", async ({ app, backend }) => {
  await backend.connectSample(100);
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: FIXED });
  await app.open({ operator: "Ada", sample: "film 1" });
  await app.startRun();
  await app.measureMore(2);
  await app.stop();
  await expect(app.sample).toHaveValue("film 2");
  await app.goTo("I-V sweep");
  await expect(app.sample).toHaveValue("film 1");
  await app.startRun();
  await expect(app.sample).toHaveValue("film 2");
  await app.goTo("Resistance");
  await expect(app.sample).toHaveValue("film 2");
});

test("the next name does not wait for the list of runs", async ({ app, backend, page }) => {
  await backend.connectSample(100);
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: FIXED });
  await app.open({ operator: "Ada", sample: "film 1" });
  // A data folder that does not answer.
  await page.route(/\/runs\?/, () => undefined);
  await app.startRun();
  await app.measureMore(2);
  await app.stop();
  await expect(app.startButton).toBeEnabled();
  await page.keyboard.press("Enter");
  await app.measureMore(2);
  await app.stop();
  expect((await backend.dataFiles("Ada")).map((name) => name.replace(/^\d+_/, ""))).toEqual(["film_1_R_1.00mA.csv", "film_2_R_1.00mA.csv"]);
});

test("in auto range the display says the current that is set is not the one that goes", async ({ app, backend }) => {
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { ...FIXED, res_auto_range: true } });
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.main).toContainText("The instrument picks the current by range.");
  await expect(app.main).toContainText(/Not used: 1\smA, 5\sV/);
  await expect(app.main.getByRole("textbox", { name: "Current" })).toBeHidden();

  await app.main.getByRole("radio", { name: "Fixed" }).check({ force: true });
  await expect(app.main).toContainText(/1\smA\s*up\sto\s5\sV/);
  await app.startRun();
  await app.measureMore(1);
  await app.stop();
  await app.expectEnded("user stop");
  expect((await backend.dataFile("Ada")).header["params.auto_range"]).toBe("false");
});

test("what is said beside Start comes later than the fields, and moves none of them", async ({ app, backend, page }) => {
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { ...FIXED, res_auto_range: true } });
  let answer = (): void => undefined;
  const asked = new Promise<void>((resolve) => (answer = resolve));
  await page.route("**/settings/resolve", async (route) => {
    await asked;
    await route.continue();
  });
  await app.open({ operator: "Ada", sample: "film 3" });
  const fixed = app.main.getByRole("radio", { name: "Fixed" });
  await expect(app.main).toContainText("The instrument picks the current by range.");
  await expect(app.runBar).toContainText("Keithley 2420");
  const before = await fixed.boundingBox();
  answer();
  await expect(app.main).toContainText(/Reads at about [\d.]+\sHz/);
  expect(await fixed.boundingBox()).toEqual(before);
});

test("what is not as in the profile is named, and goes back in one press", async ({ app, backend }) => {
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: FIXED });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.setField("Current", "2");
  await app.main.getByRole("button", { name: "More" }).click();
  await expect(app.main).toContainText("Not as in the profile: current (1 mA)");
  await app.main.getByRole("button", { name: "Back to the profile" }).click();
  await expect(app.field("Current")).toHaveValue("1.000");
  await expect(app.main).not.toContainText("Not as in the profile");
});

test("a cable null is measured, shown, taken off 2-wire readings only, and cleared", async ({ app, backend, page }) => {
  // The simulator's tips cannot be shorted, so what they read is given here.
  const measured = { resistance_ohm: 0.183, test_current_a: 1e-3, measured_at: Date.now() / 1000, measured_by: "Ada", address: "GPIB0::24::INSTR" };
  let asked: unknown = null;
  await page.route("**/instruments/cable-null", async (route) => {
    const headers = { "access-control-allow-origin": "*", "access-control-allow-headers": "*", "access-control-allow-methods": "*" };
    if (route.request().method() === "POST") asked = route.request().postDataJSON();
    await route.fulfill({ headers, json: route.request().method() === "POST" ? measured : { cable_null: null } });
  });
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: FIXED });
  await app.open({ operator: "Ada", sample: "film 3" });
  const inForce = app.main.getByRole("group", { name: "Cable null in force" });
  await expect(inForce).toBeHidden();

  await app.main.getByRole("button", { name: "More" }).click();
  await app.main.getByRole("button", { name: "Measure the leads" }).click();
  // Nothing flows until the tips are said to be shorted.
  await expect(app.main).toContainText("Short the two tips together.");
  expect(asked).toBeNull();
  await app.main.getByRole("button", { name: "Measure the leads" }).click();
  await expect(inForce).toContainText(/Ada, \d\d:\d\d−183\smΩ/);
  expect(asked).toEqual({ username: "Ada", test_current_a: 1e-3 });

  await app.startRun();
  await app.measureMore(1);
  await expect(app.main).toContainText(/less 183\smΩ cable null/);
  await app.stop();
  await app.expectEnded("user stop");
  const file = await backend.dataFile("Ada");
  expect(Number(file.header["params.cable_null_ohm"])).toBe(0.183);
  for (const row of file.rows) expect(Number(row.R_ohm)).toBeCloseTo(99.817, 6);

  await app.main.getByRole("radio", { name: "4-wire" }).check({ force: true });
  await expect(inForce).toContainText("not used in 4-wire");
  await app.startRun();
  await app.measureMore(1);
  await expect(app.main).not.toContainText("cable null");
  await app.stop();
  await app.expectEnded("user stop");
  const [, second] = await backend.dataFiles("Ada");
  const fourWire = parseDataFile(await backend.dataText("Ada", second!));
  expect(Number(fourWire.header["params.cable_null_ohm"])).toBe(0);
  expect(fourWire.header["not_used.cable_null_ohm"]).toContain("0.183 (");
  for (const row of fourWire.rows) expect(Number(row.R_ohm)).toBeCloseTo(100, 6);
  await inForce.getByRole("button", { name: "Clear" }).click();
  await expect(inForce).toBeHidden();
});

test("Enter in a number takes the number and does not start a run", async ({ app, backend, page }) => {
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: FIXED });
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.startButton).toBeEnabled();
  await app.field("Current").click();
  await page.keyboard.type("2");
  await page.keyboard.press("Enter");
  await expect(app.field("Current")).toHaveValue("2.000");
  await expect(app.main).toContainText(/2\smA\s*up\sto\s5\sV/);
  // Long enough for a start to have reached the backend and come back.
  await app.setField("Rate", "5");
  expect((await backend.call("GET", "/session")).run_id).toBeNull();
});

test("a name too long for its place keeps its ending, which tells one wafer from the next", async ({ app, page }) => {
  const film = "PEDOT:PSS on glass, spin coated 3000 rpm 60 s, annealed 140 C 15 min, left edge of wafer 12";
  await page.setViewportSize({ width: 1024, height: 640 });
  await app.open({ operator: "Ada", sample: film });
  await app.startRun();
  await app.measureMore(1);
  // Whole: nothing around it cuts it off. WebKit rounds the edge that cuts to
  // whole pixels, which is up to 4 % of the box; half a letter is 6 %.
  const whole = { ratio: 0.95 };
  await expect(app.runBar.getByText("wafer 12")).toBeInViewport(whole);
  await expect(app.runBar.getByText(/^\d+:\d\d$/)).toBeInViewport(whole);
  await app.stop();
  const today = app.main.getByRole("region", { name: /today's samples/ });
  await expect(today.getByText("wafer 12")).toBeInViewport(whole);
});

test("in the smallest window today's list has the whole of a sample's name", async ({ app, page }) => {
  await page.setViewportSize({ width: 1024, height: 700 });
  await app.open({ operator: "Ada", sample: "wafer 0128-A-01" });
  await app.startRun();
  await app.measureMore(1);
  await app.stop();
  const name = app.main.getByRole("region", { name: /today's samples/ }).getByRole("button").locator("b");
  await expect(name).toContainText("0128-A-01");
  // Cut, a part of it is wider than its box.
  expect(await name.evaluate((shown) => [...shown.querySelectorAll("span")].filter((part) => part.scrollWidth > part.clientWidth + 1).map((part) => part.textContent))).toEqual([]);
});

test("Start stays where it is while More is open", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  const at = await app.startButton.boundingBox();
  await app.main.getByRole("button", { name: "More" }).click();
  await expect(app.field("NPLC")).toBeVisible();
  const now = await app.startButton.boundingBox();
  // Not by as much as a pixel: two rows of fields can end on part of one.
  for (const side of ["x", "y", "width", "height"] as const) expect(Math.abs(now![side] - at![side])).toBeLessThan(1);
});

test("a result that made way for new settings does not come back with the view", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.measureMore(1);
  await app.stop();
  await expect(app.result).toBeVisible();
  await app.setField("Rate", "5");
  await expect(app.result).toBeHidden();
  await app.goTo("Voltage source");
  await app.goTo("Resistance");
  await expect(app.startButton).toBeVisible();
  await expect(app.result).toBeHidden();
});
