import { expect, test } from "./harness/test.ts";

test("a run nobody answers says what is wrong and what to check, until it is read", async ({ app, backend, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  // The simulated instrument is at 24.
  await backend.call("PATCH", "/profiles/Ada", { measurement: { gpib_address: "GPIB0::5::INSTR" } });
  await app.startRun();
  const failure = app.main.getByRole("alert");
  await expect(failure).toContainText("Nothing answers at GPIB0::5::INSTR");
  await expect(failure).toContainText(/On the bus: .*GPIB0::24::INSTR/);
  await expect(failure).toContainText("Nothing was measured, and no file was made.");
  await expect(app.runBar).toContainText(/GPIB0::5::INSTR\s*Not connected/);
  expect(await backend.dataFiles("Ada")).toEqual([]);

  // On whatever view, and over a reload; then it has been read.
  await app.goTo("Results");
  await page.reload();
  await expect(failure).toContainText("Nothing answers at GPIB0::5::INSTR");
  await failure.getByRole("button", { name: "Seen" }).click();
  await expect(failure).toBeHidden();
  await page.reload();
  await app.expectConnected();
  await expect(app.main.getByRole("searchbox", { name: "Search runs" })).toBeVisible();
  await expect(failure).toBeHidden();

  // The next one that fails is news again.
  await app.goTo("Resistance");
  await app.sample.fill("film 3");
  await app.startRun();
  await expect(failure).toContainText("Nothing answers at GPIB0::5::INSTR");
});

test("what a run warns of about its data is on the display, once", async ({ app, backend, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await backend.call("PATCH", "/profiles/Ada", { file: { auto_save_interval: 1 } });
  await app.startRun();
  await app.measureMore(2);
  await backend.renameDataFolder("Ada");
  const warning = app.main.getByRole("status").filter({ hasText: "Auto-save failed" });
  await expect(warning).toBeVisible();
  await expect(app.main.getByText(/Auto-save failed/)).toHaveCount(1);
  await warning.getByRole("button", { name: "Seen" }).click();
  // The run goes on saying so every second.
  await app.measureMore(8);
  await expect(warning).toBeHidden();
  await page.reload();
  await expect(app.runBar).toContainText(/Resistance\s*film 3/);
  await app.measureMore(8);
  await expect(warning).toBeHidden();
});

test("a run that failed after it had readings leaves its sample's name to measure again", async ({ app, page }) => {
  await page.routeWebSocket(/events/, (socket) => {
    const server = socket.connectToServer();
    server.onMessage((message) => socket.send(String(message).replace(/"ok": ?true/, '"ok":false')));
  });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.measureMore(2);
  await app.stop();
  await expect(app.main.getByRole("region", { name: /today's samples/ })).toContainText(/film 3.*100\.\d+/);
  await expect(app.sample).toHaveValue("film 3");
});

test("readings that stop with the output on are said to be missing, and forgotten when they are back", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  // Nor does the first one ever come.
  await backend.holdReadings(true);
  await app.startRun();
  const missing = app.main.getByRole("status").filter({ hasText: /No reading for 0:\d\d, with the output on\./ });
  await expect(missing).toBeVisible({ timeout: 20_000 });
  await backend.holdReadings(false);
  await expect(missing).toBeHidden();
  await app.measureMore(5);
  await backend.holdReadings(true);
  await expect(missing).toBeVisible({ timeout: 20_000 });
  // Stop cannot end a reading that hangs, and what to do then is still said.
  await app.stop();
  await expect(missing).toContainText("Stop has not ended it: turn the output off at the front panel.");
  await backend.holdReadings(false);
  await expect(missing).toBeHidden();
  await expect(app.startButton).toBeVisible();
});
