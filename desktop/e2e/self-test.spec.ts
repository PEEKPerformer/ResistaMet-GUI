// The self-test, its log and the yearly reminder, against a simulated instrument.

import { expect, test } from "./harness/test.ts";

test("a resistor tests every range it reaches, and the log keeps it", async ({ app, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Self-test and log");
  await expect(app.main).toContainText("Tests 10 µA to 1 mA and 200 mV to 2 V, 20 V up to 10 V, both ways");
  await expect(app.main).toContainText("Not tested with it: 10 mA, 100 mA, 1 A, 3 A, 60 V.");
  await app.setField("Resistor", "100 Ω");
  // What the one before it bears is not what this one does: a small one could burn.
  await expect(app.main).toContainText("Enter the power it bears");
  await expect(app.main.getByRole("button", { name: "Start the self-test" })).toBeDisabled();
  await app.setField("Power it bears", "0.5 W");
  await app.main.getByRole("button", { name: "Call it 100R-A" }).click();
  await expect(app.main).toContainText("Write 100R-A on it and keep it");
  const start = app.main.getByRole("button", { name: "Start the self-test" });
  await expect(app.main).toContainText("Tests 100 µA to 10 mA");
  await app.main.getByRole("switch", { name: /All four leads/ }).check();
  await expect(app.main).toContainText("with 4-WIRE SENSE HI and LO on it as well");
  await expect(start).not.toHaveAttribute("aria-disabled", "true");
  await start.click();
  await expect(app.main.getByRole("button", { name: /Testing, \d+ of \d+/ })).toBeVisible();
  await expect(app.runBar).toContainText(/On.*Self-test/);
  const result = app.main.getByRole("region", { name: "Result of the self-test" });
  await expect(result).toContainText("Passed.", { timeout: 40_000 });
  await expect(result).toContainText("The resistor reads 100.0 Ω; 100.0 Ω was entered.");
  await expect(result.getByRole("table")).not.toContainText("wrong");
  for (const what of ["Current limit", "Voltage limit", "Four leads"]) await expect(result.getByRole("row", { name: new RegExp(`^${what} right right`) })).toBeVisible();
  const log = app.main.getByRole("table", { name: "Log" });
  await expect(log).toContainText("100R-A, passed: 100 µA to 10 mA and 200 mV to 2 V.");
  await expect(app.main).not.toContainText("Write 100R-A on it");

  // A second one adds to it, and a name that is known brings its values back.
  await expect(app.main).toContainText("Still not tested: 100 mA, 1 A and 20 V. A 10 Ω, 50 W resistor on all four leads reaches them.");
  await app.main.getByRole("button", { name: "Enter it" }).click();
  await expect(app.field("Resistor")).toHaveValue(/^10(\.0+)?$/);
  await expect(app.field("Power it bears")).toHaveValue("");
  await expect(page.getByLabel("Its name, to compare next time")).toHaveValue("");
  await app.main.getByRole("group", { name: "Resistors with a name" }).getByRole("button", { name: "100R-A" }).click();
  await expect(app.field("Resistor")).toHaveValue(/^100(\.0+)?$/);
  await expect(app.field("Power it bears")).toHaveValue(/^(500|0\.5)/);
  await expect(page.getByLabel("Its name, to compare next time")).toHaveValue("100R-A");
  await expect(app.runBar).toContainText("Off");
  await expect(app.runBar).toContainText("self-test passed");

  await page.getByLabel("Add a note").fill("Moved to room 12");
  await app.main.getByRole("button", { name: "Add", exact: true }).click();
  await expect(log.getByRole("row").nth(1)).toContainText("Moved to room 12");
});

test("another resistor than the one entered ends it, and says what it read", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Self-test and log");
  const start = app.main.getByRole("button", { name: "Start the self-test" });
  // 4700 kΩ is more than the field takes: the test may not go by the number before it.
  await app.setField("Resistor", "4700");
  await expect(start).toBeDisabled();
  await app.setField("Resistor", "4.7 kΩ");
  await expect(start).not.toHaveAttribute("aria-disabled", "true");
  await start.click();
  await expect(app.main).toContainText("The resistor reads 100 Ω, and 4.7 kΩ was entered", { timeout: 20_000 });
  await expect(app.main.getByRole("table", { name: "Log" })).toContainText("Nothing yet.");
});

test("Stop ends it, and nothing is kept", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Self-test and log");
  await app.setField("Resistor", "100 Ω");
  await app.setField("Power it bears", "0.5 W");
  const start = app.main.getByRole("button", { name: "Start the self-test" });
  await expect(start).not.toHaveAttribute("aria-disabled", "true");
  await start.click();
  await expect(app.main.getByRole("button", { name: /Testing, [1-9]/ })).toBeVisible({ timeout: 20_000 });
  await app.runBar.getByRole("button", { name: /^Stop/ }).click();
  await expect(start).toBeVisible();
  await expect(app.runBar).toContainText("Off");
  await expect(app.main.getByRole("region", { name: "Result of the self-test" })).toHaveCount(0);
  await expect(app.main.getByRole("table", { name: "Log" })).toContainText("Nothing yet.");
});

test("a range that failed is said beside Start, in words and without a box", async ({ app, page }) => {
  const found = "The self-test of 8 January 2027 found the 1 mA range wrong for negative currents.";
  await page.route("**/settings/resolve", async (route) => {
    const reply = await route.fetch();
    await route.fulfill({ response: reply, json: { ...((await reply.json()) as object), self_test_found: found } });
  });
  await app.open({ operator: "Ada", sample: "film 3" });
  for (const view of ["Current source", "Four-point probe", "van der Pauw", "I-V sweep"] as const) {
    await app.goTo(view);
    await expect(app.main.getByText(found)).toHaveCount(1);
    await expect(app.main.getByRole("button", { name: /^Start/ })).not.toHaveAttribute("aria-disabled", "true");
  }
});

test("once a year it is said, on every view, and one answer is enough", async ({ app, page }) => {
  // A simulated instrument is never due; the real one's record is put in its place.
  let remind = true;
  const asked: unknown[] = [];
  const LAST = { date: "2026-01-08T09:00:00+00:00", user: "Ada", sample: "1k", test: "Self-test", inputs: "", departures: "", headline: "", value: null, unit: "", uncertainty: null, verdict: "pass", valid: true, reason: "", file: "" };
  const record = () => ({ model: "MODEL 2420", serial: "77", last_calibrated: "2009-01-21", last_self_test: LAST, remind, reminders_off: !remind, lines: [] });
  await page.route("**/instruments/record?*", (route) => route.fulfill({ json: record() }));
  await page.route("**/instruments/record/reminder", (route) => {
    asked.push((route.request().postDataJSON() as { answer: string }).answer);
    remind = false;
    return route.fulfill({ json: record() });
  });
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.main).toContainText("A self-test of this 2420 is due");
  await expect(app.main).toContainText("The last one was on Jan 8, 2026");
  await app.main.getByRole("button", { name: "Self-test", exact: true }).click();
  await expect(app.main.getByRole("heading", { name: "Self-test and log" })).toBeVisible();
  await expect(app.main).not.toContainText("is due");
  await app.goTo("Resistance");
  await app.main.getByRole("button", { name: "In a month" }).click();
  await expect(app.main).not.toContainText("is due");
  expect(asked).toEqual(["later"]);
});
