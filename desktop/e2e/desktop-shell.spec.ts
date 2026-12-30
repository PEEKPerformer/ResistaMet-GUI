import { join } from "node:path";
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

test.describe("in the middle of a sweep leg", () => {
  test.use({ instrument: { readingS: 0.5 } });

  test("closing the window says how long the output stays on", async ({ app, backend, page }) => {
    const shell = await DesktopShell.around(page, backend);
    await backend.addOperator("Ada");
    await backend.call("PATCH", "/profiles/Ada", { measurement: { sweep_delay: 0.45, sweep_stop: 1, sweep_step: 0.05 } });
    await app.open({ operator: "Ada", sample: "film 3", view: "sweep" });
    await app.startRun();
    await expect(app.runBar).toContainText(/On/);
    await shell.emit("close-requested");
    await expect(app.dialog).toContainText(/This leg cannot be interrupted: the output stays on until it ends, in about \d+\s?s\. The app closes when it is off\./);
    if (process.env.SHOT) await page.screenshot({ path: process.env.SHOT });
    await app.dialog.getByRole("button", { name: "Stop and exit" }).click();
    await expect.poll(() => shell.commands).toContain("confirm_close");
    // The window stays until the shell ends it, and goes on saying so.
    await expect(app.dialog).toContainText("This leg cannot be interrupted");
  });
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

test("a first launch says where the files go beside the name, and the next asks only who", async ({ app, backend, page, context }) => {
  await DesktopShell.around(page, backend, { data_folder_state: () => FOLDER });
  await app.open();
  await expect(app.dialog).toContainText(`Files go to ${FOLDER.folder}`);
  await app.selectOperator("Ada");

  const next = await context.newPage();
  await DesktopShell.around(next, backend, { data_folder_state: () => FOLDER });
  await next.goto("http://localhost:1420/");
  await expect(next.getByRole("alertdialog").getByRole("button", { name: "Ada" })).toBeFocused();

  // A folder that was chosen and is gone is another matter.
  const gone = await context.newPage();
  await DesktopShell.around(gone, backend, { data_folder_state: () => ({ ...FOLDER, chosen: true, unavailable: "/Volumes/lab/data" }) });
  await gone.goto("http://localhost:1420/");
  await expect(gone.getByRole("dialog")).toContainText("/Volumes/lab/data");
});

test("a folder half typed is still there after a question from a run", async ({ app, backend, page }) => {
  const shell = await DesktopShell.around(page, backend, { data_folder_state: () => ({ ...FOLDER, chosen: true }) });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Data folder");
  await app.box("Folder").fill("/Volumes/lab/ad");
  await backend.call("POST", "/session/start", { mode: "source_v", sample_name: "other", username: "Ada", overrides: { vsource_voltage: 40 } });
  await app.answerPrompt("Do not start");
  await expect(app.box("Folder")).toHaveValue("/Volumes/lab/ad");
  expect(shell.commands).not.toContain("set_data_folder");
});

test("the file that is picked is read, and About says where the logs are", async ({ app, backend, page }) => {
  const v1 = join(import.meta.dirname, "..", "..", "tests", "fixtures", "v1_config", "v1.13.1.json");
  await DesktopShell.around(page, backend, { pick_settings_file: () => v1, log_folder: () => "/Users/ada/Library/Logs/resistamet" });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Version 1 settings");
  await app.main.getByRole("button", { name: "Browse" }).click();
  await expect(app.main.getByRole("button", { name: "Bring in Ana, Bo, Cy" })).toBeEnabled();
  await app.openSettings("About");
  await expect(app.main).toContainText("/Users/ada/Library/Logs/resistamet");
});

test("a simulated instrument is called so on every view", async ({ app, backend, page }) => {
  await DesktopShell.around(page, backend);
  await app.open({ operator: "Ada", sample: "film 3" });
  await expect(app.rail).toContainText("Simulated");
  await app.goTo("Results");
  await expect(app.rail).toContainText("Simulated");
});

test("the documentation opens in the person's browser, and the window stays where it is", async ({ app, backend, page, context }) => {
  const opened: string[] = [];
  let broken = false;
  await DesktopShell.around(page, backend, {
    open_documentation: ({ place }) => {
      if (broken) throw new Error("no browser");
      opened.push(place);
    },
  });
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { gpib_address: "GPIB0::5::INSTR" } });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.runBar.getByRole("button", { name: "What to check" }).click();
  await app.main.getByRole("link", { name: "What to do" }).click();
  await expect.poll(() => opened).toEqual(["troubleshooting/#what-a-failed-connection-says"]);

  await app.openSettings("About");
  await app.main.getByRole("link", { name: "Documentation" }).click();
  await expect.poll(() => opened.at(-1)).toBe("");
  // Where no browser opens, the address can be typed into one.
  broken = true;
  await app.main.getByRole("link", { name: "Documentation" }).click();
  await expect(app.main).toContainText("The browser did not open: https://bfer.land/ResistaMet-GUI/");
  expect(context.pages()).toHaveLength(1);
  expect(page.url()).toContain("localhost:1420");
});
