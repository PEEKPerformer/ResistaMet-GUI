import type { BrowserContext } from "@playwright/test";
import { App } from "./harness/app.ts";
import type { Backend } from "./harness/backend.ts";
import { expect, test } from "./harness/test.ts";

/** A second window on the same backend, opened while a run is going. */
async function anotherWindow(context: BrowserContext, backend: Backend): Promise<App> {
  const other = new App(await context.newPage(), backend);
  await other.launch();
  return other;
}

test("a run is the same run in every window, and either one can stop it", async ({ app, backend, context }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.measureMore(2);
  const other = await anotherWindow(context, backend);
  // Not asked who is measuring: Ada is.
  await expect(other.dialog).toBeHidden();
  await expect(other.runBar).toContainText(/Resistance\s*film 3/);
  await expect(other.runBar).toContainText(/On\s*[\d.]+ V/);
  await expect(other.rail).toContainText("Operator of this run");

  await other.runBar.getByRole("button", { name: "Pause" }).click();
  await expect(app.runBar).toContainText("Paused, output on");
  await other.stop();
  await expect(app.runBar).toContainText(/Output, read back \d/);
  await expect(other.runBar).toContainText(/Output, read back \d/);
  // Now it may start one of its own, so it asks.
  await expect(other.dialog).toContainText("Who is measuring?");
  expect((await backend.dataFile("Ada")).footer.end_reason).toBe("user_stop");
});

test("a question is asked in every window and answered once", async ({ app, backend, context }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "source_v" });
  const other = await anotherWindow(context, backend);
  await other.selectOperator("Ada");
  await app.setField("Voltage", "40");
  await app.startRun();
  await expect(app.dialog).toContainText("40 V on the leads");
  await expect(other.dialog).toContainText("40 V on the leads and on film 3");
  await other.answerPrompt("Do not start");
  await expect(app.dialog).toBeHidden();
  expect(await backend.dataFiles("Ada")).toEqual([]);
});

test("a window that is reloaded in the middle of a run comes back to it, with Stop", async ({ app, backend, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.measureMore(3);
  await page.reload();
  await expect(app.runBar).toContainText(/Resistance\s*film 3/);
  await expect(app.runBar).toContainText(/On\s*[\d.]+ V/);
  await app.measureMore(2);
  const shown = await app.samples();
  await app.stop();
  await expect(app.runBar).toContainText(/Output, read back \d/);
  const file = await backend.dataFile("Ada");
  expect(file.rows.length).toBeGreaterThanOrEqual(shown);
  expect(file.footer.end_reason).toBe("user_stop");
});

test("Stop is sent even when this window knows of no run", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.expectConnected();
  // The run begins and Stop is pressed before anything has been heard of it.
  await app.page.route("**/session", (route) => route.abort());
  await app.page.routeWebSocket(/events/, (socket) => socket.close());
  await backend.call("POST", "/session/start", { mode: "resistance", sample_name: "film 3", username: "Ada" });
  await app.stop();
  await expect.poll(async () => (await backend.call("GET", "/session")).state).toBe("idle");
  expect((await backend.dataFiles("Ada")).length).toBeLessThanOrEqual(1);
});

test("a result is shown to the operator whose run it was, and counts up nobody else's sample", async ({ app, backend, context }) => {
  await backend.addOperator("Bob");
  await app.open({ operator: "Ada", sample: "film 3" });
  const other = await anotherWindow(context, backend);
  await other.selectOperator("Bob");
  await other.sample.fill("film 3");
  await app.startRun();
  await app.measureMore(3);
  await app.stop();
  await expect(app.result).toContainText(/100\.\d+ ± 0\.\d+ Ω/);
  await expect(app.sample).toHaveValue("film 4");
  await expect(other.startButton).toBeEnabled();
  await expect(other.runBar).toContainText(/Output, read back \d/);
  await expect(other.result).toBeHidden();
  await expect(other.sample).toHaveValue("film 3");

  // Bob sits down at Ada's window, and she comes back.
  for (const name of ["Bob", "Ada"]) {
    await app.selectOperator(name);
    await expect(app.startButton).toBeVisible();
    await expect(app.result).toBeHidden();
  }
});
