import { expect, test } from "./harness/test.ts";

const QUESTION = "The settings file cannot be read";

test("a settings file that is only half there is said so before anybody is asked who they are", async ({ app, backend }) => {
  await backend.addOperator("Ada");
  await backend.close();
  const whole = await backend.truncateConfig();
  await backend.start();
  await app.open();
  await expect(app.dialog).toContainText(QUESTION);
  await expect(app.dialog).toContainText("config.json");
  // There is no operator to choose, and none can be made: 503 to POST /users.
  await expect(app.dialog.getByRole("textbox")).toHaveCount(0);
  await app.page.keyboard.press("Escape");
  await app.page.keyboard.press("Enter");
  await expect(app.dialog).toContainText(QUESTION);

  await app.dialog.getByRole("button", { name: "Try again" }).click();
  await expect(app.dialog).toContainText("Still not readable");
  await backend.writeConfig(whole);
  await app.dialog.getByRole("button", { name: "Try again" }).click();
  await expect(app.dialog.getByRole("button", { name: "Ada" })).toBeVisible();
  expect(await backend.copiesOfConfig()).toEqual([]);
});

test("a sync that finishes while the question is open answers it", async ({ app, backend }) => {
  await backend.addOperator("Ada");
  await backend.close();
  const whole = await backend.truncateConfig();
  await backend.start();
  await app.open();
  await expect(app.dialog).toContainText(QUESTION);
  await backend.writeConfig(whole);
  await expect(app.dialog.getByRole("button", { name: "Ada" })).toBeVisible();
});

test("going on with the defaults keeps the file, says where, and lets a run start", async ({ app, backend }) => {
  await backend.addOperator("Ada");
  await backend.close();
  await backend.truncateConfig();
  await backend.start();
  await app.open();
  await app.dialog.getByRole("button", { name: "Go on with the defaults" }).click();
  await expect(app.dialog).toContainText(/config\.json\.corrupt-\d+T\d+Z/);
  await app.dialog.getByRole("button", { name: "Continue" }).click();

  await app.selectOperator("Grace");
  await app.sample.fill("film 3");
  await app.startRun();
  await app.measureMore(1);
  await app.stop();
  await app.expectEnded("user stop");
  // Half a file still names Ada, and it is all there is of her settings.
  const copies = await backend.copiesOfConfig();
  expect(copies).toHaveLength(1);
  expect(copies[0]).toContain("Ada");
});
