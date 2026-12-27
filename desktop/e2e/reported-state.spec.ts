import type { App } from "./harness/app.ts";
import type { Backend } from "./harness/backend.ts";
import { expect, test } from "./harness/test.ts";

/** A resistance run that asks for 4-wire. */
async function fourWireRun(app: App, backend: Backend): Promise<void> {
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { res_measurement_type: "4-wire" } });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await expect(app.runBar).toContainText(/On\s*[\d.]+ V/);
}

/** An item of the reported list. */
const item = (app: App, text: string) => app.main.locator("li[data-state]").filter({ hasText: text });

test("4-wire is said to be so on the instrument's own word, also after a reload", async ({ app, backend, page }) => {
  await fourWireRun(app, backend);
  const wires = item(app, "4-wire");
  await expect(wires).toHaveAttribute("data-state", "reported");
  await expect(item(app, "Front terminals")).toHaveAttribute("data-state", "reported");
  await page.reload();
  await expect(wires).toHaveAttribute("data-state", "reported");
});

test("a sense key pressed during a run stops it, says what that did, and one key starts it right", async ({ app, backend }) => {
  await fourWireRun(app, backend);
  await backend.press("2-wire");
  const notice = app.main.getByRole("alert");
  await expect(notice).toContainText("Stopped: the instrument reports 2-wire.");
  await expect(notice).toContainText("This run asked for 4-wire.");
  await expect(notice).toContainText(/Output is off\. .* in \S+\.csv/);
  await expect(app.runBar).toContainText(/Output, read back \d/);
  const [first] = await backend.dataFiles("Ada");

  await notice.getByRole("button", { name: "Start film 3 again" }).click();
  await expect(app.runBar).toContainText(/On\s*[\d.]+ V/);
  await expect(notice).toBeHidden();
  await expect(item(app, "4-wire")).toHaveAttribute("data-state", "reported");
  // The stopped run keeps its rows, in a file of its own.
  const files = await backend.dataFiles("Ada");
  expect(files).toHaveLength(2);
  expect(files).toContain(first);
});

test.describe("with a sense relay that does not follow", () => {
  // This firmware's word for it has never been held against a bench recording.
  const idn = "KEITHLEY INSTRUMENTS INC.,MODEL 2420,1,C11   Nov  4 1997 13:21:05/A02  /D/H";
  test.use({ instrument: { idn, ignores: ":SYST:RSEN" } });

  test("a report nobody has confirmed on a bench is called that, during the run and at its end", async ({ app, backend }) => {
    await fourWireRun(app, backend);
    const said = "Not confirmed: the instrument reports 2-wire.";
    await expect(app.main.getByRole("status").filter({ hasText: said })).toContainText("the run goes on");
    await expect(item(app, "Asked 4-wire, reports 2-wire")).toHaveAttribute("data-state", "wrong");
    await expect(app.runBar).toContainText(/On/);

    await app.stop();
    const notice = app.main.getByRole("alert").filter({ hasText: said });
    await expect(notice).toContainText("If it is right,");
    // Once, and without a key that would only end the same way.
    await expect(app.main.getByText(said)).toHaveCount(1);
    await expect(notice.getByRole("button", { name: /again$/ })).toHaveCount(0);
  });
});

test("van der Pauw shows 4-wire as asked until a wiring has been read, and stops when it is not", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3", view: "vdp" });
  await app.startRun();
  await expect(item(app, "4-wire")).toHaveAttribute("data-state", "asked");
  await app.measureWiring(1);
  await expect(item(app, "4-wire")).toHaveAttribute("data-state", "reported");
  // Pressed while the leads are being moved.
  await backend.press("2-wire");
  await app.main.getByRole("button", { name: /^Measure/ }).click();
  await expect(app.main.getByRole("alert")).toContainText("Stopped: the instrument reports 2-wire.");
});

test.describe("with an instrument that takes its time", () => {
  test.use({ instrument: { readingS: 0.25 } });

  test("a sweep shows its wires as asked until its first leg is in", async ({ app }) => {
    await app.open({ operator: "Ada", sample: "film 3", view: "sweep" });
    await app.setField("Points", "13");
    await app.main.getByRole("button", { name: "More" }).click();
    await app.main.getByRole("radio", { name: "Up and back" }).check({ force: true });
    await app.startRun();
    await expect(item(app, "2-wire")).toHaveAttribute("data-state", "asked");
    // The second leg is going.
    await expect(item(app, "2-wire")).toHaveAttribute("data-state", "reported");
    await expect(app.runBar).toContainText("On");
  });
});
