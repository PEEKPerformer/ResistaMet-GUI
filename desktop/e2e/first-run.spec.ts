import { expect, test } from "./harness/test.ts";

test("a first launch asks who is measuring, then for a sample name", async ({ app, backend }) => {
  await app.open();
  await expect(app.dialog).toContainText("No profiles yet.");
  // Every file is filed under an operator, so there is no way past this.
  await app.page.keyboard.press("Escape");
  await expect(app.dialog).toBeVisible();

  await app.selectOperator("Ada");
  await expect(app.startButton).toBeDisabled();
  await app.sample.fill("film 3");
  await expect(app.startButton).toBeEnabled();
  expect((await backend.config()).users).toEqual(["Ada"]);
});

test("a restart lands on the operator and sample of the last launch", async ({ app }) => {
  await app.open();
  await app.selectOperator("Ada");
  await app.sample.fill("film 3");
  await app.page.reload();
  await app.expectConnected();
  await expect(app.dialog).toBeHidden();
  await expect(app.topBar).toContainText("Ada");
  await expect(app.sample).toHaveValue("film 3");
});

test("each operator's runs are filed under their own name", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.selectOperator("Grace");
  await app.startRun();
  await app.measureMore(1);
  await app.stop();
  await app.expectEnded("user stop");
  expect(await backend.dataFiles("Ada")).toEqual([]);
  expect((await backend.dataFile("Grace")).header.user).toBe("Grace");
});
