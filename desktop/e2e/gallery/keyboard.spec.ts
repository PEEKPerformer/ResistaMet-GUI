// Focus and the keys Enter, Escape and Tab, in the engines of both webviews.

import type { Page } from "@playwright/test";
import { expect, test } from "./gallery.ts";

/** The name of what has focus, or the tag where it has none. */
const focused = (page: Page): Promise<string> =>
  page.evaluate(() => {
    const at = document.activeElement as HTMLInputElement;
    return at.getAttribute("aria-label") ?? (at.labels?.[0]?.textContent || at.textContent!.trim() || at.tagName);
  });

async function tabRound(page: Page, key: "Tab" | "Shift+Tab"): Promise<string[]> {
  const seen: string[] = [];
  for (;;) {
    await page.keyboard.press(key);
    const name = await focused(page);
    if (seen.includes(name)) return seen;
    seen.push(name);
  }
}

test("Tab goes round a dialog and the run bar, and nowhere else", async ({ gallery, page }) => {
  await gallery.open("dialog");
  const round = await tabRound(page, "Tab");
  expect(round[0]).toBe("Close");
  expect(round.slice(-5)).toEqual(["Discard", "Save", "Pause", "Mark", "Stop and turn the output off"]);
  for (const elsewhere of ["Results", "Log", "BODY"]) expect(round).not.toContain(elsewhere);

  await gallery.open("dialog");
  expect((await tabRound(page, "Shift+Tab")).reverse()).toEqual(round);
});

test("behind a dialog only the run bar works", async ({ gallery, page }) => {
  await gallery.open("dialog");
  await page.getByRole("button", { name: "Stop" }).click({ trial: true });
  for (const name of ["Results", "Log"]) {
    const behind = page.locator("button", { hasText: name });
    expect(await behind.evaluate((button) => button.closest("[inert]") !== null), name).toBe(true);
  }
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Results" }).click({ trial: true });
});

test("Escape closes a dialog and gives focus back to what opened it", async ({ gallery, page }) => {
  await gallery.open("dialog");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);

  const opener = page.getByRole("button", { name: "Log" });
  await opener.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog", { name: "Settings" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(opener).toBeFocused();
});

test("a field in a dialog keeps its own Enter and Escape", async ({ gallery, page }) => {
  await gallery.open("dialog");
  const current = page.getByRole("dialog").getByRole("textbox", { name: "Current" });
  const type = async (text: string) => {
    await current.click();
    await page.keyboard.press("ControlOrMeta+A");
    await page.keyboard.type(text);
  };
  await type("2 mA");
  await page.keyboard.press("Enter");
  await expect(current).toHaveValue("2.000");
  await type("7");
  await page.keyboard.press("Escape");
  await expect(current).toHaveValue("2.000");
  await expect(page.getByRole("dialog", { name: "Settings" })).toBeVisible();
});

test("a click beside a dialog does not close it", async ({ gallery, page }) => {
  await gallery.open("dialog");
  await page.mouse.click(60, 880);
  await expect(page.getByRole("dialog", { name: "Settings" })).toBeVisible();
});

test("a question is not answered by Escape", async ({ gallery, page }) => {
  await gallery.open("question");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("alertdialog", { name: "Use 100 µA?" })).toBeVisible();
});

test("a question over a dialog stays modal when the dialog goes first", async ({ gallery, page }) => {
  await gallery.open("stacked");
  const question = page.getByRole("alertdialog", { name: "Use 100 µA?" });
  await expect(question).toBeFocused();
  const results = page.locator("button", { hasText: "Results" });
  const inert = () => results.evaluate((button) => button.closest("[inert]") !== null);

  await question.getByRole("button", { name: "Abort" }).click();
  await expect(page.getByRole("dialog", { name: "Settings" })).toHaveCount(0);
  expect(await inert()).toBe(true);
  expect(await question.evaluate((dialog) => dialog.contains(document.activeElement))).toBe(true);
});

test("no stray key answers the voltage prompt", async ({ gallery, page }) => {
  await gallery.open("prompt");
  const prompt = page.getByRole("alertdialog", { name: /60 V/ });
  await expect(prompt).toBeFocused();
  // Enter twice: the second half of a double press on Start.
  for (const key of ["Escape", "Enter", "Enter", "Space"]) await page.keyboard.press(key);
  await expect(prompt).toBeVisible();

  const round = await tabRound(page, "Tab");
  const [no, yes] = ["Do not start", "Turn on 60 V"].map((name) => round.indexOf(name));
  expect(no).toBeGreaterThan(-1);
  expect(no).toBeLessThan(yes!);
  expect(round).toContain("Stop and turn the output off");
});

test("after a run a click selects the next name, and Enter starts", async ({ gallery, page }) => {
  await gallery.open("done");
  const next = page.getByRole("textbox", { name: "Next sample" });
  await expect(next).toHaveValue("wafer A4");
  await expect(next).not.toBeFocused();
  await next.click();
  await page.keyboard.type("wafer C1");
  await expect(next).toHaveValue("wafer C1");
  await expect(page.getByRole("button", { name: "Start" })).toBeEnabled();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Pause" })).toBeVisible();
});

test("Start says why it is off, and takes the operator there", async ({ gallery, page }) => {
  await gallery.open("start-off");
  const start = page.getByRole("button", { name: "Start" });
  await expect(start).toHaveAccessibleDescription(/Name the sample/);
  await start.press("Enter");
  await expect(page.getByRole("textbox", { name: "Sample" })).toBeFocused();
  await expect(page.getByRole("button", { name: "Pause" })).toHaveCount(0);
});

test("the choices of a segmented control are one stop with arrow keys", async ({ gallery, page }) => {
  await gallery.open("ready");
  await page.getByRole("radio", { name: "4-wire" }).focus();
  await page.keyboard.press("ArrowLeft");
  await expect(page.getByRole("radio", { name: "2-wire" })).toBeChecked();
});

test("Escape closes the drawer from inside", async ({ gallery, page }) => {
  await gallery.open("drawer");
  const log = page.getByRole("region", { name: "Log" });
  await log.getByRole("button", { name: "Close" }).focus();
  await page.keyboard.press("Escape");
  await expect(log).toHaveCount(0);
});
