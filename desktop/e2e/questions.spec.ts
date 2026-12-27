import { expect, test } from "./harness/test.ts";

const CHECK = {
  mode: "resistance",
  sample_name: "R 100",
  username: "Ada",
  test: { id: "standard_resistor_check", inputs: { nominal_ohm: 100, tolerance_pct: 0.1, readings: 3 } },
};

test("a question this window has no form for is asked in words, and only a key answers it", async ({ app, backend, page }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "results" });
  await backend.call("POST", "/session/start", CHECK);
  await expect(app.dialog).toContainText("Is the resistor connected, with four leads?");
  // What was entered, as it was labelled, and nothing of how it was sent.
  await expect(app.dialog).toContainText(/Nominal value\s*100\.0 Ω/);
  await expect(app.dialog).toContainText(/Readings\s*3(?![\d.])/);
  await expect(app.dialog).not.toContainText(/[{}"_]/);
  await page.keyboard.press("Enter");
  await page.keyboard.press("Escape");
  await expect(app.dialog).toBeVisible();
  expect((await backend.call("GET", "/session")).state).toBe("awaiting_prompt");

  await app.answerPrompt("Proceed");
  await expect(app.runBar).toContainText(/Output, read back \d/);
  expect(await backend.dataFiles("Ada")).toHaveLength(1);
});
