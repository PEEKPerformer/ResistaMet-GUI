import { expect, test } from "./harness/test.ts";

test("an I-V sweep of a resistor gives its resistance on screen and every point on disk", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.goTo("I-V sweep");
  await app.setField("Stop", "0.5 V");
  await app.setField("Step", "50 mV");
  await app.startRun();
  await expect(app.badge("Done")).toBeVisible();

  // 0 to 0.5 V in 50 mV steps, both ends included, on the simulated 100 Ω.
  await expect(app.main).toContainText(/Points\s*11/);
  await expect(app.main).toContainText(/Fit R\s*100\.0 Ω/);
  const file = await backend.dataFile("Ada");
  expect(file.rows).toHaveLength(11);
  expect(file.rows.map((row) => Number(row.V_source))).toEqual([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((i) => expect.closeTo(i * 0.05, 6)));
  for (const row of file.rows) expect(Number(row.I_meas)).toBeCloseTo(Number(row.V_source) / 100, 8);
});

test("a sweep the instrument cannot do says why it ended", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "sweep" });
  // 0 to 1 V in 0.1 mV steps: more points than the instrument stores.
  await app.setField("Step", "0.1 mV");
  await app.startRun();
  await app.expectEnded("configure failed");
  await expect(app.main).toContainText("more than the instrument's 2500");
});
