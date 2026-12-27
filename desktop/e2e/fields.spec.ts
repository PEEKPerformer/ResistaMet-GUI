import { expect, test } from "./harness/test.ts";

test("a value the backend cannot use is refused at the field and stays out of the run", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.setField("Sampling rate", "5000");
  await expect(app.main).toContainText("Above 100.0 Hz — still 10.00 Hz");
  await app.setField("Sampling rate", "20");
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
  await app.field("Start").focus();
  await app.page.keyboard.press("Tab");
  await app.page.keyboard.type("0.5");
  await app.page.keyboard.press("Tab");
  await expect(app.field("Stop")).toHaveValue("500.0");
});

test("a run cannot start while a field shows a refused value", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.startButton).toBeEnabled();
  await app.setField("Sampling rate", "5000");
  await expect(app.main).toContainText("Above 100.0 Hz");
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
