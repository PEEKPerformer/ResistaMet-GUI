import { expect, test } from "./harness/test.ts";

test("a saved setting is in the profile on disk and still there after a reload", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  let dialog = await app.openSettings("Timing");
  await app.setField("Sampling rate", "4", dialog);
  await dialog.getByRole("button", { name: /^Save/ }).click();
  await expect(dialog).toContainText("Saved");
  expect((await backend.config()).user_settings.Ada.measurement.sampling_rate).toBe(4);

  await app.page.reload();
  await app.expectConnected();
  dialog = await app.openSettings("Timing");
  await expect(app.field("Sampling rate", dialog)).toHaveValue("4.000");
});

test("only Discard drops an edit: not a click outside, not Escape", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  const before = await backend.call("GET", "/profiles/Ada");
  const dialog = await app.openSettings("Timing");
  // The number is typed and not yet entered when the click lands outside.
  await app.field("Sampling rate", dialog).click();
  await app.page.keyboard.type("4");
  await app.page.mouse.click(5, 5);
  await expect(dialog).toContainText("Unsaved edits");
  await app.page.keyboard.press("Escape");
  await expect(app.field("Sampling rate", dialog)).toHaveValue("4.000");

  await dialog.getByRole("button", { name: "Discard" }).click();
  await expect(app.dialog).toBeHidden();
  expect(await backend.call("GET", "/profiles/Ada")).toEqual(before);
});

test("a saved timing setting reaches a tab that is already open", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.field("Sampling rate")).toHaveValue("10.00");
  const dialog = await app.openSettings("Timing");
  await app.setField("Sampling rate", "4", dialog);
  await dialog.getByRole("button", { name: /^Save/ }).click();
  await expect(dialog).toContainText("Saved");
  await dialog.getByRole("button", { name: "Close" }).last().click();
  await expect(app.field("Sampling rate")).toHaveValue("4.000");
});

test("a question from a run goes on top of the settings and leaves the edits", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  const settings = await app.openSettings("Timing");
  await app.setField("Sampling rate", "4", settings);
  // Another client starts a run that asks about its voltage.
  const run = { mode: "source_v", sample_name: "other", username: "Ada", overrides: { vsource_voltage: 40 } };
  await backend.call("POST", "/session/start", run);
  const question = app.dialog.filter({ hasText: "Touch-safety voltage" });
  await question.getByRole("button", { name: "Cancel run" }).click();
  await expect(question).toBeHidden();
  await expect(app.field("Sampling rate", settings)).toHaveValue("4.000");
  await expect(settings.getByRole("button", { name: /^Save/ })).toBeEnabled();
});

test("a count can be cleared and typed again", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  const dialog = await app.openSettings("Timing");
  const count = app.field("Filter count", dialog);
  await count.click();
  await app.page.keyboard.press("Backspace");
  await expect(count).toHaveValue("");
  await app.page.keyboard.type("12");
  await app.page.keyboard.press("Tab");
  await expect(count).toHaveValue("12");
  await app.setField("Filter count", "2.5", dialog);
  await expect(dialog).toContainText("Save is off. Filter count: Whole numbers only");
});

test("the address of an instrument that does not answer can be saved, and is called unverified", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  const dialog = await app.openSettings("Instrument");
  await dialog.locator("input").last().fill("GPIB0::5::INSTR");
  await dialog.getByRole("button", { name: /^Save/ }).click();
  await expect(dialog).toContainText("Not verified");
  const profile = await backend.call("GET", "/profiles/Ada");
  expect(profile.measurement.gpib_address).toBe("GPIB0::5::INSTR");
});
