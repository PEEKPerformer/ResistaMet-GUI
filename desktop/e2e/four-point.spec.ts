// The four-point screen: films made of spots, from the first place of the
// probe to the table and the decisions on disk.
//
// The simulated film reads V/I = 100 Ω between the inner tips wherever it is
// probed. An endless sheet then has Rs = K · V/I with the profile's K of
// 4.532, and a 50.8 mm wafer probed at 1.016 mm F2 = 4.517 (ASTM F84, Table 3
// at s/D = 0.02), so 453.2 and 451.7 Ω/sq.

import { readFile } from "node:fs/promises";
import type { Locator, Page } from "@playwright/test";
import type { App, Remembered } from "./harness/app.ts";
import type { Backend } from "./harness/backend.ts";
import { parseDataFile } from "./harness/dataFile.ts";
import { recordedRun } from "./harness/recordedRuns.ts";
import { expect, test } from "./harness/test.ts";

const FILM: Remembered = { operator: "Ada", sample: "film 3", view: "four_point" };

class FourPoint {
  constructor(
    readonly page: Page,
    readonly app: App,
    readonly backend: Backend,
  ) {}

  get spots(): Locator {
    return this.page.getByRole("table", { name: "Spots" });
  }

  get result(): Locator {
    return this.page.getByRole("region", { name: "Result", exact: true });
  }

  start(spot: number): Locator {
    return this.app.main.getByRole("button", { name: `Start spot ${spot}`, exact: true });
  }

  key(name: string): Locator {
    return this.app.main.getByRole("button", { name, exact: true });
  }

  async enter(label: string, value: string): Promise<void> {
    await this.app.setField(label, value);
  }

  async film(shape: string, sizes: Record<string, string> = {}): Promise<void> {
    await this.app.main.getByRole("combobox", { name: "Film" }).selectOption(shape);
    for (const [label, value] of Object.entries(sizes)) await this.enter(label, value);
  }

  /** So many readings, and the spot ends by itself. */
  async readings(count: number): Promise<void> {
    await this.key("More").click();
    await this.enter("Readings per spot", String(count));
    await this.key("Less").click();
  }

  async measure(spot: number): Promise<void> {
    await expect(this.start(spot)).toBeEnabled();
    await this.start(spot).click();
    await expect(this.start(spot + 1)).toBeVisible();
  }

  async pick(spot: number): Promise<void> {
    await this.spots.getByRole("button", { name: String(spot), exact: true }).click();
  }

  /** What is on disk for Ada, by file name. */
  async files(): Promise<Map<string, string>> {
    const names = await this.backend.dataFiles("Ada");
    return new Map(await Promise.all(names.map(async (name) => [name, await readFile(this.backend.path("measurement_data", "Ada", name), "utf8")] as const)));
  }

  async runs() {
    return [...(await this.files())].filter(([name]) => name.includes("_4PP_")).map(([, text]) => parseDataFile(text));
  }
}

const four = test.extend<{ fp: FourPoint }>({
  fp: async ({ app, page, backend }, use) => use(new FourPoint(page, app, backend)),
});

four("places need the film's size: the pattern waits for it, and a press leads there", async ({ app, fp, page }) => {
  await app.open(FILM);
  const film = page.getByRole("combobox", { name: "Film" });
  await app.main.getByRole("button", { name: "A place needs the film’s size" }).click();
  await expect(film).toBeFocused();
  await page.getByRole("radio", { name: "9 points" }).click();
  await expect(film).toBeFocused();
  const missing = app.main.getByRole("button", { name: "9 points need the film’s size" });
  await expect(missing).toBeVisible();
  // A hand can press beside a field that is off; Playwright takes the label for off too.
  await app.main.getByText("x, mm").click({ force: true });
  await expect(film).toBeFocused();
  // The thickness is led to in the same way.
  await app.main.getByRole("button", { name: "ρ needs the thickness" }).click();
  await expect(page.getByRole("textbox", { name: "Thickness" })).toBeFocused();

  await fp.film("circle", { Diameter: "50.8" });
  await expect(app.main.getByText(/Spot 1, 1 of 9, at x/)).toBeVisible();
  await expect(missing).toBeHidden();
});

