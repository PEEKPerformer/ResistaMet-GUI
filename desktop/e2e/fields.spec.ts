import { expect, test } from "./harness/test.ts";

test("a value the backend cannot use is refused at the field and stays out of the run", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.setField("Rate", "5000");
  await expect(app.main).toContainText("Above 100 Hz — still 10.0 Hz");
  await app.setField("Rate", "20");
  await app.startRun();
  await app.measureMore(1);
  await app.stop();
  await app.expectEnded("user stop");
  expect((await backend.dataFile("Ada")).header.sampling_rate_hz).toBe("20.0");
});

test("a number typed over a value in mA is in mA", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.goTo("Current source");
  await expect(app.row("Current")).toContainText("mA");
  await app.setField("Current", "2");
  await expect(app.field("Current")).toHaveValue("2.000");
  await expect(app.row("Current")).toContainText("mA");
});

test("tabbing into a field and typing replaces its value", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.goTo("I-V sweep");
  await app.field("From").focus();
  await app.page.keyboard.press("Tab");
  await app.page.keyboard.type("0.5");
  await app.page.keyboard.press("Tab");
  await expect(app.field("To")).toHaveValue("0.5");
});

test("a number typed after 0.5 V is in volts", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.goTo("Voltage source");
  await app.setField("Voltage", "0.5");
  await app.setField("Voltage", "2");
  await expect(app.row("Voltage")).toContainText(/V$/);
  await expect(app.field("Voltage")).toHaveValue("2.000");
  await expect(app.main).toContainText("2 V");
});

test("a run cannot start while a field shows a refused value", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.startButton).toBeEnabled();
  await app.setField("Rate", "5000");
  await expect(app.main).toContainText("Above 100 Hz");
  await expect(app.startButton).toBeDisabled();
});

test("a click into a field and typing replaces its value, a second click places the cursor", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "source_i" });
  const field = app.field("Current");
  await field.click();
  await app.page.keyboard.type("2");
  await expect(field).toHaveValue("2");
  await field.press("Escape");

  await field.click();
  await field.click();
  await field.press("End");
  await app.page.keyboard.type("5");
  await expect(field).toHaveValue("15");
});

test("a number typed into a field its value has only just reached replaces that value", async ({ app, backend, page }) => {
  // The operator is quicker than the profile: the cursor is in the field first.
  let answer = () => {};
  const held = new Promise<void>((resolve) => (answer = resolve));
  await page.route(`${backend.url}/profiles/Ada`, async (route) => {
    await held;
    await route.continue();
  });
  await app.open({ operator: "Ada", sample: "film 3", view: "sweep" });
  const to = app.field("To");
  await to.click();
  await expect(to).toHaveValue("");
  answer();
  await expect(to).toHaveValue("1");
  await page.keyboard.type("5");
  // Not 15 volts.
  await expect(to).toHaveValue("5");
});
