// What a person gets who downloads the installer: it is run, the app is started,
// used without an instrument, closed, installed over and removed. The webview is
// WebView2, whose pages Playwright can hold over its debugging port; the backend
// is the frozen one, and nothing here stands in for the shell.
//
// It installs and removes the app of whoever runs it, so only on GitHub.

import { execFile, spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { cp, mkdir, readdir, readFile } from "node:fs/promises";
import { join } from "node:path";
import { promisify } from "node:util";
import { chromium, expect, test, type Browser } from "@playwright/test";
import { App, type Mode } from "../harness/app.ts";

const run = promisify(execFile);
const PORT = 9333;
const RUNS = 10;
const { LOCALAPPDATA = "", APPDATA = "", USERPROFILE = "", ProgramFiles = "", SETUP = "", MSI = "", SHOTS = "shots" } = process.env;
const FOLDER = join(LOCALAPPDATA, "ResistaMet");
const EXE = join(FOLDER, "resistamet-desktop.exe");
const BACKEND = join(FOLDER, "resistamet-api", "resistamet-api.exe");
const MODES: readonly Mode[] = ["Resistance", "Voltage source", "Current source", "Four-point probe", "I-V sweep", "van der Pauw"];

// The backend's own account of it, for whoever reads why this failed.
test.afterEach(() => cp(join(LOCALAPPDATA, "edu.uconn.adamson.resistamet", "logs"), join(SHOTS, "logs"), { recursive: true }).catch(() => undefined));

test.skip(process.platform !== "win32" || !process.env.CI, "installs and removes the app: only on GitHub");

/** Of the shell and its backend, the ones that are there. */
async function running(): Promise<string[]> {
  const { stdout } = await run("tasklist", ["/fo", "csv", "/nh"]);
  return ["resistamet-desktop.exe", "resistamet-api.exe"].filter((name) => stdout.toLowerCase().includes(`"${name}"`));
}

/** Start the installed program and take hold of its page. */
async function start(exe = EXE): Promise<{ app: App; browser: Browser }> {
  spawn(exe, { detached: true, stdio: "ignore" }).unref();
  let browser: Browser | undefined;
  try {
    await expect(async () => {
      browser ??= await chromium.connectOverCDP(`http://127.0.0.1:${PORT}`);
      expect(browser.contexts()[0]?.pages().length).toBeGreaterThan(0);
    }).toPass({ timeout: 90_000 });
  } catch (reason) {
    await lookAround();
    throw reason;
  }
  const page = browser!.contexts()[0]!.pages()[0]!;
  const app = new App(page, null as never);
  // The first start of a frozen backend unpacks and is looked at by Defender.
  await expect(app.dialog).toContainText("Who is measuring?", { timeout: 150_000 });
  await app.expectConnected();
  return { app, browser: browser! };
}

/** No page to hold: what there is instead, in the log and as a picture of the screen. */
async function lookAround(): Promise<void> {
  const { stdout } = await run("powershell", ["-NoProfile", "-Command", `
    Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'resistamet|webview2' } | Format-List Name, ProcessId, CommandLine
    Get-Process resistamet-desktop -ErrorAction SilentlyContinue | Format-List Id, MainWindowTitle, Responding
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $screen = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $picture = New-Object System.Drawing.Bitmap $screen.Width, $screen.Height
    [System.Drawing.Graphics]::FromImage($picture).CopyFromScreen($screen.Location, [System.Drawing.Point]::Empty, $screen.Size)
    $picture.Save('${join(SHOTS, "0-screen.png")}')
  `]);
  console.log(stdout);
}

/** The window's own close button, not a kill. */
const closeWindow = () => run("powershell", ["-NoProfile", "-Command", "if (-not (Get-Process resistamet-desktop).CloseMainWindow()) { exit 1 }"]);

async function files(folder: string, ending: string): Promise<string[]> {
  if (!existsSync(folder)) return [];
  const names: string[] = await readdir(folder, { recursive: true });
  return names.filter((name) => name.endsWith(ending)).map((name) => join(folder, name));
}

test.beforeAll(async () => {
  // GitHub's user is an administrator, and for one WebView2 takes no arguments
  // from the environment, only from the machine's policies.
  const policy = "HKLM\\Software\\Policies\\Microsoft\\Edge\\WebView2\\AdditionalBrowserArguments";
  await run("reg", ["add", policy, "/v", "resistamet-desktop.exe", "/d", `--remote-debugging-port=${PORT}`, "/f"]);
});

const FOR_ALL = join(ProgramFiles, "ResistaMet", "resistamet-desktop.exe");

test("the package for all users of a PC installs, starts and is removed", async () => {
  const exe = FOR_ALL;
  await mkdir(SHOTS, { recursive: true });
  await run("msiexec", ["/i", MSI, "/qn", "/norestart", "/l*v", join(SHOTS, "msi.log")]);
  expect(existsSync(exe)).toBe(true);
  // Nobody may write where it lies: what it keeps is in the user's folders.
  const { app, browser } = await start(exe);
  await app.page.screenshot({ path: join(SHOTS, "10-for-all-users.png") });
  await closeWindow();
  await expect.poll(running, { timeout: 60_000 }).toEqual([]);
  await browser.close();
  await run("msiexec", ["/x", MSI, "/qn", "/norestart"]);
  expect(existsSync(exe)).toBe(false);
});

test("the app is installed, measures, is closed in a run, updated and removed", async () => {
  await mkdir(SHOTS, { recursive: true });
  const shot = (app: App, name: string) => app.page.screenshot({ path: join(SHOTS, `${name}.png`) });
  const data = join(USERPROFILE, "Documents", "ResistaMet");

  await test.step("install", async () => {
    await run(SETUP, ["/S"]);
    await expect.poll(() => existsSync(EXE) && existsSync(BACKEND), { timeout: 120_000 }).toBe(true);
  });

  const { app, browser } = await test.step("first start, on a PC without VISA", async () => {
    const started = await start();
    await expect(started.app.dialog).toContainText(`Files go to ${data}`);
    // The window asks for more than the smallest screens have. Its shadow counts
    // as part of it here.
    const outside = await started.app.page.evaluate(() => [screenX + outerWidth - screen.availWidth, screenY + outerHeight - screen.availHeight].filter((over) => over > 16));
    expect(outside).toEqual([]);
    await lookAround();
    await shot(started.app, "1-first-start");
    return started;
  });

  await test.step("a name, a sample, and no instrument", async () => {
    await app.page.keyboard.type("Ada");
    await app.page.keyboard.press("Enter");
    await expect(app.dialog).toBeHidden();
    await app.nameSample("film 3");
    await expect(app.runBar).toContainText("No GPIB adapter found", { timeout: 60_000 });
    await shot(app, "2-no-instrument");
    await app.openSettings("Instrument");
    await shot(app, "3-settings-instrument");
    await app.openSettings("About");
    const { version } = JSON.parse(await readFile("package.json", "utf-8")) as { version: string };
    await expect(app.main).toContainText(version);
    await shot(app, "4-about");
  });

  await test.step("a run in practice, to its file", async () => {
    await app.openSettings("Instrument");
    await app.main.getByRole("button", { name: "Practice without an instrument" }).click();
    await expect(app.rail.getByText("Simulated", { exact: true })).toBeVisible();
    await app.goTo("Resistance");
    await app.startRun();
    await app.measureMore(20);
    await shot(app, "5-running");
    await app.stop();
    await expect(app.result).toBeVisible();
    await shot(app, "6-result");
    const written = await files(data, ".csv");
    expect(written).toHaveLength(1);
    expect(await readFile(written[0]!, "utf-8")).toContain("# --- run completed ---");
  });

  await test.step("every run ends with its output read back off", async () => {
    // What Windows does not let go of, a file that is being read or scanned,
    // shows only now and then.
    for (let n = 2; n <= RUNS; n++) {
      await expect(app.runBar).toContainText(/Output, read back/);
      await expect(app.main.getByRole("alert")).toHaveCount(0);
      await app.startRun();
      await app.measureMore(3);
      await app.stop();
      await expect(app.result).toBeVisible();
      await expect.poll(async () => (await files(data, ".csv")).length).toBe(n);
    }
    await expect(app.runBar).toContainText(/Output, read back/);
  });

  await test.step("every screen", async () => {
    for (const mode of [...MODES, "Results"] as const) {
      await app.goTo(mode);
      await shot(app, `7-${mode.toLowerCase().replaceAll(" ", "-")}`);
    }
  });

  await test.step("closed in the middle of a run", async () => {
    await app.goTo("Resistance");
    await app.nameSample("the last film");
    await app.startRun();
    await app.measureMore(5);
    await closeWindow();
    await expect(app.dialog).toContainText("Stop the Resistance run and exit?");
    await shot(app, "8-closing");
    await app.dialog.getByRole("button", { name: "Stop and exit" }).click();
    await expect.poll(running, { timeout: 60_000 }).toEqual([]);
    await browser.close();
    const written = await files(data, ".csv");
    expect(written).toHaveLength(RUNS + 1);
    for (const file of written) expect(await readFile(file, "utf-8")).toContain("# --- run completed ---");
  });

  await test.step("installed over, it knows the operator", async () => {
    await run(SETUP, ["/S"]);
    const again = await start();
    await expect(again.app.dialog.getByRole("button", { name: "Ada" })).toBeFocused();
    await shot(again.app, "9-second-start");
    await again.app.page.keyboard.press("Enter");
    await closeWindow();
    await expect.poll(running, { timeout: 60_000 }).toEqual([]);
    await again.browser.close();
  });

  await test.step("removed, it leaves the data and the settings", async () => {
    await run(join(FOLDER, "uninstall.exe"), ["/S"]);
    // It goes on in a copy of itself.
    await expect.poll(() => existsSync(EXE) || existsSync(BACKEND), { timeout: 120_000 }).toBe(false);
    expect(await files(data, ".csv")).toHaveLength(RUNS + 1);
    expect(await files(APPDATA, "config.json").then((all) => all.filter((file) => file.includes("resistamet")))).toHaveLength(1);
  });

  await test.step("after it the package for all users goes to Program Files, where nobody else may write", async () => {
    // The uninstaller used to leave the old folder in the registry, and the package went there again.
    await run("msiexec", ["/i", MSI, "/qn", "/norestart", "/l*v", join(SHOTS, "msi-after-setup.log")]);
    expect(existsSync(FOR_ALL)).toBe(true);
    expect(existsSync(EXE)).toBe(false);
    await run("msiexec", ["/x", MSI, "/qn", "/norestart"]);
    expect(existsSync(FOR_ALL)).toBe(false);
  });
});
