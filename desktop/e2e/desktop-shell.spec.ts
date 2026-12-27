import { DesktopShell } from "./harness/desktopShell.ts";
import { expect, test } from "./harness/test.ts";

test("closing the window with nothing going closes it without a word", async ({ app, backend, page }) => {
  const shell = await DesktopShell.around(page, backend);
  await app.open({ operator: "Ada", sample: "film 3" });
  await shell.emit("close-requested");
  await expect.poll(() => shell.commands).toContain("confirm_close");
  await expect(app.dialog).toBeHidden();
});

test("closing the window during a run asks, and only a key answers", async ({ app, backend, page }) => {
  const shell = await DesktopShell.around(page, backend);
  await app.open({ operator: "Ada", sample: "film 3", view: "four_point" });
  await app.startRun();
  await expect(app.runBar).toContainText(/On/);
  await shell.emit("close-requested");
  await expect(app.dialog).toContainText("Stop the Four-point probe run and exit?");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Escape");
  await expect(app.dialog).toBeVisible();
  expect(shell.commands).not.toContain("confirm_close");
  await app.dialog.getByRole("button", { name: "Keep running" }).click();
  await expect(app.dialog).toBeHidden();
  await expect.poll(() => shell.commands).toContain("cancel_close");
  expect((await backend.call("GET", "/session")).state).toBe("running");

  await shell.emit("close-requested");
  await app.dialog.getByRole("button", { name: "Stop and exit" }).click();
  await expect.poll(() => shell.commands).toContain("confirm_close");
});

test("a backend that dies is said over whatever is open, and the one after it knows the output was on", async ({ app, backend, page }) => {
  const shell = await DesktopShell.around(page, backend, { restart_backend: () => backend.start() });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.measureMore(2);
  await app.openSettings("Timing");
  await backend.kill();
  await shell.emit("backend-exited", { code: null, message: "killed" });
  const alert = page.getByRole("alertdialog", { name: "The measurement backend has stopped" });
  await expect(alert).toContainText("An output may still be on: check the front panel.");
  await page.keyboard.press("Escape");
  await expect(alert).toBeVisible();
  await alert.getByRole("button", { name: "Start it again" }).click();
  await expect(alert).toBeHidden();
  await expect(app.main).toContainText("The Resistance run on film 3 was cut off");
  await expect(app.main).toContainText(/Output of \S+ may still be on/);
});

test("a backend that cannot be started says why, and trying again asks for another", async ({ app, backend, page }) => {
  let broken = true;
  const answers = () => {
    if (broken) throw new Error("/opt/resistamet-api: cannot execute binary file");
    return { url: backend.url, token: backend.token };
  };
  const shell = await DesktopShell.around(page, backend, { backend_info: answers, restart_backend: answers });
  await page.goto("http://localhost:1420/");
  await expect(app.main.getByRole("alert")).toContainText("The measurement backend did not start");
  await expect(app.main).toContainText("cannot execute binary file");
  await app.main.getByRole("button", { name: "Try again" }).click();
  await expect.poll(() => shell.commands).toContain("restart_backend");
  await expect(app.main).toContainText("cannot execute binary file");

  broken = false;
  await app.main.getByRole("button", { name: "Try again" }).click();
  await expect(app.dialog).toContainText("Who is measuring?");
});

const FOLDER = { managed: true, folder: "/Users/ada/Documents/ResistaMet", chosen: false, default_folder: "/Users/ada/Documents/ResistaMet", default_is_fallback: false, unavailable: null, legacy: null };

test("where the files go is asked at the first launch and not at the next", async ({ app, backend, page, context }) => {
  await DesktopShell.around(page, backend, { data_folder_state: () => FOLDER });
  await app.open();
  await expect(app.dialog).toContainText("Data folder");
  await app.dialog.getByRole("button", { name: /Cancel|Keep/ }).click();
  await expect(app.dialog).toContainText("Who is measuring?");

  const next = await context.newPage();
  await DesktopShell.around(next, backend, { data_folder_state: () => FOLDER });
  await next.goto("http://localhost:1420/");
  await expect(next.getByRole("alertdialog")).toContainText("Who is measuring?");

  // A folder that was chosen and is gone is another matter.
  const gone = await context.newPage();
  await DesktopShell.around(gone, backend, { data_folder_state: () => ({ ...FOLDER, chosen: true, unavailable: "/Volumes/lab/data" }) });
  await gone.goto("http://localhost:1420/");
  await expect(gone.getByRole("dialog")).toContainText("/Volumes/lab/data");
});

test("the touch-safety question is not under a dialog that was opened from another", async ({ app, backend, page }) => {
  await DesktopShell.around(page, backend, { data_folder_state: () => ({ ...FOLDER, chosen: true }) });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Files & output");
  await app.dialog.getByText("Change…", { exact: true }).click();
  await expect(app.dialog.filter({ hasText: FOLDER.folder }).last()).toBeVisible();
  await backend.call("POST", "/session/start", { mode: "source_v", sample_name: "other", username: "Ada", overrides: { vsource_voltage: 40 } });
  const question = page.getByRole("alertdialog", { name: /40 V on the leads/ });
  await expect(question).toBeVisible();
  await expect(app.dialog).toHaveCount(1);
  await question.getByRole("button", { name: "Do not start" }).click();
  await expect(app.dialog.filter({ hasText: FOLDER.folder }).last()).toBeVisible();
});

test("a simulated instrument is called so on every view", async ({ app, backend, page }) => {
  await DesktopShell.around(page, backend);
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.rail).toContainText("Simulated");
  await app.goTo("Results");
  await expect(app.rail).toContainText("Simulated");
});
