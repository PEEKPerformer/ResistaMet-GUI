// A GPIB adapter that has no driver, as on a Windows PC without NI's software.
// Windows' part is answered here; what it really does is in scripts/bench_adapter.py.

import type { Page } from "@playwright/test";
import { expect, test } from "./harness/test.ts";

type Driver = "none" | "own" | "other";

/** One adapter, whose driver the two requests of the page read and change. */
async function withAdapter(page: Page, driver: Driver, { refuses = "", otherAvailable = false } = {}) {
  const asked: string[] = [];
  const adapters = () => [{ instance_id: "USB\\VID_3923&PID_709B\\01", name: "NI GPIB-USB-HS", driver, other_available: otherAvailable }];
  await page.route("**/instruments/adapters", (route) => route.fulfill({ json: { adapters: adapters() } }));
  await page.route("**/instruments/adapters/driver", async (route) => {
    const { step } = route.request().postDataJSON() as { step: "use" | "give-back" };
    asked.push(step);
    if (refuses) return route.fulfill({ status: 502, json: { detail: refuses } });
    driver = step === "use" ? "own" : otherAvailable ? "other" : "none";
    return route.fulfill({ json: { adapters: adapters(), restart: false } });
  });
  return asked;
}

test("an adapter without a driver is put to work with one button, and the bus is looked at again", async ({ app, page }) => {
  const asked = await withAdapter(page, "none");
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Instrument");
  await expect(app.main).toContainText("The GPIB adapter has no driver");
  const listed = page.waitForRequest(/\/instruments\/resources/);
  await app.main.getByRole("button", { name: "Use this adapter" }).click();
  await listed;
  expect(asked).toEqual(["use"]);
  await expect(app.main).not.toContainText("GPIB adapter has no driver");
  await expect(app.main.getByRole("button", { name: "Use this adapter" })).toHaveCount(0);
});

test("the instrument at this PC's address is asked at once", async ({ app, page }) => {
  // The simulated one stands for it: nobody has asked it when the button is pressed.
  await page.route("**/instruments/identify", (route) => route.fulfill({ status: 503, json: { detail: "no driver" } }), { times: 1 });
  await withAdapter(page, "none");
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Instrument");
  await app.main.getByRole("button", { name: "Use this adapter" }).click();
  await expect(app.main).toContainText("Keithley 2400");
  await expect(app.runBar).toContainText(/Output, read back/);
});

test("a No to Windows' question changes nothing, and is said", async ({ app, page }) => {
  await withAdapter(page, "none", { refuses: "Windows asked for an administrator, and nobody said Yes. Nothing was changed" });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Instrument");
  await app.main.getByRole("button", { name: "Use this adapter" }).click();
  await expect(app.main).toContainText("Nothing was changed");
  await expect(app.main.getByRole("button", { name: "Use this adapter" })).toBeEnabled();
});

test("an adapter on ResistaMet's driver can go back to NI's", async ({ app, page }) => {
  const asked = await withAdapter(page, "own", { otherAvailable: true });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Instrument");
  await app.main.getByRole("button", { name: "Give it back to NI's driver" }).click();
  await expect(app.main.getByRole("button", { name: "Give it back to NI's driver" })).toHaveCount(0);
  expect(asked).toEqual(["give-back"]);
});

test("an adapter on NI's driver is left alone and not mentioned", async ({ app, page }) => {
  await withAdapter(page, "other", { otherAvailable: true });
  await app.open({ operator: "Ada", sample: "film 3" });
  const listed = page.waitForResponse("**/instruments/adapters");
  await app.openSettings("Instrument");
  await listed;
  await expect(app.main.getByRole("button", { name: "Find instruments" })).toBeVisible();
  await expect(app.main).not.toContainText("GPIB adapter");
});