four("five places on a wafer, one after the other, by Enter", async ({ app, fp, page }) => {
  await app.open(FILM);
  await fp.film("circle", { Diameter: "50.8" });
  await fp.readings(3);
  await page.getByRole("radio", { name: "5 points" }).click();
  await expect(app.main.getByText("Spot 1, 1 of 5, at x 0.0, y 0.0 mm")).toBeVisible();
  await fp.start(1).click();

  for (let spot = 2; spot <= 6; spot++) {
    await expect(app.main).toContainText("Output is off. Lift the probe.");
    // Enter starts the next, wherever the pointer is: the hands are at the probe.
    await expect(fp.start(spot)).toBeEnabled();
    if (spot < 6) await page.keyboard.press("Enter");
    if (spot < 6) await expect(fp.start(spot + 1)).toBeVisible();
  }
  await expect(app.main).toContainText("Every place of the pattern has its spot.");
  // One Enter too many measures nothing.
  await expect(fp.start(6)).not.toHaveAttribute("aria-keyshortcuts");
  await page.keyboard.press("Enter");
  await expect(fp.start(6)).toBeEnabled();
  await expect(fp.spots.getByRole("row")).toHaveCount(6);
  await expect(fp.result).toContainText("mean of 5 spots on film 3");
  // The number is the file's, with its ±, and what that leaves out is said once.
  const { rs } = JSON.parse([...(await fp.files())].find(([name]) => name.endsWith("_map.json"))![1]);
  expect(rs.mean).toBeCloseTo(451.7, 1);
  const [, mean, u] = /(\d+) ± (\d+) Ω\/sq/.exec((await fp.result.locator(".spoken").first().textContent())!)!;
  expect([Number(mean), Number(u)]).toEqual([Math.round(rs.mean), Math.round(rs.u)]);
  await expect(app.main.getByText("Not in it: probe spacing, thickness, position.")).toHaveCount(1);
  await page.getByRole("radio", { name: "Maps" }).click();
  await expect(app.main.getByRole("table", { name: "Maps" })).toContainText(`${mean} ± ${u} Ω/sq`);
  await page.getByRole("radio", { name: "Table" }).click();

  const runs = await fp.runs();
  // Half the 25.4 mm radius along each axis, to 0.1 mm.
  expect(runs.map(({ header: h }) => [h["spot.index"], h["spot.x_mm"], h["spot.y_mm"]])).toEqual([
    ["1", "0.0", "0.0"],
    ["2", "12.7", "0.0"],
    ["3", "0.0", "12.7"],
    ["4", "-12.7", "0.0"],
    ["5", "0.0", "-12.7"],
  ]);
  expect(new Set(runs.map(({ header }) => header["spot.map_id"])).size).toBe(1);
});

four("the size is entered once, switches the correction in sight, and is in the file once and the same", async ({ app, fp }) => {
  await app.open(FILM);
  await expect(app.main).toContainText("Rs = 4.532 × V/I");
  await expect(app.main).toContainText("ρ needs the thickness");
  await fp.readings(2);
  await fp.measure(1);

  await fp.film("circle");
  await expect(app.main).toContainText("Enter the film’s size.");
  // Once, and not again in the backend's words for each setting it is kept in.
  await expect(app.main).not.toContainText(/(Diameter|Shape|for Rs):/);
  await fp.enter("Diameter", "50.8");
  await expect(app.main).toContainText("Switched from K.");
  await expect(app.main).toContainText("Rs = 4.517 × V/I");
  await fp.enter("Thickness", "500 nm");
  await expect(app.main).toContainText("ρ = Rs × t");
  await fp.measure(2);
  await expect(app.main).toContainText("not all measured with the same correction (K or F84)");

  const [endless, wafer] = await fp.runs();
  expect(endless?.header).toMatchObject({ "params.method": "legacy", "spot.sample.shape": "unbounded" });
  expect(wafer?.header).toMatchObject({ "params.method": "f84", "params.diameter_cm": "5.08", "spot.sample.shape": "circle", "spot.sample.diameter_mm": "50.8", "params.thickness_um": "0.5" });
  expect(Number(endless?.footer["spot_stats.rs.mean"])).toBeCloseTo(453.2, 1);
  expect(Number(wafer?.footer["spot_stats.rs.mean"])).toBeCloseTo(451.7, 1);
});

