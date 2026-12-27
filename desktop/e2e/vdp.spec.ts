import { expect, test } from "./harness/test.ts";

test("van der Pauw walks four wirings and gives a sheet resistance", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.goTo("van der Pauw");
  await app.startRun();

  for (let wiring = 1; wiring <= 4; wiring += 1) {
    await expect(app.main).toContainText("Output off");
    await expect(app.badge("Waiting for you")).toBeVisible();
    await app.measureWiring(wiring);
  }
  await expect(app.badge("Done")).toBeVisible();

  // Every wiring reads V/I = 100 Ω on the simulator, where van der Pauw's
  // equation has the closed form Rs = (π / ln 2) · 100 Ω = 453.24 Ω/sq.
  await expect(app.main).toContainText(/Sheet resistance\s*453\.2 Ω\/sq/);
  const file = await backend.dataFile("Ada");
  expect(file.header).toMatchObject({ user: "Ada", sample: "film 3" });
  expect(file.rows.map((row) => row.group)).toEqual(["A", "A", "B", "B"]);
  expect(Number(file.footer["vdp_result.sheet_resistance"])).toBeCloseTo((Math.PI / Math.LN2) * 100, 2);
});
