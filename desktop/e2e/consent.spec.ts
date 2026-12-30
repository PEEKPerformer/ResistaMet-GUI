// Nothing turns the output on but a press that was meant to: not a second
// Enter, not a click that was on its way to something else, not a word that
// lost its field.

import type { App } from "./harness/app.ts";
import { silencedToday, type Backend } from "./harness/backend.ts";
import { recordedRun } from "./harness/recordedRuns.ts";
import { expect, test } from "./harness/test.ts";

// 60 V through it is 60 µA, far from the limit.
test.use({ instrument: { ohms: 1e6 } });

const stopKey = (app: App) => app.runBar.getByRole("button", { name: /^Stop/ });
const files = (backend: Backend) => backend.dataFiles("Ada");
const state = async (backend: Backend): Promise<string> => (await backend.call("GET", "/session")).state;

/** 60 V, and a profile that is not asked about it again today. */
async function at60V(app: App, backend: Backend): Promise<void> {
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { vsource_voltage: 60, ...silencedToday(60) } });
  await app.open({ operator: "Ada", sample: "film 3", view: "source_v" });
  await app.startRun();
  await expect(app.runBar).toContainText(/On\s*60\.\d+ V/);
}

/** No run has begun by the time one would have. */
async function staysOff(app: App, backend: Backend, runs: number): Promise<void> {
  await expect(app.runBar).toContainText(/Output, read back \d/);
  await expect(app.startButton).not.toHaveAttribute("aria-disabled", "true");
  // Stop with nothing to stop asks the instrument, which is no run but takes a
  // moment. A run would still be going: none of these ends by itself.
  await expect.poll(() => state(backend)).toBe("idle");
  expect(await files(backend)).toHaveLength(runs);
}

test("Enter on Stop is Stop, however often", async ({ app, backend, page }) => {
  await at60V(app, backend);
  await stopKey(app).focus();
  for (const gap of [400, 120, 120, 250, 250]) {
    await page.keyboard.press("Enter");
    await page.waitForTimeout(gap);
  }
  await staysOff(app, backend, 1);
  await expect(stopKey(app)).toBeFocused();
  await page.keyboard.press("Enter");
  await staysOff(app, backend, 1);
});

test("Start is not ready the moment a run is over, and a deliberate Enter then repeats it with the next name", async ({ app, backend, page }) => {
  await at60V(app, backend);
  await app.stop();
  await expect(app.startButton).toHaveAttribute("aria-disabled", "true");
  await app.startButton.click({ force: true });
  await page.keyboard.press("Enter");
  await staysOff(app, backend, 1);
  await expect(app.sample).toHaveValue("film 4");
  // Pressed twice, it is one run.
  await page.keyboard.press("Enter");
  await page.keyboard.press("Enter");
  await expect(app.runBar).toContainText(/On\s*60\.\d+ V/);
  await app.stop();
  await staysOff(app, backend, 2);
  await app.startButton.click();
  await expect.poll(() => files(backend)).toHaveLength(3);
  expect((await files(backend)).filter((name) => /film_[345]/.test(name))).toHaveLength(3);
});

test("the rest of a mark's label starts nothing when the run ends under it", async ({ app, backend, page }) => {
  await at60V(app, backend);
  await app.measureMore(3);
  await page.keyboard.press("m");
  await page.keyboard.press("l");
  await page.keyboard.type("tip lif");
  await backend.call("POST", "/session/stop");
  await staysOff(app, backend, 1);
  await page.keyboard.type("ted");
  await page.keyboard.press("Enter");
  await staysOff(app, backend, 1);
  await expect(app.sample).toHaveValue("film 4");
});

test("Enter held down is one press", async ({ app, backend, page }) => {
  await app.open({ operator: "Ada", sample: "contact 7", view: "sweep" });
  await expect(app.startButton).not.toHaveAttribute("aria-disabled", "true");
  await app.sample.focus();
  for (let i = 0; i < 100; i++) {
    await page.keyboard.down("Enter");
    await page.waitForTimeout(33);
  }
  await page.keyboard.up("Enter");
  await expect(app.result).toBeVisible();
  await staysOff(app, backend, 1);
});

