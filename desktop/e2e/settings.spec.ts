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

test("a setting that is closed without Save is not stored", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  const before = await backend.call("GET", "/profiles/Ada");
  const dialog = await app.openSettings("Timing");
  await app.setField("Sampling rate", "4", dialog);
  await dialog.getByRole("button", { name: "Close" }).last().click();
  await expect(app.dialog).toBeHidden();
  expect(await backend.call("GET", "/profiles/Ada")).toEqual(before);
});

test.fail("E8: a saved timing setting reaches a tab that is already open", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.field("Sampling rate")).toHaveValue("10.00");
  const dialog = await app.openSettings("Timing");
  await app.setField("Sampling rate", "4", dialog);
  await dialog.getByRole("button", { name: /^Save/ }).click();
  await expect(dialog).toContainText("Saved");
  await dialog.getByRole("button", { name: "Close" }).last().click();
  await expect(app.field("Sampling rate")).toHaveValue("4.000");
});
