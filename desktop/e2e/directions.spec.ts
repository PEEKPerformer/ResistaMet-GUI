// A reversed current that is another one: 680 ohm one way and 43.5 kohm the
// other come out at 22 kohm, and nothing in the readings looks wrong.

import { parseDataFile } from "./harness/dataFile.ts";
import { expect, test } from "./harness/test.ts";

const DISAGREE = "the two directions of the current disagree";

test.use({ instrument: { ohms: 680, losesNegativeCurrent: true } });

test("the film test is not valid, and no number of it is shown", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "four_point" });
  await app.openTest("Film sheet resistance (four-point)");
  await app.startRun();
  await expect(app.main).toContainText("680 Ω forward, 43.5 kΩ reversed");
  await expect(app.main).toContainText(`Not valid: ${DISAGREE} in 20 of 20 readings`, { timeout: 30_000 });
  await expect(app.main).toContainText(`Not used for spot 1: ${DISAGREE}`);
  // Neither the mean, 100 200, nor the 3 082 that a good reading would give.
  await expect(app.main).not.toContainText(/100\s?\d{3}|3\s?082/);
  const spot = (await backend.dataFiles("Ada")).find((name) => name.includes("_4PP_"))!;
  const { footer } = parseDataFile(await backend.dataText("Ada", spot));
  expect(Number(footer["spot_stats.rs.mean"])).toBeGreaterThan(99_000);
  await app.goTo("Results");
  await expect(app.main).toContainText(DISAGREE);
});

test("a manual spot does not count until a person chooses it", async ({ app, backend }) => {
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { fpp_delta_mode: true, fpp_samples: 3 } });
  await app.open({ operator: "Ada", sample: "film 3", view: "four_point" });
  await app.startRun();
  await expect(app.main).toContainText(`Not used for spot 1: ${DISAGREE}`, { timeout: 30_000 });
  await expect(app.main.getByRole("region", { name: "Result", exact: true })).toHaveCount(0);
  await app.main.getByRole("button", { name: "Use it" }).click();
  await expect(app.main.getByRole("region", { name: "Result", exact: true })).toBeVisible();
});

test("a van der Pauw wiring is asked for again, and four that are kept give no result", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "vdp" });
  await app.setField("Current", "0.1 mA");
  await app.startRun();
  for (const wiring of [1, 2, 3, 4]) {
    await expect(app.main.getByText(`wiring ${wiring} of 4`)).toBeVisible();
    await app.main.getByRole("button", { name: /^Measure/ }).click();
    await expect(app.main.getByRole("heading", { level: 2 }).first()).toHaveText(`Check wiring ${wiring} and measure it again`);
    await expect(app.main).toContainText("680 Ω forward, 43.5 kΩ reversed");
    await app.main.getByRole("button", { name: /^Keep .* and go on$/ }).click();
  }
  await expect(app.main).toContainText("No result for film 3");
  await expect(app.main).toContainText("The two directions of the current disagree at wiring 1, 2, 3, 4");
  await expect(app.main.getByText(/Ω\/sq/)).toHaveCount(0);
  expect((await backend.dataFile("Ada")).footer["vdp_result.valid"]).toBe("false");
});
