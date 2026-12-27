import type { App } from "./harness/app.ts";
import { expect, test } from "./harness/test.ts";

const ADA = { operator: "Ada", sample: "contact 7", view: "sweep" } as const;
const result = (app: App) => app.main.getByRole("region", { name: "Result" });
const curve = (app: App) => app.main.getByRole("img", { name: /I-V sweep/ });
/** The text beside Start: what it will do, or why it is off. */
const besideStart = (app: App) => app.main.getByRole("form", { name: "Settings" });
const numbers = (rows: Record<string, string>[], column: string) => rows.map((row) => Number(row[column]));

test("a resistor's sweep gives its resistance on screen, every point on disk, and the next name", async ({ app, backend }) => {
  await app.open(ADA);
  await app.setField("To", "0.5 V");
  await app.setField("Points", "11");
  await expect(besideStart(app)).toContainText("50 mV steps");
  await app.startRun();

  await expect(result(app)).toContainText("100.00 Ω");
  await expect(result(app)).toContainText("straight line through 11 points, contact 7");
  const file = await backend.dataFile("Ada");
  await expect(result(app)).toContainText(/contact_7\S+\.csv/);
  // 0 to 0.5 V in 50 mV steps, both ends included, on the simulated 100 Ω.
  expect(numbers(file.rows, "V_source")).toEqual([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((k) => expect.closeTo(k * 0.05, 6)));
  for (const row of file.rows) expect(Number(row.I_meas)).toBeCloseTo(Number(row.V_source) / 100, 8);

  // The next sample is offered, and Enter in its name starts it.
  await expect(app.sample).toHaveValue("contact 8");
  await expect(app.sample).toBeFocused();
  await expect(app.startButton).toBeEnabled();
  await app.page.keyboard.press("Enter");
  await expect.poll(() => backend.dataFiles("Ada")).toHaveLength(2);
});

test("± sweeps as far below zero as above, there and back", async ({ app, backend }) => {
  await app.open(ADA);
  await app.main.getByRole("button", { name: "Same range below zero as above" }).click();
  await app.setField("Sweep to ±", "200 mV");
  await app.setField("Points", "5");
  await app.main.getByRole("button", { name: "More" }).click();
  await app.main.getByRole("radio", { name: "Up and back" }).check({ force: true });
  await app.startRun();
  await expect(result(app)).toContainText("Up against back");
  const there = [-0.2, -0.1, 0, 0.1, 0.2];
  expect(numbers((await backend.dataFile("Ada")).rows, "V_source")).toEqual([...there, ...[...there].reverse()].map((v) => expect.closeTo(v, 6)));
});

test("two ends typed alike stay two fields", async ({ app }) => {
  await app.open(ADA);
  await expect(app.field("To")).toHaveValue("1.000");
  await app.setField("From", "-1 V");
  await expect(app.field("From")).toHaveValue("-1.000");
  await expect(app.field("To")).toBeFocused();
  await expect(app.main.getByRole("button", { name: "Same range below zero as above" })).toHaveAttribute("aria-pressed", "false");
});

test("a step that does not divide the range is said before Start, as the instrument then takes it", async ({ app, backend }) => {
  await app.open(ADA);
  await app.main.getByRole("button", { name: "More" }).click();
  await app.setField("Step", "0.3 V");
  await expect(besideStart(app)).toContainText(/333\.3\smV steps.*300\smV does not divide the span/);
  await app.startRun();
  await expect(result(app)).toBeVisible();
  // To the 50 µV the 2420 sets a 2 V output to.
  expect(numbers((await backend.dataFile("Ada")).rows, "V_source")).toEqual([0, 1 / 3, 2 / 3, 1].map((v) => expect.closeTo(v, 3)));
});

test("auto zero and the averaging filter are set beside NPLC and are in the file", async ({ app, backend }) => {
  await app.open(ADA);
  await app.main.getByRole("button", { name: "More" }).click();
  await app.main.getByRole("radiogroup", { name: "Auto zero" }).getByRole("radio", { name: "Off" }).check({ force: true });
  await app.setField("Filter count", "3");
  await app.startRun();
  await expect(result(app)).toBeVisible();
  const { header } = await backend.dataFile("Ada");
  expect([header["params.auto_zero"], header["filter.enabled"], header["filter.count"]]).toEqual(["off", "true", "3"]);

  await app.main.getByRole("button", { name: "Back to the profile" }).click();
  await expect(app.field("Filter count")).toHaveValue("5");
});

test("more points than the instrument stores keep Start off, and say so", async ({ app, backend }) => {
  await app.open(ADA);
  await app.setField("Points", "2501");
  await expect(besideStart(app)).toContainText("2501 points are more than the instrument's 2500");
  await expect(app.startButton).toHaveAttribute("aria-disabled", "true");
  await app.setField("Points", "2500");
  await expect(app.startButton).not.toHaveAttribute("aria-disabled", "true");
  expect(await backend.dataFiles("Ada")).toEqual([]);
});

test("the sweep before this one lies behind it until it is switched off", async ({ app }) => {
  await app.open(ADA);
  await app.startRun();
  await expect(curve(app)).toHaveAccessibleName(/contact 7/);
  await expect(app.sample).toHaveValue("contact 8");
  await app.startRun();
  await expect(result(app)).toContainText("contact 8");

  // Behind it is the other one, not this one's own file.
  const today = app.main.getByRole("region", { name: "Sweeps, today's samples" });
  await expect(today.locator("li[data-current=true]")).toContainText("contact 8");
  await expect(curve(app)).toHaveAccessibleName(/Behind it: contact 7\.$/);
  const draw = today.getByRole("button", { name: /Draw contact 7/ });
  await expect(draw).toHaveAttribute("aria-pressed", "true");
  await draw.click();
  await expect(curve(app)).not.toHaveAccessibleName(/Behind it/);
});

test("a change of source takes no number along into the other unit", async ({ app, backend }) => {
  await app.open(ADA);
  await app.setField("To", "2 V");
  await app.main.getByRole("button", { name: "More" }).click();
  await app.main.getByRole("radio", { name: "Current" }).check({ force: true });
  await expect(app.main.getByRole("status").filter({ hasText: "Now in amps" })).toBeVisible();
  await expect(app.row("To")).toContainText("mA");
  await expect(app.row("Voltage limit")).toContainText("V");
  await app.startRun();
  await expect(result(app)).toContainText("100.00 Ω");
  const { header } = await backend.dataFile("Ada");
  expect([header["params.source_function"], header["params.stop"], header["params.compliance"]]).toEqual(["current", "0.001", "2.0"]);
});

test("Enter in a number takes the number and does not start the sweep", async ({ app, backend }) => {
  await app.open(ADA);
  await expect(app.startButton).not.toHaveAttribute("aria-disabled", "true");
  const to = app.field("To");
  await to.click();
  await app.page.keyboard.type("2 V");
  await app.page.keyboard.press("Enter");
  await expect(to).toHaveValue("2.000");
  await expect(besideStart(app)).toContainText("50 mV steps");
  expect(await backend.dataFiles("Ada")).toEqual([]);
});

test.describe("with a sample that lets too much through", () => {
  test.use({ instrument: { ohms: 50 } });

  test("points at the limit are counted and left out of the resistance", async ({ app }) => {
    await app.open(ADA);
    // 12.6 mA through 50 Ω is reached at 0.63 V: 0.65 to 1 V are 8 of the points.
    await app.setField("Current limit", "12.6 mA");
    await app.startRun();
    await expect(result(app)).toContainText(/At the limit\s*8 of 21/);
    await expect(result(app)).toContainText("50.000 Ω");
    await expect(curve(app)).toHaveAccessibleName(/\b8 at the limit/);
    // The record draws it from its file with the same plot.
    await app.goTo("Results");
    await app.main.getByRole("button", { name: "contact 7", exact: true }).click();
    await expect(curve(app)).toHaveAccessibleName(/Voltage sweep 0\sto\s1\sV, limit\s12\.6\smA\. 21 points, .* 8 at the limit/);
  });

  test("a sweep that never leaves the limit has no resistance and says why", async ({ app }) => {
    await app.open(ADA);
    await app.setField("From", "0.5 V");
    await app.setField("Current limit", "1 mA");
    await app.startRun();
    await expect(result(app)).toContainText(/Every point is at the 1\smA limit/);
    await expect(result(app).getByRole("button", { name: "Copy value" })).toBeHidden();
  });
});

test.describe("a profile that stops at the limit", () => {
  test.use({ instrument: { ohms: 5 } });

  test("is told before Start what a sweep makes of that, and is not swept back", async ({ app, backend }) => {
    await backend.addOperator("Ada");
    await backend.call("PATCH", "/profiles/Ada", { measurement: { stop_on_compliance: true, sweep_direction: "up_down" } });
    await app.open(ADA);
    await expect(app.main).toContainText('A sweep leg cannot be cut short: "Stop at the limit" only skips the leg back.');
    await app.startRun();
    await expect(app.main).toContainText("Stopped at the limit, as this profile asks");
    await expect(app.runBar.getByRole("button", { name: "Pause" })).toHaveCount(0);
    const file = await backend.dataFile("Ada");
    expect(file.footer.end_reason).toBe("compliance_stop");
    // The way out, whole, and not the way back.
    expect(file.rows).toHaveLength(21);
  });
});

test.describe("with an instrument that takes its time", () => {
  test.use({ instrument: { readingS: 0.55 } });

  test("the wait is counted down, and Stop keeps the leg that was measured", async ({ app, backend }) => {
    // The delay is for the backend's timing model, which has to know of it too.
    await backend.addOperator("Ada");
    await backend.call("PATCH", "/profiles/Ada", { measurement: { sweep_delay: 0.5 } });
    await app.open(ADA);
    await app.setField("Points", "13");
    await app.main.getByRole("button", { name: "More" }).click();
    await app.main.getByRole("radio", { name: "Up and back" }).check({ force: true });
    await app.startRun();

    await expect(app.main.getByRole("timer")).toHaveText(/about 0:\d\d left/);
    await expect(app.main).toContainText("Stop acts when a leg ends: the output stays on until then.");
    await expect(app.runBar).toContainText("On");
    await app.stop();
    await expect(app.runBar).toContainText("This leg cannot be interrupted");
    await expect(app.runBar).toContainText(/Output off in about \d\s?s/);
    await expect(app.runBar).toContainText(/Output, off in about \d\s?s/);
    await expect(app.main.getByRole("timer")).toHaveText(/about 0:0\d left of this leg/);

    // One leg, on screen and in the file, and the output read back as off.
    await expect(result(app)).toContainText("straight line through 13 points");
    await expect(result(app)).toContainText("Stopped");
    await expect(curve(app)).toHaveAccessibleName(/13 points/);
    await expect(app.runBar).toContainText("Off");
    const file = await backend.dataFile("Ada");
    expect(file.rows).toHaveLength(13);
    expect(file.footer.end_reason).toBe("user_stop");
  });
});

test("a sweep that could not make its file says so and keeps the sample's name", async ({ app, backend }) => {
  await app.open(ADA);
  // A folder inside a file: nothing can be written there.
  await backend.call("PATCH", "/profiles/Ada", { file: { data_directory: "config.json/data" } });
  await app.startRun();
  await expect(app.main.getByRole("alert")).toContainText("no file was made");
  await expect(app.sample).toHaveValue("contact 7");
});
