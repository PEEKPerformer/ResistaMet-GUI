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

test("a mark is made at once and can be labelled afterwards", async ({ app, backend, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.measureMore(2);
  await page.keyboard.press("m");
  await app.measureMore(3);
  await page.keyboard.press("l");
  await page.keyboard.type("tip lifted");
  await page.keyboard.press("Enter");
  await app.measureMore(2);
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
  await expect(app.main).toContainText(/Output on, up to [\d.]+ V/);
  await page.keyboard.press("Control+7");
  await expect(app.main.getByText("Files", { exact: true })).toBeVisible();
  await expect(app.main).toContainText("Voltage source run on film 3");
  await app.stop();
  await expect(app.main).not.toContainText("Voltage source run on film 3");
});
