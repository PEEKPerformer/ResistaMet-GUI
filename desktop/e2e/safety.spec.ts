import { expect, test } from "./harness/test.ts";
import type { App } from "./harness/app.ts";

async function startAt40V(app: App): Promise<void> {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.goTo("Voltage source");
  await app.setField("Voltage", "40");
  await expect(app.main).toContainText(/40\sV on the leads, touch threshold 30\sV\. Asks before it turns on\./);
  await app.startRun();
  await expect(app.dialog).toContainText("40 V on the leads and on film 3");
  await expect(app.dialog).toContainText("Output is off");
}

test("a run above 30 V that is cancelled at the prompt measures nothing", async ({ app, backend }) => {
  await startAt40V(app);
  // Only an answer closes it.
  await app.page.keyboard.press("Escape");
  await app.page.mouse.click(5, 5);
  await expect(app.dialog).toBeVisible();

  await app.answerPrompt("Do not start");
  await expect(app.startButton).toBeEnabled();
  expect(await backend.dataFiles("Ada")).toEqual([]);
});

test("a run above 30 V measures once it is acknowledged, and asks again next time", async ({ app, backend }) => {
  await startAt40V(app);
  await app.answerPrompt("Turn on 40 V");
  await app.expectMeasuring();
  await app.measureMore(2);
  await app.stop();
  await app.expectEnded("user stop");
  const file = await backend.dataFile("Ada");
  expect(file.rows.length).toBeGreaterThanOrEqual(2);

  await app.startRun();
  await expect(app.dialog).toContainText("40 V on the leads");
});

test("a Stop that does not get through is said beside it, with the question open", async ({ app, backend }) => {
  await startAt40V(app);
  await backend.kill();
  await app.stop();
  await expect(app.runBar.getByRole("alert")).toContainText("Turn the output off at the instrument.");
  await expect(app.dialog).toContainText("40 V on the leads");
});
