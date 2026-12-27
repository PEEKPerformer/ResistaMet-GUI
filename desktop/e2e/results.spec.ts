import { expect, test } from "./harness/test.ts";

test("a van der Pauw file opens on its sheet resistance", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "vdp" });
  await app.startRun();
  for (let wiring = 1; wiring <= 4; wiring += 1) await app.measureWiring(wiring);
  await expect(app.badge("Done")).toBeVisible();

  await app.goTo("Results");
  await app.main.getByRole("button", { name: /film_3_vdP/ }).click();
  // (π / ln 2) · 100 Ω, as in vdp.spec.ts.
  await expect(app.main).toContainText(/Sheet resistance\s*453\.24 ± [\d.]+ Ω\/sq/);
  await expect(app.main).toContainText(/V_21,34 = 100\.0 mV/);
});

test("files are found by name, and a list that cannot be read says so", async ({ app, backend, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.measureMore(3);
  await app.stop();
  await app.expectEnded("user stop");

  await app.goTo("Results");
  const file = app.main.getByRole("button", { name: /film_3_R_/ });
  await expect(file).toBeVisible();
  const search = page.getByRole("searchbox", { name: "Search file names" });
  await search.fill("wafer");
  await expect(app.main).toContainText("No file has that in its name.");
  await search.fill("FILM");
  await expect(file).toBeVisible();

  await backend.kill();
  await app.main.getByRole("button", { name: "Refresh" }).click();
  await expect(app.main).toContainText("The files could not be listed");
});
