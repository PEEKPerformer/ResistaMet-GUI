import { silencedToday } from "./harness/backend.ts";
import { expect, test } from "./harness/test.ts";

// The simulated resistor is 100 Ω.

test("a source held at its limit shows bounds, on the display, in the result and in the file", async ({ app, backend }) => {
  await backend.addOperator("Ada");
  // 5 V would draw 50 mA.
  await backend.call("PATCH", "/profiles/Ada", { measurement: { vsource_voltage: 5, vsource_current_compliance: 0.01 } });
  await app.open({ operator: "Ada", sample: "film 3", view: "source_v" });
  await app.startRun();
  await app.measureMore(2);
  await expect(app.main).toContainText(/≥ 10\.\d+ mA/);
  await expect(app.main).toContainText(/The 10\smA limit is holding the output/);
  await expect(app.main).toContainText(/The sample is under\s500\sΩ/);
  await expect(app.main).not.toContainText(/over range/i);
  // 100 Ω at 10 mA has 1 V on it: the 5 V that are set are not there.
  await expect(app.runBar).toContainText(/On\s*≤ 5\.\d+ V/);
  await expect(app.main.getByRole("img", { name: /Output on\. At most 5\.\d+.V/ })).toBeVisible();
  await app.stop();
  await app.expectEnded("user stop");
  await expect(app.result).toContainText(/≥ 10\.\d+ mA/);
  await expect(app.result).toContainText("every reading was at the limit");
  await app.goTo("Results");
  await expect(app.result).toContainText(/≥ 10\.\d+ mA/);
  await expect(app.result).not.toContainText("no reading");
  const { rows, footer } = await backend.dataFile("Ada");
  expect(new Set(rows.map((row) => row.compliance))).toEqual(new Set(["I_COMP"]));
  expect(footer["statistics.n"]).toBe("0");
});

test("a current source shows the voltage it needs, with the instrument's uncertainty", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "source_i" });
  await app.startRun();
  await app.measureMore(3);
  await app.stop();
  await app.expectEnded("user stop");
  // 1 mA through 100 Ω.
  await expect(app.result.getByRole("heading", { name: "Voltage" })).toBeVisible();
  await expect(app.result).toContainText(/100\.\d+ ± 0\.\d+ mV/);
  const { footer } = await backend.dataFile("Ada");
  expect(Number(footer["statistics.v.mean"])).toBeCloseTo(0.1, 6);
});

test("a run asked to stop by itself does, and says so", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "source_v" });
  await app.setField("Stop after", "0.05");
  await app.startRun();
  await expect(app.main).toContainText(/for 3\ss/);
  await expect(app.result).toContainText(/Done after 0:0[34]/);
  expect((await backend.dataFile("Ada")).footer.end_reason).toBe("duration");
});

test("a long log opens with its trace wide, and the instrument is one press away", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "source_v" });
  await app.setField("Stop after", "120");
  await app.startRun();
  await app.measureMore(1);
  const reported = app.main.getByText("Below the limit");
  await expect(reported).toBeHidden();
  await app.main.getByRole("button", { name: "Instrument" }).click();
  await expect(reported).toBeVisible();
  await app.stop();
});

test("a voltage that can hurt is named beside Start, before it is asked about", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "source_v" });
  await app.setField("Voltage", "40");
  await expect(app.main).toContainText(/40\sV on the leads, touch threshold 30\sV\. Asks before it turns on\./);
});

test("a rate the settings cannot reach is said before the run, not found out from it", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "source_v" });
  await app.setField("Rate", "100");
  await expect(app.main).toContainText(/Reads at about [\d.]+\sHz\./);
  await app.setField("Rate", "1");
  await expect(app.main).not.toContainText("Reads at about");
  await expect(app.startButton).toBeEnabled();
});

test("a long name beside 60 V is not cut into at its first letter", async ({ app, backend, page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { vsource_voltage: 60, ...silencedToday(60) } });
  await app.open({ operator: "Ada", sample: "PEDOT:PSS on glass, annealed 140 C 15 min, left edge of wafer 12", view: "source_v" });
  await app.startRun();
  // The bar with all it has beside the name.
  await expect(app.runBar).toContainText(/above 30 V.*Elapsed.*Pause/);
  const front = (await app.runBar.getByText(/^PEDOT:PSS/).last().boundingBox())!;
  const name = (await app.runBar.locator("dd").first().boundingBox())!;
  expect(front.x).toBeCloseTo(name.x, 0);
  await expect(app.runBar.getByText("wafer 12")).toBeInViewport({ ratio: 0.95 });
});