four("the film test is measured on this screen, and what it holds has no field", async ({ app, fp }) => {
  await app.open(FILM);
  await fp.key("More").click();
  await expect(app.main).toContainText("As in the profile.");
  await expect(app.main.getByLabel("Read at +I and −I")).toBeVisible();
  await expect(fp.key("Save as a test")).toBeVisible();

  await app.openTest("Film sheet resistance (four-point)");
  await fp.key("More").click();
  await expect(app.main).toContainText("As in the test.");
  await expect(app.main.getByLabel("Read at +I and −I")).toBeHidden();
  await expect(app.main.getByRole("textbox", { name: "K", exact: true })).toBeHidden();
  // One, in the test's own heading.
  await expect(fp.key("Save as a test")).toHaveCount(1);
  await fp.enter("Readings per spot", "3");
  await expect(app.main).toContainText("1 value differs from the test.");
  await fp.key("Less").click();

  await fp.measure(1);
  // The number is the screen's own; the test says what it does not cover.
  await expect(fp.result).toContainText("spot 1 on film 3");
  await expect(app.testResult).toContainText("It does not correct for a probe near an edge.");
  const [run] = await fp.runs();
  expect(run?.header).toMatchObject({ "test.id": "film_sheet_resistance", "params.k_factor": "4.532", "spot.index": "1" });
  expect(run?.rows).toHaveLength(3);
});

four("a running spot shows what the instrument reports, and Stop ends it as a spot", async ({ app, fp }) => {
  await app.open(FILM);
  await fp.readings(0);
  await fp.start(1).click();
  await expect(app.main).toContainText(/mean of \d+ readings/);
  await expect(app.main).toContainText("Leave the probe down");
  await expect(app.main.locator("li[data-state]").filter({ hasText: "4-wire" })).toHaveAttribute("data-state", "reported");
  await app.stop();
  await expect(fp.result).toContainText("spot 1 on film 3");
  await expect(app.main).toContainText("Output is off. Lift the probe.");
});

four("a spot stopped by a pressed sense key is measured again in its own place", async ({ app, backend, fp }) => {
  await app.open(FILM);
  await fp.film("circle", { Diameter: "50.8" });
  await fp.readings(0);
  await fp.enter("x, mm", "5");
  await fp.enter("y, mm", "0");
  await fp.start(1).click();
  await expect(app.main).toContainText(/mean of \d+ readings/);
  await backend.press("2-wire");
  const notice = app.main.getByRole("alert");
  await expect(notice).toContainText("This run asked for 4-wire.");
  await notice.getByRole("button", { name: "Start film 3 again" }).click();
  await expect(app.main).toContainText(/Spot 1\s*mean of \d+ readings/);
  await app.stop();
  await expect(app.main).toContainText("Output is off. Lift the probe.");
  // Two files, one place: the later one is the spot.
  const spots = (await fp.runs()).map(({ header }) => [header["spot.index"], header["spot.x_mm"], header["spot.map_id"]]);
  expect(spots).toHaveLength(2);
  expect(spots[1]).toEqual(spots[0]);
  expect(spots[0]?.slice(0, 2)).toEqual(["1", "5.0"]);
});

four("a profile with two sizes is asked about before anything is measured", async ({ app, backend, fp }) => {
  await backend.addOperator("Ada");
  // A 10 mm square as an outline only: Rs was worked out for an endless sheet.
  await backend.call("PATCH", "/profiles/Ada", { measurement: { fpp_sample_shape: "rectangle", fpp_sample_length_mm: 10, fpp_sample_width_mm: 10 } });
  await app.open({ view: "four_point" });
  await expect(app.dialog).toBeVisible();
  await app.selectOperator("Ada");
  await app.nameSample("film 3");
  await expect(app.main).toContainText("Which size is the film?");
  await expect(app.main).toContainText("places spots on 10 × 10 mm and works out Rs for an infinite sheet");
  await expect(app.main).toContainText("Choose the film’s size.");
  // Pressed all the same: it takes the operator to the reason, not to a run.
  await fp.start(1).click({ force: true });
  expect(await backend.dataFiles("Ada")).toEqual([]);

  await fp.key("10 × 10 mm").click();
  await expect(app.main).not.toContainText("Which size is the film?");
  await fp.readings(2);
  await fp.measure(1);
  const [run] = await fp.runs();
  expect(run?.header).toMatchObject({ "params.geometry": "square", "params.diameter_cm": "1.0", "spot.sample.width_mm": "10.0" });
});

