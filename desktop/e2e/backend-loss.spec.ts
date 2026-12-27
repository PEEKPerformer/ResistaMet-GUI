import { expect, test } from "./harness/test.ts";

test("a backend that dies mid-run is said so, and its readings are on disk", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.expectMeasuring();
  await app.measureMore(5);
  const onScreen = await app.samples();
  await backend.kill();

  await expect(app.main.getByRole("alert")).toContainText(/Lost contact at \d+:\d\d\. Output may still be on/);
  const file = await backend.dataFile("Ada");
  expect(file.rows.length).toBeGreaterThanOrEqual(onScreen);
  expect(file.footer).toEqual({});

  await backend.restart();
  await app.expectConnected();
  await expect(app.main).not.toContainText("Lost contact");
  await expect(app.startButton).toBeEnabled();
});

test("a dead backend's run is not shown as still measuring", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.measureMore(1);
  // The instrument's own word for what it does, not only that no limit holds.
  const sources = app.main.getByRole("listitem").filter({ hasText: "Sources current" });
  await expect(sources).toHaveAttribute("data-state", "reported");
  await backend.kill();
  await expect(app.runBar).toContainText(/Output, was on \d+:\d\d ago/);
  await expect(app.main).toContainText(/last reading, 0:\d\d ago/);
  await expect(app.main).toContainText("nothing since readings stopped");
  // What the instrument had reported is no report any more: the same list is
  // there, and nothing in it is drawn as confirmed.
  await expect(sources).toHaveAttribute("data-state", "asked");
  await expect(app.main.locator('li[data-state="reported"]')).toHaveCount(0);
  // Stop is still offered, and says that it did not get through.
  await app.stop();
  await expect(app.runBar.getByRole("alert")).toContainText("Stop did not get through");
  // That was about a run that is over.
  await backend.start();
  await expect(app.main).toContainText("was cut off");
  await expect(app.runBar).not.toContainText("Stop did not get through");
});

test("after a restart the operator is told the run was cut off", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.expectMeasuring();
  await app.measureMore(2);
  await backend.kill();
  await backend.restart();
  await app.expectConnected();
  await expect(app.startButton).toBeVisible();
  await expect(app.main).toContainText("The Resistance run on film 3 was cut off");
  await expect(app.main).toContainText(/Rows up to then: \S+\.csv/);
  await expect(app.main).toContainText(/Output of \S+ may still be on/);
  // Its numbers are gone with it: the display is the next run's.
  await expect(app.main).not.toContainText(/reading \d/);
});
