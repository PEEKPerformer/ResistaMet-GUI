// Settings as a person uses them, and what is in config.json afterwards.

import { join } from "node:path";
import { silencedToday } from "./harness/backend.ts";
import { expect, test } from "./harness/test.ts";

test("a changed setting is on the disk at once, and says what it was until it is put back", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Timing");
  await app.enter("Rate", "4");
  await expect(app.main).toContainText("Was 10 Hz.");
  await expect(app.main).toContainText(/Stored \d/);
  expect((await backend.config()).user_settings.Ada.measurement.sampling_rate).toBe(4);

  await app.main.getByRole("button", { name: "Undo Rate" }).click();
  await expect(app.box("Rate")).toHaveValue("10.00");
  await expect(app.main).not.toContainText("Was 10 Hz.");
  await expect.poll(async () => (await backend.config()).user_settings.Ada.measurement.sampling_rate).toBe(10);
});

test("a number is stored when the next click is anywhere else, and still there after a reload", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Timing");
  // Typed and not entered when the click lands on another view.
  await app.box("Rate").click();
  await app.page.keyboard.type("4");
  await app.goTo("I-V sweep");
  await expect.poll(async () => (await backend.config()).user_settings?.Ada?.measurement?.sampling_rate).toBe(4);

  await app.page.reload();
  await app.expectConnected();
  await app.openSettings("Timing");
  await expect(app.box("Rate")).toHaveValue("4.000");
});

test("a new default names the screen that has its own value, and can be used there", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.setField("Rate", "5");
  await app.openSettings("Timing");
  await app.enter("Rate", "4");
  await expect(app.main).toContainText("Resistance is set to 5 Hz.");

  await app.main.getByRole("button", { name: "Use this Rate in Resistance" }).click();
  await expect(app.main).not.toContainText("Resistance is set to");
  await app.goTo("Resistance");
  await expect(app.field("Rate")).toHaveValue("4.00");
});

test("a refused number is not stored, and the bar says which", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  const before = await backend.call("GET", "/profiles/Ada");
  await app.openSettings("Timing");
  await app.enter("Filter count", "2.5");
  await expect(app.main.getByRole("status")).toContainText("Not stored: Filter count, whole numbers only");
  await app.enter("Rate", "5000");
  await expect(app.main.getByRole("status")).toContainText("Rate, above 100.0 hz");
  expect(await backend.call("GET", "/profiles/Ada")).toEqual(before);
});

test("another source for a sweep brings a range of its own, in its own unit, and says so", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("I-V sweep");
  await expect(app.row("Current limit")).toContainText("mA");
  await app.enter("To", "5 V");
  await app.main.getByRole("radio", { name: "Current" }).check();
  await expect(app.main).toContainText("Now in amps: range, step and limit are reset to 0 to 1 mA, 50 µA, 2 V.");
  await expect(app.row("Voltage limit")).toContainText("V");
  const stored = async () => {
    const { sweep_source, sweep_start, sweep_stop, sweep_step, sweep_compliance } = (await backend.call("GET", "/profiles/Ada")).measurement;
    return [sweep_source, sweep_start, sweep_stop, sweep_step, sweep_compliance];
  };
  // 5 V would have been 5 A.
  await expect.poll(stored).toEqual(["current", 0, 1e-3, 50e-6, 2]);
  await app.enter("To", "2 mA");
  await expect(app.main).not.toContainText("Now in amps");
  await expect.poll(stored).toEqual(["current", 0, 2e-3, 50e-6, 2]);

  // Back as it was, with the numbers it had: 1 by itself would be 1 A.
  await expect(app.main.getByRole("button", { name: "Undo To" })).toBeHidden();
  await app.main.getByRole("button", { name: "Undo Source" }).click();
  await expect.poll(stored).toEqual(["voltage", 0, 1, 0.05, 0.1]);
});