four("a slipped spot is left out with a reason, and its file is not touched", async ({ app, fp }) => {
  await app.open(FILM);
  await fp.readings(2);
  await fp.measure(1);
  await fp.measure(2);
  const before = await fp.files();

  await fp.pick(2);
  await fp.key("Leave out").click();
  await expect(app.main.getByRole("button", { name: "Leave out" })).toBeDisabled();
  await fp.app.main.getByLabel("Why leave out spot 2?").fill("probe slipped");
  await app.page.keyboard.press("Enter");
  await expect(fp.result).toContainText("spot 1 on film 3, 1 left out");
  await expect(fp.spots.getByRole("row").nth(2)).toContainText("probe slipped");
  await expect(app.main).toContainText("Left out by Ada");
  // The list of maps says the same as the display.
  await app.page.getByRole("radio", { name: "Maps" }).click();
  await expect(app.main.getByRole("table", { name: "Maps" })).toContainText("2, 1 out");
  await app.page.getByRole("radio", { name: "Table" }).click();

  const after = await fp.files();
  for (const [name, text] of before) if (name.includes("_4PP_")) expect(after.get(name)).toBe(text);
  const read = (end: string) => JSON.parse([...after].find(([name]) => name.endsWith(end))![1]);
  expect(read("_map_edits.json").edits).toEqual([expect.objectContaining({ action: "exclude", by: "Ada", reason: "probe slipped" })]);
  expect(read("_map.json").rs.n).toBe(1);

  await fp.key("Count it again").click();
  await expect(fp.result).toContainText("mean of 2 spots on film 3");
});

four("a spot left out on the screen is out of the map's file, of the record and of today's films", async ({ app, fp, page }) => {
  await app.open(FILM);
  await fp.readings(2);
  await fp.measure(1);
  // With its size entered the second spot is worked out by F84: 451.7, not
  // 453.2, and the mean of the two is 452.45.
  await fp.film("circle", { Diameter: "50.8" });
  await fp.measure(2);
  const map = async () => JSON.parse([...(await fp.files())].find(([name]) => name.endsWith("_map.json"))![1]);
  expect((await map()).rs.mean).toBeCloseTo(452.45, 2);

  await fp.pick(2);
  await fp.key("Leave out").click();
  await app.main.getByLabel("Why leave out spot 2?").fill("probe slipped");
  await page.keyboard.press("Enter");
  await expect(fp.result).toContainText("spot 1 on film 3, 1 left out");
  expect((await map()).rs.mean).toBeCloseTo(453.2, 6);

  await app.nameSample("film 4");
  const today = page.getByRole("region", { name: "Films, today's samples" });
  await expect(today).toContainText(/film 3.*453.*1 spot left out/);

  await app.goTo("Results");
  const film = page.getByRole("table", { name: "Runs" }).getByRole("row").filter({ has: page.getByRole("button", { name: "film 3", exact: true }) });
  await expect(film).toContainText("453");
  await expect(film).not.toContainText("452");
  await expect(film).toContainText("1 spot left out");
});

