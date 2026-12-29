import { join } from "node:path";
import { App } from "./harness/app.ts";
import { expect, test } from "./harness/test.ts";

test("a first launch asks for a name, goes on to the sample, and is ready to start", async ({ app, backend, page }) => {
  await app.open();
  await expect(app.dialog).toContainText("Who is measuring?");
  // Every file is filed under an operator, so there is no way past this.
  await page.keyboard.press("Escape");
  await expect(app.dialog).toBeVisible();

  // From here on the keyboard alone, with nothing to look for.
  await page.keyboard.type("Ada");
  await page.keyboard.press("Enter");
  await expect(app.dialog).toBeHidden();
  await expect(app.sample).toBeFocused();
  await expect(app.startButton).toBeDisabled();
  await page.keyboard.type("film 3");
  await expect(app.startButton).toBeEnabled();
  expect((await backend.config()).users).toEqual(["Ada"]);
});

test("a first launch offers the operators of version 1, and then asks which of them it is", async ({ app, backend }) => {
  await app.open();
  await app.dialog.getByRole("button", { name: "Bring in version 1 settings" }).click();
  const v1 = join(import.meta.dirname, "..", "..", "tests", "fixtures", "v1_config", "v1.13.1.json");
  await app.dialog.getByRole("textbox", { name: "config.json of version 1" }).fill(v1);
  await app.dialog.getByRole("button", { name: "Show what is in it" }).click();
  await app.dialog.getByRole("button", { name: "Bring in Ana, Bo, Cy" }).click();
  await app.dialog.getByRole("button", { name: "Ana", exact: true }).click();
  await expect(app.dialog).toBeHidden();
  await expect(app.rail).toContainText("Ana");
  expect((await backend.config()).users).toEqual(["Ana", "Bo", "Cy"]);
});

test("a reload keeps the operator and the sample", async ({ app }) => {
  await app.open();
  await app.selectOperator("Ada");
  await app.sample.fill("film 3");
  // Else a name that never got into the field looks like one that the reload lost.
  await expect(app.sample).toHaveValue("film 3");
  await app.page.reload();
  await app.expectConnected();
  await expect(app.dialog).toBeHidden();
  await expect(app.rail).toContainText("Ada");
  await expect(app.sample).toHaveValue("film 3");
});

test("the next launch asks again: the last operator is one Enter away, the sample has no name", async ({ app, backend, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await backend.addOperator("Grace");
  await app.selectOperator("Ada");
  // Another window of the same browser: what outlives the app, and no more.
  const next = new App(await page.context().newPage(), backend);
  await next.launch();
  await expect(next.dialog.getByRole("button", { name: "Ada" })).toBeFocused();
  await next.page.keyboard.press("Enter");
  await expect(next.dialog).toBeHidden();
  await expect(next.rail).toContainText("Ada");
  await expect(next.sample).toHaveValue("");
});

test("the operator cannot change while a run is going", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.expectMeasuring();
  await expect(app.rail.getByRole("button", { name: "Change operator" })).toBeHidden();
  await app.stop();
  await app.expectEnded("user stop");
  await expect(app.rail.getByRole("button", { name: "Change operator" })).toBeVisible();
});

test("each operator's runs are filed under their own name", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.selectOperator("Grace");
  // The name on the sample was Ada's.
  await expect(app.sample).toHaveValue("");
  await app.sample.fill("film 4");
  await app.startRun();
  await app.measureMore(1);
  await app.stop();
  await app.expectEnded("user stop");
  expect(await backend.dataFiles("Ada")).toEqual([]);
  expect((await backend.dataFile("Grace")).header.user).toBe("Grace");
});

test("on an ordinary morning nothing is in doubt: the instrument has said that its output is off", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.runBar).toContainText(/Output, read back \d[\d:]*\s*Off/);
  await expect(app.runBar).toContainText("Keithley 2420");
  await app.startRun();
  await expect(app.runBar).toContainText(/On\s*[\d.]+ V/);
  await app.stop();
  await expect(app.runBar).toContainText(/Output, read back \d/);
});

test("the tests come to the rail without moving the modes under the pointer", async ({ app, page }) => {
  let letGo = (): void => undefined;
  const held = new Promise<void>((resolve) => (letGo = resolve));
  await page.route(/\/tests\?/, async (route) => {
    await held;
    await route.continue();
  });
  await app.open({ operator: "Ada", sample: "film 3" });
  const place = () => app.railEntry("Four-point probe").boundingBox();
  await expect(app.railEntry("Four-point probe")).toBeVisible();
  const before = await place();
  letGo();
  await expect(app.railEntry("Resistance over time")).toBeVisible();
  expect(await place()).toEqual(before);
});
