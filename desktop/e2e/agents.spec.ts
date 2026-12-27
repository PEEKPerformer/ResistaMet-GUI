import { expect, test } from "./harness/test.ts";

const AT_40_V = { mode: "source_v", sample_name: "film 9", username: "Ada", overrides: { vsource_voltage: 40 } };

/** The profile lets an agent go to 40 V; whether it does is still asked. */
async function raiseTheAgentLimit(backend: { call: (method: string, path: string, body?: unknown) => Promise<any> }): Promise<void> {
  await backend.call("PATCH", "/profiles/Ada", { agent_limits: { max_voltage_v: 60 } });
}

test("an agent's 40 V run asks whoever is there, says who asked, and cannot be silenced", async ({ app, backend, page }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "results" });
  await raiseTheAgentLimit(backend);
  const agent = await backend.asAgent();
  await agent("POST", "/session/start", AT_40_V);

  await expect(app.dialog).toContainText("40 V on the leads and on film 9");
  await expect(app.dialog).toContainText("Asked for by an AI agent, for Ada");
  await expect(app.dialog.getByRole("radio")).toHaveCount(0);
  await expect(app.runBar).toContainText(/Started by\s*AI agent/);
  // Still so for a window that did not see the run begin.
  await page.reload();
  await expect(app.dialog).toContainText("40 V on the leads and on film 9");
  await expect(app.dialog).toContainText("Asked for by an AI agent, for Ada");

  await app.answerPrompt("Turn on 40 V");
  await expect(app.runBar).toContainText(/above 30 V/);
  await expect(app.runBar).toContainText(/Started by\s*AI agent/);
  await app.stop();
  await expect(app.runBar).toContainText(/Output, read back \d/);
  expect((await backend.dataFile("Ada")).header).toMatchObject({ sample: "film 9", started_by: "agent" });
});

test("a setting an agent changed is announced with what it was, once, and reaches the open view", async ({ app, backend, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.field("Sampling rate")).toHaveValue("10.00");
  const agent = await backend.asAgent();
  await agent("PATCH", "/profiles/Ada", { measurement: { sampling_rate: 4 } });

  const notice = app.main.getByRole("status").filter({ hasText: "An AI agent changed your settings" });
  await expect(notice).toContainText(/Sampling rate\s*10 Hz, now 4 Hz/);
  await expect(app.field("Sampling rate")).toHaveValue("4.000");
  await page.reload();
  await expect(notice).toBeVisible();
  await notice.getByRole("button", { name: "Seen" }).click();
  await expect(notice).toBeHidden();
  await page.reload();
  await app.expectConnected();
  await expect(app.sample).toBeVisible();
  await expect(notice).toBeHidden();
});

test("a change to somebody else's settings waits for them", async ({ app, backend }) => {
  await backend.addOperator("Grace");
  await app.open({ operator: "Ada", sample: "film 3" });
  const agent = await backend.asAgent();
  await agent("PATCH", "/profiles/Grace", { measurement: { sampling_rate: 4 } });
  await agent("PATCH", "/profiles/Ada", { measurement: { nplc: 2 } });
  const notice = app.main.getByRole("status").filter({ hasText: "An AI agent changed your settings" });
  await expect(notice).toContainText("NPLC");
  await expect(notice).not.toContainText("Sampling rate");
  await app.selectOperator("Grace");
  await expect(notice).toContainText("Sampling rate");
  await expect(notice).not.toContainText("NPLC");
});