four("a run that may not take a spot is said to be left out, and a person can choose it", async ({ app, backend, fp, page }) => {
  await app.open(FILM);
  await fp.readings(30);
  await fp.measure(1);
  const map = async () => JSON.parse([...(await fp.files())].find(([name]) => name.endsWith("_map.json"))![1]);
  const mapId = (await map()).map_id;

  // An agent measures the same spot, and one of another film under the same map.
  const agent = await backend.asAgent();
  for (const [index, sample] of [[1, "film 3"], [2, "film 9"]] as const) {
    await agent("POST", "/session/start", { mode: "four_point", username: "Ada", sample_name: sample, overrides: { fpp_samples: 5 }, spot: { map_id: mapId, index, label: "x" } });
    await expect.poll(async () => (await backend.call("GET", "/session")).state).toBe("idle");
  }
  await expect(app.main).toContainText("Not used for spot 1: measured by an agent.");
  await expect(app.main).toContainText("Not used for spot 2: of another sample, film 9.");
  await expect(fp.result).toContainText("spot 1 on film 3");
  expect(await map()).toMatchObject({ sample: "film 3", rs: { n: 1 } });

  // Measured again, but stopped short: the first run stays the spot.
  await fp.pick(1);
  await fp.key("Redo").click();
  await fp.key("Redo spot 1").click();
  await expect(app.main).toContainText(/mean of \d+ readings/);
  await app.stop();
  const short = app.main.locator("div").filter({ hasText: /^Not used for spot 1: stopped after \d+ of 30 readings\./ }).last();
  await expect(short).toBeVisible();
  expect((await map()).spots[0].stats.n).toBe(30);

  await fp.key("Export").click();
  await expect(app.main.getByText(/^Saved in/)).toContainText("_spots.csv");
  const table = [...(await fp.files())].find(([name]) => name.endsWith("_spots.csv"))![1];
  expect(table).toMatch(/run_not_used\.\d: .*spot 2, .*of another sample, film 9/);

  await short.getByRole("button", { name: "Use it" }).click();
  await expect(app.main).toContainText("Not used for spot 1: Ada chose another run of the spot.");
  expect((await map()).spots[0].stats.n).toBeLessThan(30);

  await app.goTo("Results");
  const film = page.getByRole("table", { name: "Runs" }).getByRole("row").filter({ has: page.getByRole("button", { name: "film 3", exact: true }) });
  await expect(film).toContainText("3 runs not used");
});

four("a spot is measured again, and its place put right", async ({ app, fp }) => {
  await app.open(FILM);
  await fp.film("circle", { Diameter: "50.8" });
  await fp.readings(2);
  await fp.enter("x, mm", "5");
  await fp.measure(1);
  await fp.pick(1);
  await fp.key("Redo").click();
  await expect(app.main).toContainText("Spot 1 again, at x 5.0, y 0.0 mm");
  await fp.key("Redo spot 1").click();
  await expect(fp.start(2)).toBeVisible();
  expect((await fp.runs()).map(({ header }) => header["spot.index"])).toEqual(["1", "1"]);
  await expect(fp.spots.getByRole("row")).toHaveCount(2);

  await fp.key("Move").click();
  await fp.enter("Was at x", "40");
  await app.main.getByRole("form", { name: "Spot 1" }).getByRole("button", { name: "Move" }).click();
  await expect(app.main).toContainText("off the sample");
  await fp.enter("Was at x", "18");
  await app.main.getByRole("form", { name: "Spot 1" }).getByRole("button", { name: "Move" }).click();
  // The outer tip is then 5.8 spacings from the rim.
  await expect(app.main.getByRole("button", { name: /^Spot 1, .*x 18\.0, y 0\.0 mm/ })).toBeVisible();
});

four("a film is gone on with after the app was closed", async ({ app, fp, page }) => {
  await app.open(FILM);
  await fp.readings(2);
  await fp.measure(1);
  await fp.measure(2);
  // As on the next launch: what belongs to one is gone, and the map with it.
  await page.evaluate(() => sessionStorage.clear());
  await app.launch();
  await expect(fp.start(1)).toBeVisible();
  await page.getByRole("button", { name: /^Continue the map of/ }).click();
  await expect(fp.start(3)).toBeVisible();
  await fp.measure(3);
  const runs = await fp.runs();
  expect(new Set(runs.map(({ header }) => header["spot.map_id"])).size).toBe(1);

  // A new map asks nothing, because nothing is lost: the other is in the list.
  await page.getByRole("radio", { name: "Maps" }).click();
  await fp.key("New map").click();
  await expect(fp.start(1)).toBeVisible();
  await expect(page.getByRole("button", { name: /^Continue the map of/ })).toHaveCount(1);
});