test("a voltage question that comes up under the pointer is not answered by the click on its way", async ({ app, backend, page }) => {
  const now = Math.floor(Date.now() / 1000);
  await backend.leaveRuns("Ada", Array.from({ length: 14 }, (_, i) => recordedRun({ sample: `run ${i}`, at: now - 100 * i })));
  await app.open({ operator: "Ada", sample: "film 3", view: "results" });
  await backend.call("PATCH", "/profiles/Ada", { agent_limits: { max_voltage_v: 60 } });
  const agent = await backend.asAgent();
  const ask = () => agent("POST", "/session/start", { mode: "source_v", sample_name: "film 9", username: "Ada", overrides: { vsource_voltage: 60 } });
  await ask();
  const on = app.dialog.getByRole("button", { name: "Turn on 60 V" });
  const { x, y, width, height } = (await on.boundingBox())!;
  await app.answerPrompt("Do not start");
  await expect.poll(() => state(backend)).toBe("idle");

  // Somebody going through the list, at eight clicks a second.
  await ask();
  await on.waitFor();
  const until = Date.now() + 1100;
  while (Date.now() < until) {
    await page.mouse.click(x + width / 2, y + height / 2);
    await page.waitForTimeout(120);
  }
  expect(await state(backend)).toBe("awaiting_prompt");
  // It is an answer once it has been there to be read.
  await on.click();
  await expect(app.runBar).toContainText("On");
});

test("a word that was being typed when an agent's run began marks nothing", async ({ app, backend, page }) => {
  await app.open({ operator: "Ada", sample: "film", view: "resistance" });
  const agent = await backend.asAgent();
  await app.sample.click();
  await page.keyboard.type(" alu");
  await agent("POST", "/session/start", { mode: "resistance", sample_name: "agent film", username: "Ada", overrides: {} });
  await app.measureMore(3);
  await page.keyboard.type("minium mm l");
  // Nor a letter later, before the person has been in the run bar.
  await page.keyboard.press("Escape");
  await page.keyboard.press("m");
  await expect(app.runBar.getByRole("textbox")).toHaveCount(0);
  await app.runBar.getByText("agent film").click();
  await page.keyboard.press("m");
  await expect(app.runBar.getByRole("textbox")).toBeVisible();
  await app.stop();
  await expect.poll(() => state(backend)).toBe("idle");
  const [file] = await files(backend);
  expect((await backend.dataText("Ada", file!)).match(/MARK/g)).toHaveLength(1);
});

test("a name typed where there was none is one Enter away from its run", async ({ app, backend, page }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "resistance" });
  await expect(app.startButton).toBeEnabled();
  await app.nameSample("");
  await app.sample.pressSequentially("A3");
  await page.keyboard.press("Enter");
  await expect(app.runBar).toContainText("On");
  expect(await files(backend)).toEqual([expect.stringContaining("_A3_")]);
});

/** Type over a number and leave the field open, as somebody who is about to
 *  press Start. */
async function typeOver(app: App, label: string, text: string): Promise<void> {
  await app.field(label).click();
  await app.page.keyboard.type(text);
}

/** Press where Start is, whatever it looks like. */
async function pressStart(app: App): Promise<void> {
  const { x, y, width, height } = (await app.startButton.boundingBox())!;
  await app.page.mouse.click(x + width / 2, y + height / 2);
}

test("a number typed and Start clicked is one run with that number", async ({ app, backend }) => {
  await at60V(app, backend);
  await app.stop();
  await expect(app.startButton).toBeEnabled();
  await typeOver(app, "Voltage", "59");
  await pressStart(app);
  await expect(app.runBar).toContainText(/On\s*59\.\d+ V/);
  await app.stop();
  await staysOff(app, backend, 2);
});

test("a voltage typed above the silenced one is asked about, also by the click that ends its typing", async ({ app, backend }) => {
  await at60V(app, backend);
  await app.stop();
  await expect(app.startButton).toBeEnabled();
  await typeOver(app, "Voltage", "61");
  await pressStart(app);
  await expect(app.dialog.getByRole("button", { name: "Turn on 61 V" })).toBeVisible();
  await expect(app.runBar).toContainText(/Output, read back [\d:]+\s*Off/);
  expect(await state(backend)).toBe("awaiting_prompt");
  await app.answerPrompt("Do not start");
  await expect.poll(() => state(backend)).toBe("idle");
  expect(await files(backend)).toHaveLength(1);
});

test("a number the check refuses starts nothing, nor does the right one after it", async ({ app, backend, page }) => {
  await app.open({ operator: "Ada", sample: "contact 7", view: "sweep" });
  await app.startRun();
  await expect(app.result).toBeVisible();
  await expect(app.startButton).toBeEnabled();
  await typeOver(app, "Points", "2501");
  await pressStart(app);
  await expect(app.main).toContainText("2501 points are more than the instrument's 2500");
  await typeOver(app, "Points", "21");
  await page.keyboard.press("Tab");
  await staysOff(app, backend, 1);
});

test("Enter twice in a number is not Start", async ({ app, backend, page }) => {
  await at60V(app, backend);
  await app.stop();
  await expect(app.startButton).toBeEnabled();
  await typeOver(app, "Voltage", "61");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Enter");
  await expect(app.field("Voltage")).toHaveValue("61.00");
  await staysOff(app, backend, 1);
});
