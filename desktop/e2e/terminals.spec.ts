// The probe stays wired at the back and the front is free: each mode has a side
// of its own, chosen at its drawing, and nobody presses a key on the instrument.

import { parseDataFile } from "./harness/dataFile.ts";
import { expect, test } from "./harness/test.ts";

test("the four-point probe is at the rear, and nothing else is", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 1", view: "four_point" });
  const side = (name: string) => app.main.getByRole("radiogroup", { name: "Terminals" }).getByRole("radio", { name });
  await expect(app.main).toContainText("As on the instrument");
  await expect(side("Front")).not.toBeChecked();
  // Checked once it is stored.
  await side("Rear").click({ force: true });
  await expect(side("Rear")).toBeChecked();
  await expect(app.main).toContainText("Output at the rear terminals.");
  await app.startRun();
  await expect(side("Rear")).toBeDisabled();
  await expect(app.main).toContainText("Rear terminals");
  await app.stop();
  await expect(app.main.getByRole("button", { name: "Start spot 2" })).toBeVisible();
  const spot = (await backend.dataFiles("Ada")).find((name) => name.includes("_4PP_"))!;
  const { header, footer } = parseDataFile(await backend.dataText("Ada", spot));
  expect([header["params.terminals"], footer["instrument_state.terminals"]]).toEqual(["rear", "rear"]);

  // Not "as on the instrument": the four-point run left it at the rear.
  await app.goTo("Resistance");
  await expect(side("Front")).toBeChecked();
  await expect(app.main).toContainText("Output at the front terminals.");
  await app.startRun();
  await expect(app.main).toContainText("Front terminals");
  await app.stop();

  await app.openSettings("Instrument");
  await expect(app.main).toContainText("Four-point probe: rear");
  await expect(app.main).toContainText("Resistance: front");
  await app.main.getByRole("button", { name: "All as on the instrument" }).click();
  await expect(app.main).toContainText("Four-point probe: as on the instrument");
  expect((await backend.call("GET", "/profiles/Ada")).measurement.terminals).toEqual({});
});

test.describe("with nothing connected", () => {
  test.use({ instrument: { ohms: 1e12 } });

  test("a run names the side it is at, and offers the other for the next one only", async ({ app, backend }) => {
    await app.open({ operator: "Ada", sample: "contact 7", view: "source_i" });
    await app.startRun();
    await expect(app.main).toContainText("Nothing seems to be connected at the front terminals.");
    await expect(app.main.getByRole("button", { name: "Use rear next time" })).toHaveCount(0);
    await app.stop();
    await app.main.getByRole("button", { name: "Use rear next time" }).click();
    await expect(app.main).toContainText("Output at the rear terminals.");
    expect((await backend.call("GET", "/session")).state).toBe("idle");
    expect((await backend.call("GET", "/profiles/Ada")).measurement.terminals).toEqual({ source_i: "rear" });
  });
});