four("an export says which files it wrote, and they are there", async ({ app, backend, fp }) => {
  await app.open(FILM);
  await fp.film("circle", { Diameter: "50.8" });
  await fp.readings(2);
  await fp.enter("x, mm", "3");
  await fp.measure(1);
  await fp.key("Export").click();
  const said = app.main.getByText(/^Saved in/);
  await expect(said).toBeVisible();
  const names = /: (.*)$/.exec((await said.textContent()) ?? "")![1]!.split(", ");
  expect(names.map((name) => /_[a-z]+\.\w+$/.exec(name)?.[0])).toEqual(["_spots.csv", "_rs.svg", "_rs.png"]);
  const [table, svg, png] = await Promise.all(names.map((name) => readFile(backend.path("measurement_data", "Ada", name))));
  // Spot 1, with its place and its Rs, below the comment lines.
  expect(String(table)).toMatch(/\n1,Spot 1,3,0,0,yes,.*,451\.7/);
  expect(String(svg)).toContain("<svg");
  expect(String(png!.subarray(1, 4))).toBe("PNG");
});

four("a tip off the film keeps Start off", async ({ app, backend, fp }) => {
  await app.open(FILM);
  await fp.film("circle", { Diameter: "50.8" });
  // Tip 4 is 1.5 spacings further out, at 26.0 of 25.4 mm.
  await fp.enter("x, mm", "24.5");
  await expect(app.main).toContainText("Tip 4 is off the sample");
  // Pressed all the same: it takes the operator to the reason, not to a run.
  await fp.start(1).click({ force: true });
  expect(await backend.dataFiles("Ada")).toEqual([]);
  await fp.enter("x, mm", "10");
  await expect(fp.start(1)).not.toHaveAttribute("aria-disabled");
});

four("a film the probe does not fit on is not measured, and the way out is said beside Start", async ({ app, fp, page }) => {
  await app.open(FILM);
  await fp.film("circle", { Diameter: "1" });
  await expect(app.main).toContainText("The probe does not fit on this film.");
  await expect(app.startButton).toHaveAttribute("aria-disabled", "true");
  await app.main.getByRole("button", { name: /^The probe does not fit on this film/ }).click();
  await expect(page.getByRole("combobox", { name: "Film" })).toBeFocused();
  await fp.film("endless");
  await expect(fp.start(1)).toBeEnabled();
});

four("the day's films keep their place when the maps come, and the spots theirs when a spot ends", async ({ app, fp, page, backend }) => {
  await backend.leaveRuns("Ada", [1, 2].map((index) => recordedRun({ sample: "film 3", at: Math.floor(Date.now() / 1000) - 10 * index, mean: 450, spot: { film: "film-1", index } })));
  let letGo = (): void => undefined;
  const held = new Promise<void>((resolve) => (letGo = resolve));
  await page.route(/\/maps\?/, async (route) => {
    await held;
    await route.continue();
  });
  await app.open(FILM);
  const film = page.getByRole("region", { name: "Films, today's samples" }).getByRole("button", { name: /film 3/ });
  const before = await film.boundingBox();
  letGo();
  await expect(app.main.getByRole("region", { name: "Maps of this film" })).toBeVisible();
  expect(await film.boundingBox()).toEqual(before);

  await fp.readings(40);
  await fp.start(1).click();
  const tabs = page.getByRole("radiogroup", { name: "Spots shown as" });
  await expect(app.main).toContainText(/mean of \d+ readings/);
  const running = await tabs.boundingBox();
  await expect(app.main).toContainText("Output is off. Lift the probe.");
  // The lit frame of a run is 3 px wider than the thin one after it.
  expect(Math.abs((await tabs.boundingBox())!.y - running!.y)).toBeLessThanOrEqual(3);
});

