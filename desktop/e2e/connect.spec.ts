// Whether the instrument is there, from the first minute: the window asks once
// when it opens, and after that a person does, at the lamp.

import type { Page } from "@playwright/test";
import { Backend } from "./harness/backend.ts";
import { expect, test } from "./harness/test.ts";

/** The identify requests of the page so far. */
function asked(page: Page): string[] {
  const seen: string[] = [];
  page.on("request", (request) => {
    if (request.url().endsWith("/instruments/identify")) seen.push(request.postData() ?? "");
  });
  return seen;
}

test("the instrument is asked once at the start, and the lamp is then no key", async ({ app, backend, page }) => {
  const questions = asked(page);
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.runBar).toContainText(/Output, read back \d[\d:]*\s*Off/);
  await expect(app.runBar.getByRole("button", { name: /Connect|Off/ })).toHaveCount(0);
  expect(questions).toEqual([JSON.stringify({ address: "GPIB0::24::INSTR" })]);
  expect((await backend.call("GET", "/session")).output_may_be_on).toEqual([]);
});

test("an instrument that is off is no alarm, and is asked again only by a press on the lamp", async ({ app, backend, page }) => {
  const questions = asked(page);
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { gpib_address: "GPIB0::5::INSTR" } });
  await app.open({ operator: "Ada", sample: "film 3" });
  const lamp = app.runBar.getByRole("button", { name: /GPIB0::5::INSTR\s*Not connected\s*Connect/ });
  await expect(lamp).toBeVisible();
  await expect(app.runBar).toContainText(/Asked [\d:]+\s*Nothing answers\s*What to check/);
  await expect(app.main.getByRole("alert")).toHaveCount(0);
  await expect(app.startButton).toBeEnabled();
  // Left alone, over more than one look at the status.
  for (let look = 0; look < 2; look += 1) await page.waitForResponse((response) => response.url().endsWith("/session"));
  expect(questions).toHaveLength(1);

  // From the keyboard, and the focus stays on it.
  await lamp.focus();
  await page.keyboard.press("Enter");
  await expect.poll(() => questions.length).toBe(2);
  await expect(lamp).toBeFocused();
  await expect(app.runBar).toContainText(/Asked [\d:]+\s*Nothing answers\s*What to check/);

  // What is wrong is one press away.
  await app.runBar.getByRole("button", { name: "What to check" }).click();
  await expect(app.main.getByRole("heading", { level: 1, name: "Instrument" })).toBeVisible();
  await expect(app.main).toContainText("No answer");
  await expect(app.main).toContainText("Check that the instrument is on");
  expect(questions).toHaveLength(2);

  await app.box("Address").fill("GPIB0::24::INSTR");
  await app.main.getByRole("button", { name: "Use without asking" }).click();
  await expect(app.main).not.toContainText("Check that the instrument is on");
  await app.runBar.getByRole("button", { name: /GPIB0::24::INSTR\s*Not connected\s*Connect/ }).click();
  await expect(app.runBar).toContainText(/Output, read back \d[\d:]*\s*Off/);
});

test("a window that opens on a run asks nothing", async ({ app, backend, page }) => {
  const questions = asked(page);
  await backend.addOperator("Ada");
  await backend.call("POST", "/session/start", { username: "Ada", mode: "resistance", sample_name: "film 3" });
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.runBar).toContainText(/On\s*[\d.]+ V/);
  await app.stop();
  await expect(app.runBar).toContainText(/Output, read back \d/);
  expect(questions).toEqual([]);
});

test.describe("an instrument whose output somebody has turned on", () => {
  test.use({ instrument: { outputOn: true } });

  test("is said to have it on, and keeps it until a person decides", async ({ app, backend }) => {
    await app.open({ operator: "Ada", sample: "film 3" });
    await expect(app.main.getByRole("alert")).toContainText("Output of GPIB0::24::INSTR may still be on");
    await expect(app.runBar).toContainText("Unknown");
    await expect(app.runBar.getByRole("button", { name: /Connect/ })).toHaveCount(0);
    expect((await backend.call("GET", "/session")).output_may_be_on).toEqual([{ address: "GPIB0::24::INSTR", since: null }]);
    await app.main.getByRole("button", { name: "Turn it off" }).click();
    await expect(app.runBar).toContainText(/Output, read back \d[\d:]*\s*Off/);
  });
});

test("a second ResistaMet on this PC is said to have the instrument, and its output is not called off", async ({ app }, testInfo) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.runBar).toContainText(/Output, read back \d[\d:]*\s*Off/);
  const other = new Backend(testInfo.outputPath("backend"));
  await other.start();
  try {
    await other.call("POST", "/session/start", { mode: "resistance", username: "Ada", sample_name: "film 9" });
    await expect(app.runBar).toContainText(/Output, by another ResistaMet\s*On/);
    await expect(app.main).toContainText("Another ResistaMet is using the instrument.");
    await other.call("POST", "/session/stop");
    // Off again, but nobody here has seen it: asked for with one press.
    await app.runBar.getByRole("button", { name: /Not connected\s*Connect/ }).click();
    await expect(app.runBar).toContainText(/Output, read back \d[\d:]*\s*Off/);
  } finally {
    await other.close();
  }
});

test("Stop with nothing to stop asks the instrument, and one that is on is an alarm with the way to turn it off", async ({ app, backend, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.runBar).toContainText(/Output, read back \d[\d:]*\s*Off/);
  const questions = asked(page);
  await app.stop();
  await expect(app.runBar).toContainText("Nothing is running.");
  await expect.poll(() => questions.length).toBe(1);
  await expect(app.runBar).toContainText(/Output, read back \d[\d:]*\s*Off/);
  await expect(app.main.getByRole("alert")).toHaveCount(0);

  // A hand at the front panel, which nothing here could have seen.
  await backend.press("output");
  await app.stop();
  await expect(app.main.getByRole("alert")).toContainText("Output of GPIB0::24::INSTR may still be on");
  await expect(app.runBar).toContainText("Unknown");
  await app.main.getByRole("button", { name: "Turn it off" }).click();
  await expect(app.runBar).toContainText(/Output, read back \d[\d:]*\s*Off/);

  // Of a run it is still Stop, and says nothing of nothing.
  await app.startRun();
  await expect(app.runBar).toContainText(/On\s*[\d.]+ V/);
  await expect(app.runBar).not.toContainText("Nothing is running");
  const before = questions.length;
  await app.stop();
  await app.expectEnded("user stop");
  await expect(app.runBar).not.toContainText("Nothing is running");
  expect(questions).toHaveLength(before);
  expect((await backend.dataFile("Ada")).footer.end_reason).toBe("user_stop");
});

test("Stop asks nothing of an instrument that another ResistaMet has", async ({ app, backend, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.runBar).toContainText(/Output, read back \d[\d:]*\s*Off/);
  // Its locks are in the same home, as for two programs of one person.
  const other = new Backend(backend.path());
  await other.start();
  try {
    await other.call("POST", "/session/start", { username: "Ada", mode: "resistance", sample_name: "film 9" });
    await expect(app.runBar).toContainText("by another ResistaMet");
    const questions = asked(page);
    await app.stop();
    await expect(app.runBar).toContainText("Nothing is running here.");
    expect(questions).toEqual([]);
    expect((await other.call("GET", "/session")).state).toBe("running");

    await app.openSettings("Instrument");
    await expect(app.main.getByRole("button", { name: "Ask again" })).toBeDisabled();
    await expect(app.main).toContainText("Another ResistaMet is using the instrument.");
  } finally {
    await other.close();
  }
});
