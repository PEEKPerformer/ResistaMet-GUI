import type { Locator, Page } from "@playwright/test";
import { expect, test } from "./harness/test.ts";
import type { App, Mode } from "./harness/app.ts";

const VIEWS: (Mode | "Results")[] = [
  "Resistance",
  "Voltage source",
  "Current source",
  "Four-point probe",
  "I-V sweep",
  "van der Pauw",
  "Results",
];

const CONTROLS = ["button", "textbox", "spinbutton", "combobox", "switch", "checkbox", "radio"] as const;

/** Controls a screen reader would announce with a role and nothing else. */
async function unnamedControls(page: Page): Promise<string[]> {
  const found: string[] = [];
  for (const role of CONTROLS) {
    for (const control of await page.getByRole(role, { name: /^\s*$/ }).all()) {
      found.push(await control.evaluate((element) => element.outerHTML.slice(0, 160)));
    }
  }
  return found;
}

test("every control in every view and settings section has a name", async ({ app, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  for (const view of VIEWS) {
    await app.goTo(view);
    expect(await unnamedControls(page), view).toEqual([]);
  }
  await app.openSettings("Timing");
  for (const section of await app.sections.getByRole("button").all()) {
    await section.click();
    expect(await unnamedControls(page), (await section.textContent()) ?? "").toEqual([]);
  }
});

test("the mode buttons keep their names in the narrowest window", async ({ app, page }) => {
  await page.setViewportSize({ width: 1024, height: 640 });
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.startButton).toBeEnabled();
  expect(await unnamedControls(page)).toEqual([]);
});

/** Tab right round a dialog, both ways: focus is in it, or on the run bar,
 *  where Stop is never out of reach. */
async function expectFocusStaysIn(dialog: Locator, app: App): Promise<void> {
  const stops = await dialog.or(app.runBar).locator("button, input, select").count();
  let onStop = 0;
  for (const key of ["Tab", "Shift+Tab"]) {
    for (let i = 0; i < stops + 2; i += 1) {
      await app.page.keyboard.press(key);
      const focused = app.page.locator(":focus");
      const inside = await dialog.or(app.runBar).filter({ has: focused }).count();
      expect(inside, `${key} ${i + 1}`).toBe(1);
      if (/^Stop/.test((await focused.textContent()) ?? "")) onStop += 1;
    }
  }
  expect(onStop).toBeGreaterThan(0);
}

test("focus stays in the operator dialog and goes back where it was", async ({ app, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  // The lamp is a button until the instrument has answered, and takes the focus with it.
  await expect(app.runBar).toContainText("Keithley 2420");
  // Opened from the keyboard: Safari gives a clicked button no focus to return.
  const change = app.rail.getByRole("button", { name: "Change operator" });
  await change.focus();
  await page.keyboard.press("Enter");
  await expect(app.dialog).toBeVisible();
  await expectFocusStaysIn(app.dialog, app);
  await page.keyboard.press("Escape");
  await expect(app.dialog).toBeHidden();
  await expect(change).toBeFocused();
});

test("focus stays in the 30 V prompt, and Enter does not energize", async ({ app, page }) => {
  await openSafetyPrompt(app);
  await page.keyboard.press("Enter");
  await expect(app.dialog).toContainText("Output is off");
  await expectFocusStaysIn(app.dialog, app);
});

async function openSafetyPrompt(app: App): Promise<void> {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.goTo("Voltage source");
  await app.setField("Voltage", "40");
  await expect(app.main).toContainText("touch threshold");
  await app.startRun();
  await expect(app.dialog).toContainText("40 V on the leads");
}

test("holding Ctrl shows which digit opens which view, and the digit opens it", async ({ app, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  const results = app.rail.getByRole("button", { name: "Results" });
  await page.keyboard.down("Control");
  const digit = await results.locator("kbd").textContent();
  await page.keyboard.press(`Digit${digit}`);
  await page.keyboard.up("Control");
  await expect(results).toHaveAttribute("aria-current", "page");
  await expect(app.rail.locator("kbd")).toHaveCount(0);
});