test("a thickness is asked for with its unit in Settings too", async ({ app, backend }) => {
  await backend.addOperator("Ada");
  // From before the unit was asked for: it keeps its value and shows its unit.
  await backend.call("PATCH", "/profiles/Ada", { measurement: { fpp_thickness_um: 525 } });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Four-point probe");
  await expect(app.box("Thickness")).toHaveValue("525.0");
  await expect(app.row("Thickness")).toContainText("µm");
  await app.openSettings("van der Pauw");
  await app.enter("Thickness", "150");
  await expect(app.row("Thickness")).toContainText("Add the unit: 150 nm or 150 µm");
  await app.enter("Thickness", "150 nm");
  await expect.poll(async () => (await backend.call("GET", "/profiles/Ada")).measurement.vdp_thickness_cm).toBe(1.5e-5);
});

test("a section goes back to the program's defaults, and each value back from there", async ({ app, backend }) => {
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { nplc: 5, sampling_rate: 2, vsource_voltage: 3 } });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Timing");
  await app.main.getByRole("button", { name: "Back to defaults" }).click();
  await expect(app.box("NPLC")).toHaveValue("1.000");
  await app.main.getByRole("button", { name: "Undo NPLC" }).click();
  await expect(app.box("NPLC")).toHaveValue("5.000");
  // Only what this section shows: the voltage is another section's.
  await expect
    .poll(async () => {
      const { nplc, sampling_rate, vsource_voltage } = (await backend.call("GET", "/profiles/Ada")).measurement;
      return [nplc, sampling_rate, vsource_voltage];
    })
    .toEqual([5, 10, 3]);
});

test("a cable null is in sight and can be taken out", async ({ app, backend }) => {
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { res_cable_null: 0.35 } });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Resistance");
  await expect(app.box("Cable null")).toHaveValue("350.0");
  await app.enter("Cable null", "0");
  await expect.poll(async () => (await backend.call("GET", "/profiles/Ada")).measurement.res_cable_null).toBe(0);
});

test("a silenced voltage warning is called that, and one press ends it", async ({ app, backend }) => {
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { ...silencedToday(62), safety_voltage_warn_v: 60 } });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Voltage warning");
  await expect(app.main).toContainText("Ada is not asked again today, up to 62 V");
  await expect(app.main).toContainText("A run of Ada that can put more than 62 V on the leads asks before its output turns on.");
  await expect(app.main).toContainText("30 V to 60 V is not asked about");
  await app.main.getByRole("button", { name: "Ask again" }).click();
  await expect(app.main).not.toContainText("Ada is not asked");
  await expect(app.main).toContainText("A run of Ada that can put 60 V or more on the leads asks before its output turns on.");
  await expect.poll(async () => (await backend.config()).user_settings.Ada.measurement).toMatchObject({ safety_voltage_warn_silenced_until: null, safety_voltage_warn_silenced_v: null });
});

test("the instrument that answers is named with what it is", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Instrument");
  await expect(app.main).toContainText("Keithley 2420");
  // The simulator's own serial number, and the data sheet's corner of a 2420.
  await expect(app.main).toContainText("9999999");
  await expect(app.main).toContainText("66.00 W");
});

test("where nothing answers says what to check and what is on the bus, and is not stored", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Instrument");
  await app.box("Address").fill("GPIB0::9::INSTR");
  await app.main.getByRole("button", { name: "Ask, then use" }).click();
  await expect(app.main).toContainText("Nothing answers at GPIB0::9::INSTR");
  await expect(app.main).toContainText("Check that the instrument is on");
  const address = async () => (await backend.call("GET", "/profiles/Ada")).measurement.gpib_address;
  expect(await address()).toBe("GPIB0::24::INSTR");
  // What was typed is still there after a look elsewhere.
  await app.goTo("Resistance");
  await app.openSettings("Instrument");
  await expect(app.box("Address")).toHaveValue("GPIB0::9::INSTR");
});

