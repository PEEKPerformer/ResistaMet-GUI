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
  await expect(app.runBar).toContainText("Unknown");
  expect(await backend.dataFiles("Ada")).toEqual([]);

  // On whatever view, and over a reload; then it has been read.
  await app.goTo("Results");
  await page.reload();
  await expect(failure).toContainText("Nothing answers at GPIB0::5::INSTR");
  await failure.getByRole("button", { name: "Seen" }).click();
  await expect(failure).toBeHidden();
  await page.reload();
  await app.expectConnected();
  await expect(app.main.getByText("Files", { exact: true })).toBeVisible();
  await expect(failure).toBeHidden();

  // The next one that fails is news again.
  await app.goTo("Resistance");
  await app.sample.fill("film 3");
  await app.startRun();
  await expect(failure).toContainText("Nothing answers at GPIB0::5::INSTR");
});
