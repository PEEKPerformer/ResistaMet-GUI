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
  const dialog = await app.openSettings("Timing");
  for (const section of await dialog.getByRole("navigation").getByRole("button").all()) {
    await section.click();
    expect(await unnamedControls(page), (await section.textContent()) ?? "").toEqual([]);
  }
});

test.fail("E19: the mode buttons keep their names in the narrowest window", async ({ app, page }) => {
  await page.setViewportSize({ width: 1024, height: 640 });
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.startButton).toBeEnabled();
  expect(await unnamedControls(page)).toEqual([]);
});

/** Tab right round a dialog, both ways; focus must never leave it. */
async function expectFocusStaysIn(dialog: Locator, page: Page): Promise<void> {
  const stops = await dialog.locator("button, input, select").count();
  for (const key of ["Tab", "Shift+Tab"]) {
    for (let i = 0; i < stops + 2; i += 1) {
      await page.keyboard.press(key);
      expect(await dialog.evaluate((element) => element.contains(document.activeElement)), `${key} ${i + 1}`).toBe(true);
    }
  }
}

// Safari on a Mac tabs past buttons unless told otherwise in System Settings,
// so the last stop the dialog knows of is never reached and Tab walks out.
const TAB_SKIPS_BUTTONS = process.platform === "darwin";
const LEAKS = "the dialog's focus trap leaks where Tab skips buttons";

test("focus stays in the settings dialog and goes back where it was", async ({ app, page, browserName }) => {
  test.fail(browserName === "webkit" && TAB_SKIPS_BUTTONS, LEAKS);
  await app.open({ operator: "Ada", sample: "film 3" });
  await expectFocusStaysIn(await app.openSettings("Timing"), page);
  await page.keyboard.press("Escape");
  await expect(app.dialog).toBeHidden();
  await page.keyboard.press("Enter");
  await expect(app.dialog).toBeVisible();
});

test("focus stays in the 30 V prompt, and Enter does not energize", async ({ app, page, browserName }) => {
  test.fail(browserName === "webkit" && TAB_SKIPS_BUTTONS, LEAKS);
  await openSafetyPrompt(app);
  await page.keyboard.press("Enter");
  await expect(app.dialog).toContainText("Output is off");
  await expectFocusStaysIn(app.dialog, page);
});

async function openSafetyPrompt(app: App): Promise<void> {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.goTo("Voltage source");
  await app.setField("Voltage", "40");
  await expect(app.main).toContainText("touch-safety threshold");
  await app.startRun();
  await expect(app.dialog).toContainText("Touch-safety voltage");
}