test("a search says when this PC's own address is not among what it finds", async ({ app, backend }) => {
  await backend.addOperator("Ada");
  await backend.call("PATCH", "/profiles/Ada", { measurement: { gpib_address: "GPIB0::9::INSTR" } });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Instrument");
  await app.main.getByRole("button", { name: "Find instruments" }).click();
  await expect(app.main).toContainText("Nothing answers at GPIB0::9::INSTR");
  // What it did find is one press from being used.
  await app.main.getByRole("button", { name: "Use GPIB0::24::INSTR" }).click();
  await expect(app.main).toContainText("Keithley 2420");
  await expect(app.main).not.toContainText("Nothing answers at");
  await expect.poll(async () => (await backend.call("GET", "/profiles/Ada")).measurement.gpib_address).toBe("GPIB0::24::INSTR");
});

test("an address can be used unasked, and is called unverified until something answers there", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Instrument");
  await expect(app.main).toContainText("Keithley 2420");
  await app.box("Address").fill("GPIB0::9::INSTR");
  await app.main.getByRole("button", { name: "Use without asking" }).click();
  await expect(app.main).toContainText("Not asked yet");
  await expect(app.main).toContainText("nothing has answered there");
  expect((await backend.call("GET", "/profiles/Ada")).measurement.gpib_address).toBe("GPIB0::9::INSTR");
});

test("a question from a run goes on top, and what was typed is there after it", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Instrument");
  await app.box("Address").fill("GPIB0::9::INSTR");
  // Another client starts a run that asks about its voltage.
  const run = { mode: "source_v", sample_name: "other", username: "Ada", overrides: { vsource_voltage: 40 } };
  await backend.call("POST", "/session/start", run);
  await expect(app.dialog).toContainText("40 V on the leads and on other");
  await app.answerPrompt("Do not start");
  await expect(app.box("Address")).toHaveValue("GPIB0::9::INSTR");
});

test("the sensor's own words, now", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Aux sensor");
  await expect(app.main.getByRole("combobox", { name: "Kind" })).toContainText("K-type thermocouple");
  await app.main.getByRole("button", { name: "Read once" }).click();
  // The simulated thermocouple is at 25 °C.
  await expect(app.main).toContainText(/Sample \(K-type\)2[45]\.\d+ °C/);
  await app.enter("Port", "ASRL9::INSTR");
  await app.main.getByRole("button", { name: "Read once" }).click();
  await expect(app.main).toContainText("nothing found at ASRL9::INSTR");
});

test("nothing on a page of Settings lies over another field", async ({ app, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  for (const width of [1024, 1280, 1440]) {
    await page.setViewportSize({ width, height: 800 });
    for (const section of ["AI agents", "Files", "Timing", "Four-point probe", "Voltage warning"]) {
      await app.openSettings(section);
      // What can be typed or pressed, by what it is called and where it is.
      const boxes = await app.main.locator("section input:not([type=radio]), section select, section [role=radiogroup], section [role=switch]").evaluateAll((all) =>
        all.map((one) => {
          const { x, y, width, height } = one.getBoundingClientRect();
          // A choice is as wide as its words, whatever room it was given.
          return { name: one.closest("label")?.textContent ?? one.getAttribute("aria-label"), x, y, right: x + Math.max(width, one.scrollWidth), bottom: y + height };
        }),
      );
      expect(boxes.length).toBeGreaterThan(0);
      for (const box of boxes) {
        expect(box.right - box.x, `${box.name} at ${width}`).toBeGreaterThan(24);
        const over = boxes.filter((other) => other !== box && other.x < box.right - 1 && box.x < other.right - 1 && other.y < box.bottom - 1 && box.y < other.bottom - 1);
        expect(over.map(({ name }) => name), `over ${box.name} at ${width}`).toEqual([]);
      }
    }
  }
});

test("agents are let in, and held to limits, for the whole PC", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("AI agents");
  await app.main.getByRole("switch", { name: "Allow AI agents to connect" }).check();
  await expect.poll(async () => (await backend.call("GET", "/agents")).enabled).toBe(true);
  await app.enter("Most voltage", "12");
  await backend.addOperator("Grace");
  await expect.poll(async () => (await backend.call("GET", "/profiles/Grace")).agent_limits.max_voltage_v).toBe(12);
});

test("About names the program and the code that is running", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("About");
  const { version, commit } = await backend.call("GET", "/health");
  await expect(app.main).toContainText(version);
  await expect(app.main).toContainText(commit.slice(0, 8));
  await expect(app.main).toContainText("https://doi.org/10.5281/zenodo.19919751");
});