four("a long name leaves what the hands do in sight, and stays in its half of the display", async ({ app, fp, page }) => {
  await page.setViewportSize({ width: 1024, height: 700 });
  await app.open({ ...FILM, sample: "Graphene/PEDOT:PSS composite on PET, batch 2026-12-28-B, wafer 13" });
  await fp.readings(2);
  await fp.measure(1);
  const [next, said, drawing] = await Promise.all([
    app.main.getByRole("button", { name: /^Next film: .*wafer 14$/ }).boundingBox(),
    app.main.getByText("Output is off. Lift the probe.").boundingBox(),
    page.getByRole("radiogroup", { name: "Where the spots go" }).boundingBox(),
  ]);
  expect(next!.x + next!.width).toBeLessThan(drawing!.x);
  // Two lines at most: it had one word to a line.
  expect(said!.width).toBeGreaterThan(4 * said!.height / 2);
});

four("on a laptop 768 pixels high the table shows most of five spots", async ({ app, fp, page }) => {
  await page.setViewportSize({ width: 1366, height: 728 });       // without the taskbar
  await app.open(FILM);
  await fp.readings(2);
  for (const spot of [1, 2, 3, 4, 5]) await fp.measure(spot);
  const table = app.main.getByRole("table").filter({ hasText: "From mean" });
  await expect(table.getByRole("row")).toHaveCount(6);
  // It was two of them, between a large number and the line below the table.
  await expect(table.getByRole("row").nth(4)).toBeInViewport({ ratio: 0.9 });
});

four("the word at the next spot is not written over a spot that is measured", async ({ app, fp, page }) => {
  await app.open(FILM);
  await fp.film("rectangle", { "Length, along probe": "20", Width: "10" });
  await fp.readings(2);
  await page.getByRole("radio", { name: "9 points" }).click();
  for (const spot of [1, 2, 3]) await fp.measure(spot);
  // Spot 4 goes over spot 1, close to the upper edge.
  await expect(app.main.getByText(/Next: Spot 4, 4 of 9, at x 0\.0/)).toBeVisible();
  const word = (await app.main.getByText("next", { exact: true }).boundingBox())!;
  const one = (await app.main.getByRole("button", { name: /^Spot 1\b/ }).boundingBox())!;
  const apart = word.x + word.width <= one.x || one.x + one.width <= word.x || word.y + word.height <= one.y || one.y + one.height <= word.y;
  expect(apart, JSON.stringify({ word, one })).toBe(true);
});

four("a thick film on K says what to expect", async ({ app, fp }) => {
  await app.open(FILM);
  await fp.enter("Thickness", "1016 µm");
  // t/s = 1: 1/F(w/s) − 1 with F = 0.9214 (Smits 1958, Table III).
  await expect(app.main).toContainText("Rs and ρ read about 8.5 % high");
  await fp.film("circle", { Diameter: "50.8" });
  await expect(app.main).toContainText("F(t/s) 0.921");
  await expect(app.main).not.toContainText("8.5 % high");
});

four.describe("on a film of 100 MΩ", () => {
  four.use({ instrument: { ohms: 1e8 } });

  four("the current finder asks with the current it would use, and uses it", async ({ app, fp }) => {
    await app.open(FILM);
    await fp.readings(2);
    await fp.key("More").click();
    await app.main.getByText("Find the current first", { exact: true }).click();
    await fp.key("Less").click();
    await fp.start(1).click();
    const question = app.page.getByRole("alertdialog");
    await expect(question).toContainText("Sample too resistive");
    await expect(question).toContainText("Output is off.");
    const proceed = question.getByRole("button", { name: /^Proceed at/ });
    const [, digits, prefix] = /Proceed at ([\d.]+) (n|µ|m)A/.exec((await proceed.textContent()) ?? "")!;
    await proceed.click();
    // Every reading is at the limit, so the film has no spot yet.
    await expect(app.main).toContainText("1 run not counted");
    await expect(fp.start(1)).toBeVisible();
    const [run] = await fp.runs();
    const amps = Number(digits) * { n: 1e-9, µ: 1e-6, m: 1e-3 }[prefix as "n" | "µ" | "m"];
    expect(Number(run?.header["params.source_current_A"]) / amps).toBeCloseTo(1, 2);
    expect(run?.rows.every((row) => row.compliance === "V_COMP")).toBe(true);
  });
});
