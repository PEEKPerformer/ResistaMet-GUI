import type { Page } from "@playwright/test";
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
  await expect(app.dialog.getByRole("radio", { name: "Ask every time" })).toBeChecked();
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

test("silenced for today at 40 V, a run at 35 V starts and one at 45 V asks", async ({ app }) => {
  await startAt40V(app);
  await app.dialog.getByRole("radio", { name: "Don't ask again today, up to 40 V" }).check();
  await app.answerPrompt("Turn on 40 V");
  await app.expectMeasuring();
  await app.stop();
  await app.expectEnded("user stop");
  await expect(app.main).toContainText(/40\sV on the leads, touch threshold 30\sV\. Will not ask: silenced today, up to 40\sV\./);

  await app.setField("Voltage", "35");
  await expect(app.main).toContainText(/35\sV on the leads.*Will not ask/);
  await app.startRun();
  await app.expectMeasuring();
  await app.stop();
  await app.expectEnded("user stop");

  await app.setField("Voltage", "45");
  await expect(app.main).toContainText(/45\sV on the leads.*Asks before it turns on/);
  await app.startRun();
  await expect(app.dialog).toContainText("45 V on the leads");
});

/** Nobody has been told what the instrument is, so nothing bounds what a lost
 *  sense lead can do: the question the window asks when it opens gets no answer. */
const unidentified = (page: Page) => page.route("**/instruments/identify", (route) => route.fulfill({ status: 503, json: { detail: "no answer" } }));

test("a 4-wire voltage sweep says what a lost sense lead does, and stops asking about that alone", async ({ app, backend }) => {
  await backend.addOperator("Ada");
  // Below 30 V by itself; the 2420 holds it with its protection of 36 V.
  await backend.call("PATCH", "/profiles/Ada", { measurement: { sweep_measurement_type: "4-wire", sweep_stop: 28, sweep_step: 7 } });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.goTo("I-V sweep");
  await app.startRun();
  await expect(app.dialog).toContainText(/V on the leads and on film 3 if a sense lead comes off/);
  await expect(app.dialog).toContainText("The sweep itself stays within 28 V.");
  await app.dialog.getByRole("radio", { name: /^Don't ask about lost sense leads today, up to \d+ V$/ }).check();
  await app.answerPrompt("Turn on 28 V");
  await expect(app.main.getByRole("region", { name: "Result" })).toBeVisible();

  await app.startRun();
  await expect.poll(() => backend.dataFiles("Ada").then((files) => files.length)).toBe(2);

  await app.goTo("Voltage source");
  await app.setField("Voltage", "40");
  await app.startRun();
  await expect(app.dialog).toContainText("40 V on the leads");
});

test("a 4-wire sweep to 40 V silences 40 V, and what a lost sense lead does only for that", async ({ app, backend, page }) => {
  await page.setViewportSize({ width: 1024, height: 700 });
  await unidentified(page);
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { sweep_measurement_type: "4-wire", sweep_stop: 40, sweep_step: 10 } });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.goTo("I-V sweep");
  await app.startRun();
  // The first run after launch: nobody has asked the instrument what it is.
  await expect(app.dialog).toContainText("1100 V");
  const today = "Don't ask again today, up to 40 V, or 1100 V if a sense lead comes off";
  // All of it: what is agreed to is in the last words too.
  await expect(app.dialog.getByText(today)).toBeInViewport({ ratio: 1 });
  await app.dialog.getByRole("radio", { name: today }).check();
  await app.answerPrompt("Turn on 40 V");
  await expect(app.main.getByRole("region", { name: "Result" })).toBeVisible();
  await app.startRun();
  await expect.poll(() => backend.dataFiles("Ada").then((files) => files.length)).toBe(2);

  await app.goTo("Voltage source");
  await app.setField("Voltage", "45");
  await app.startRun();
  await expect(app.dialog).toContainText("45 V on the leads");
  await app.answerPrompt("Do not start");
  await app.openSettings("Voltage warning");
  await expect(app.main).toContainText("Ada is not asked again today, up to 40 V");
  await expect(app.main).toContainText("Ada is not asked about lost sense leads today, up to 1100 V");
});

test("a model that is known bounds what a lost sense lead can do", async ({ app, backend }) => {
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { sweep_measurement_type: "4-wire", sweep_stop: 40, sweep_step: 10 } });
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.runBar).toContainText("Keithley 2420");
  await app.goTo("I-V sweep");
  await app.startRun();
  // A 2420's next protection step over 40 V, not the most of the whole family.
  await expect(app.dialog).toContainText("up to 48 V");
});

test("a Stop that does not get through is said beside it, with the question open", async ({ app, backend }) => {
  await startAt40V(app);
  await backend.kill();
  await app.stop();
  await expect(app.runBar.getByRole("alert")).toContainText("Turn the output off at the instrument.");
  await expect(app.dialog).toContainText("40 V on the leads");
});
