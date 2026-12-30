import { expect, test } from "./harness/test.ts";
import type { App } from "./harness/app.ts";
import type { Backend } from "./harness/backend.ts";

const ADDRESS = "GPIB0::24::INSTR";
const LEFT_ON = `Output of ${ADDRESS} may still be on`;

/** A run is going, and the backend is gone from one moment to the next. */
async function dieWithTheOutputOn(app: App, backend: Backend): Promise<void> {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.measureMore(2);
  await backend.restart();
  await expect(app.main).toContainText(LEFT_ON);
}

test("an output left on by a crash is said on every view, and Identify turns it off", async ({ app, backend }) => {
  await dieWithTheOutputOn(app, backend);
  for (const view of ["Results", "van der Pauw", "Voltage source"] as const) {
    await app.goTo(view);
    await expect(app.main.getByRole("alert")).toContainText(LEFT_ON);
    await expect(app.runBar).toContainText("Unknown");
  }
  // In a plain browser it is a link like any other.
  await expect(app.main.getByRole("alert").getByRole("link", { name: "What to do" })).toHaveAttribute(
    "href",
    "https://bfer.land/ResistaMet-GUI/troubleshooting/#the-output-may-still-be-on",
  );
  await app.main.getByRole("button", { name: "Turn it off" }).click();
  await expect(app.main).not.toContainText(LEFT_ON);
  await expect(app.runBar).toContainText(/Output, read back \d/);
  expect((await backend.call("GET", "/session")).output_may_be_on).toEqual([]);
});

test("what the instrument confirms before the window's stream is back still reaches it", async ({ app, backend, page }) => {
  // The status is polled, so the notice can be answered while the socket is
  // still waiting out its back-off against the new backend.
  let held = false;
  await page.routeWebSocket(/events/, (socket) => (held ? socket.close() : socket.connectToServer()));
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.measureMore(2);
  held = true;
  await backend.restart();
  await app.main.getByRole("button", { name: "Turn it off" }).click();
  await expect(app.main).not.toContainText(LEFT_ON);
  held = false;
  await expect(app.runBar).toContainText(/Output, read back \d/);
});

test("a person who has looked can say that it is off, and it is not asked again", async ({ app, backend, page }) => {
  await dieWithTheOutputOn(app, backend);
  await page.reload();
  await expect(app.main).toContainText(LEFT_ON);
  await app.main.getByRole("button", { name: "I checked, it is off" }).click();
  await expect(app.main).not.toContainText(LEFT_ON);
  expect((await backend.call("GET", "/session")).output_may_be_on).toEqual([]);
  // Nobody read it back, so the lamp does not say that somebody did.
  await expect(app.runBar).not.toContainText("read back");
  await backend.restart();
  await app.expectConnected();
  await expect(app.main).not.toContainText(LEFT_ON);
});

test("what was seen while the backend was gone counts when it is back", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.measureMore(2);
  await backend.kill();
  await expect(app.main.getByRole("alert")).toContainText("Lost contact");
  await app.main.getByRole("button", { name: "I checked, it is off" }).click();
  await expect(app.main.getByRole("button", { name: "I checked, it is off" })).toBeHidden();
  await backend.start();
  await app.expectConnected();
  await expect(app.main).toContainText("was cut off");
  await expect.poll(async () => (await backend.call("GET", "/session")).output_may_be_on).toEqual([]);
  await expect(app.main).not.toContainText(LEFT_ON);
});

test("a 40 V question over an output left on does not say that the output is off", async ({ app, backend }) => {
  await dieWithTheOutputOn(app, backend);
  await app.goTo("Voltage source");
  await app.setField("Voltage", "40");
  await app.startRun();
  await expect(app.dialog).toContainText("40 V on the leads");
  await expect(app.dialog).toContainText("An output may still be on: check the front panel.");
  await expect(app.dialog).not.toContainText("Output is off");
  await expect(app.runBar).toContainText("Unknown");
  await app.answerPrompt("Do not start");
  await expect(app.main).toContainText(LEFT_ON);
});