test("About has the licence of every package in the installer", async ({ app }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("About");
  await app.main.getByRole("button", { name: "All licenses" }).click();
  const licences = app.main.getByLabel("All licenses", { exact: true }).last();
  await expect(licences).toContainText(/fastapi [\d.]+ \| MIT/);
  await expect(licences).toContainText(/react-dom [\d.]+ \| MIT/);
  await expect(licences).toContainText(/tauri [\d.]+ \| Apache-2.0 OR MIT/);
  await expect(licences).toContainText("Mozilla Public License Version 2.0");
});

const V1 = join(import.meta.dirname, "..", "..", "tests", "fixtures", "v1_config", "v1.13.1.json");

test("version 1 operators come in as chosen, with what stays behind and why", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Version 1 settings");
  await app.box("config.json of version 1").fill(V1);
  await app.main.getByRole("button", { name: "Show what is in it" }).click();
  await expect(app.main).toContainText("measured with the leads of that day; null them again");
  // Shown, and nothing stored yet.
  expect((await backend.config()).users).toEqual(["Ada"]);

  await app.main.getByRole("switch", { name: "Bo" }).uncheck();
  await app.main.getByRole("button", { name: /^Bring in/ }).click();
  await expect(app.main).toContainText("Brought in: Ana, Cy");
  expect((await backend.config()).users.sort()).toEqual(["Ada", "Ana", "Cy"]);
});

test.describe("without an instrument", () => {
  // Nothing in here may reach a bus: practice is on before anything is asked.
  test.use({ simulate: false });

  test("practice says so everywhere, keeps its files apart, and ends with the program", async ({ app, backend }) => {
    await app.open({ operator: "Ada", sample: "film 3" });
    const badge = app.rail.getByText("Simulated", { exact: true });
    await expect(badge).toBeHidden();
    await app.openSettings("Instrument");
    await app.main.getByRole("button", { name: "Practice without an instrument" }).click();
    await expect(app.main).toContainText("Keithley 2420");
    await expect(badge).toBeVisible();
    // The address of the real one is not to be set by what answers here.
    await expect(app.box("Address")).toBeHidden();

    await app.goTo("Resistance");
    await expect(badge).toBeVisible();
    await app.startRun();
    await app.measureMore(2);
    await app.stop();
    await expect.poll(async () => (await backend.dataFiles("Ada", "_simulated")).length).toBe(1);
    expect((await backend.dataFiles("Ada", "_simulated"))[0]).toContain("SIMULATED");
    expect(await backend.dataFiles("Ada")).toEqual([]);
    await expect.poll(async () => (await backend.dataFile("Ada", "_simulated")).header.simulated).toBe("true");

    // Back on the real one, nothing has answered: what was simulated is gone.
    await app.openSettings("Instrument");
    await expect(app.main).toContainText("2-wire, front terminals");
    await app.main.getByRole("button", { name: "Back to the real instrument" }).click();
    await expect(badge).toBeHidden();
    await expect(app.main).toContainText("Not asked yet");
    await expect(app.main).not.toContainText("Keithley 2420");
    await expect(app.main).not.toContainText("front terminals");

    await app.main.getByRole("button", { name: "Practice without an instrument" }).click();
    await expect(badge).toBeVisible();
    await backend.restart();
    await expect(badge).toBeHidden({ timeout: 15_000 });
  });
});

test("the page on the instrument says when it was last calibrated, where it knows", async ({ app, page }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openSettings("Instrument");
  await expect(app.main).toContainText("Firmware");
  await expect(app.main).not.toContainText("Last calibrated");      // the simulated one never was
  await page.route("**/instruments/identify", async (route) => {
    const reply = await route.fetch();
    await route.fulfill({ response: reply, json: { ...(await reply.json()), last_calibrated: "2009-01-21" } });
  });
  await app.main.getByRole("button", { name: "Ask again" }).click();
  await expect(app.main).toContainText(/Last calibrated\s*January 21, 2009/);
});
