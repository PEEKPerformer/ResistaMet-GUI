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
  await expect(app.main).toContainText("100.00 Ω");
  const file = await backend.dataFile("Ada");
  expect(file.header).toMatchObject({ user: "Ada", sample: "film 3", mode: "resistance" });
  expect(file.footer).toMatchObject({ end_reason: "user_stop", total_samples: String(onScreen) });
  expect(file.rows).toHaveLength(onScreen);
  for (const row of file.rows) expect(Number(row.R_ohm)).toBeCloseTo(100, 6);
  expect(file.rows.map((row) => row.event).filter((event) => event !== "")).toEqual(["MARK"]);
});
