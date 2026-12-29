// The app as its operator sees it. Specs speak through this class, so what a
// button is called, or where a state is shown, is written down once.

import { expect, type Locator, type Page } from "@playwright/test";
import type { Backend } from "./backend.ts";
import { ORIGIN } from "./bundle.ts";

export type Mode = "Resistance" | "Voltage source" | "Current source" | "Four-point probe" | "I-V sweep" | "van der Pauw";

/** What this launch of the app has been told so far. */
export interface Remembered {
  operator?: string;
  sample?: string;
  view?: "resistance" | "source_v" | "source_i" | "four_point" | "sweep" | "vdp" | "results";
  theme?: "dark" | "light" | "system";
}

/** "reading 1 260", "mean of 183 readings", "12 samples". */
const COUNT = /\breading (\d[\d\s]*)|(\d[\d\s]*) (?:readings|samples)/;

export class App {
  constructor(
    readonly page: Page,
    private readonly backend: Pick<Backend, "url" | "token" | "addOperator" | "call">,
  ) {}

  /** Open the app as a first launch, or as one whose operator has already
   *  said who they are and what the sample is called. */
  async open(remembered: Remembered = {}): Promise<void> {
    const { operator = null, sample = "", view = "resistance", theme = "dark" } = remembered;
    if (operator !== null) await this.backend.addOperator(operator);
    // Once: a reload must find what the app itself stored, not this again.
    await this.page.addInitScript(
      ({ lasting, launch }) => {
        if (localStorage.getItem("resistamet.ui") === null) localStorage.setItem("resistamet.ui", lasting);
        if (sessionStorage.getItem("resistamet.launch") === null) sessionStorage.setItem("resistamet.launch", launch);
      },
      { lasting: JSON.stringify({ view, theme }), launch: JSON.stringify({ username: operator, sample }) },
    );
    await this.launch();
  }

  /** Start the app with whatever this browser remembers. */
  async launch(): Promise<void> {
    await this.page.goto(`${ORIGIN}/?backend=${this.backend.url}&token=${this.backend.token}`);
    await this.expectConnected();
  }

  // --- the frame ------------------------------------------------------------

  get main(): Locator {
    return this.page.getByRole("main");
  }

  /** The output lamp, what is being measured, Pause, Mark and Stop. */
  get runBar(): Locator {
    return this.page.getByRole("banner", { name: "Run" });
  }

  /** The views, the log, and who is measuring. */
  get rail(): Locator {
    return this.page.getByRole("navigation", { name: "Measurements" });
  }

  /** What is open: a dialog, or a question that has to be answered. */
  get dialog(): Locator {
    return this.page.getByRole("dialog").or(this.page.getByRole("alertdialog"));
  }

  get log(): Locator {
    return this.page.getByRole("region", { name: "Log" });
  }

  get sample(): Locator {
    return this.main.getByRole("textbox", { name: /^(Next sample|Sample)$/ });
  }

  /** Type the sample's name, and see that the field has it: now and then WebKit
   *  drops what Playwright puts into a field just as something else closes. */
  async nameSample(name: string): Promise<void> {
    await expect(async () => {
      await this.sample.fill(name);
      await expect(this.sample).toHaveValue(name, { timeout: 1000 });
    }).toPass({ timeout: 10_000 });
  }

  async expectConnected(): Promise<void> {
    await expect(this.runBar).toBeVisible();
    await expect(this.runBar).not.toContainText(/Connecting|no contact/);
  }

  /** By its whole name: "Resistance" is also the start of a test's. */
  railEntry(name: string): Locator {
    return this.rail.getByRole("button", { name: new RegExp(`^${name.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&")}( running)?$`) });
  }

  async goTo(view: Mode | "Results"): Promise<void> {
    const entry = this.railEntry(view);
    await entry.click();
    await expect(entry).toHaveAttribute("aria-current", "page");
  }

  /** Open a named test, whose screen has its title. */
  async openTest(title: string): Promise<void> {
    await this.railEntry(title).click();
    await expect(this.main.getByRole("heading", { name: title, exact: true })).toBeVisible();
  }

  /** What the run's test came to, or comes to so far. */
  get testResult(): Locator {
    return this.main.getByRole("region", { name: "Test result" });
  }

  /** Keep what is on the screen as a test, and go to it. */
  async saveAsTest(name: string): Promise<void> {
    await this.main.getByRole("button", { name: "More" }).click();
    await this.main.getByRole("button", { name: "Save as a test" }).click();
    await this.dialog.getByRole("textbox", { name: "Name" }).fill(name);
    await this.dialog.getByRole("button", { name: "Save", exact: true }).click();
    await expect(this.main.getByRole("heading", { name, exact: true })).toBeVisible();
  }

  /** Pick a profile in the operator dialog, or make it if it is new. */
  async selectOperator(name: string): Promise<void> {
    // Nobody has been chosen: the question comes by itself, once the names
    // have been read.
    if (await this.rail.getByText("none", { exact: true }).isVisible()) await expect(this.dialog).toBeVisible();
    else await this.rail.getByRole("button", { name: "Change operator" }).click();
    const { users } = await this.backend.call("GET", "/users");
    if (users.includes(name)) {
      await this.dialog.getByRole("button", { name, exact: true }).click();
    } else {
      // The only name asked for on a first launch, later one beside the others.
      await this.dialog.getByRole("textbox", { name: /^(Name|New operator)$/ }).fill(name);
      await this.page.keyboard.press("Enter");
    }
    await expect(this.dialog).toBeHidden();
    await expect(this.rail).toContainText(name);
  }

  // --- settings, on a view or in Settings -----------------------------------

  /** A settings row: its label, control, unit and whatever is said under it. */
  row(label: string, within: Locator = this.main): Locator {
    return within.locator("label").filter({ has: this.page.getByText(label, { exact: true }) });
  }

  /** The control in a settings row. */
  field(label: string, within: Locator = this.main): Locator {
    return this.row(label, within).locator("input, select, [role=switch]").first();
  }

  /** Click into a field, type over what is there, and leave it. Not fill():
   *  the field changes its text on focus, which drops fill()'s selection. */
  async setField(label: string, value: string, within: Locator = this.main): Promise<void> {
    const field = this.field(label, within);
    await field.click();
    await field.press("ControlOrMeta+a");
    await field.pressSequentially(value);
    await field.press("Tab");
  }

  /** The section list in Settings. */
  get sections(): Locator {
    return this.page.getByRole("navigation", { name: "Settings" });
  }

  async openSettings(section: string): Promise<void> {
    if (!(await this.sections.isVisible())) await this.rail.getByRole("button", { name: "Settings" }).click();
    await this.sections.getByRole("button", { name: section, exact: true }).click();
    await expect(this.main.getByRole("heading", { level: 1, name: section })).toBeVisible();
  }

  /** A text or number box in Settings, by the start of its label. */
  box(label: string): Locator {
    return this.main.getByRole("textbox", { name: label });
  }

  /** Type over what a box holds and go on to the next field. */
  async enter(label: string, value: string): Promise<void> {
    const box = this.box(label);
    await box.click();
    await box.press("ControlOrMeta+a");
    await box.pressSequentially(value);
    await box.press("Tab");
  }

  // --- a run ----------------------------------------------------------------

  /** What a finished run came to, on the views that show it as a card. */
  get result(): Locator {
    return this.main.getByRole("region", { name: "Result", exact: true });
  }

  get startButton(): Locator {
    return this.main.getByRole("button", { name: /^Start\b/ });
  }

  async startRun(): Promise<void> {
    await this.startButton.click();
  }

  async pause(): Promise<void> {
    await this.runBar.getByRole("button", { name: "Pause" }).click();
    await expect(this.badge("Paused").or(this.badge("last reading before the pause"))).toBeVisible();
  }

  async resume(): Promise<void> {
    await this.runBar.getByRole("button", { name: "Resume" }).click();
    await this.expectMeasuring();
  }

  async mark(): Promise<void> {
    await this.runBar.getByRole("button", { name: "Mark" }).click();
  }

  async stop(): Promise<void> {
    await this.runBar.getByRole("button", { name: /^Stop/ }).click();
  }

  /** Answer the question the run is waiting on. */
  async answerPrompt(answer: string): Promise<void> {
    await this.dialog.getByRole("button", { name: answer }).click();
    await expect(this.dialog).toBeHidden();
  }

  /** van der Pauw: one of the four wirings under the drawing, with what it
   *  read. */
  wiring(n: number): Locator {
    return this.main.getByRole("listitem").filter({ hasText: `Wiring ${n}` });
  }

  /** van der Pauw: the leads are on wiring `n` of 4; measure it, and wait for
   *  its reading, or for the end of the run after the last. */
  async measureWiring(n: number): Promise<void> {
    await expect(this.main.getByText(`wiring ${n} of 4`)).toBeVisible();
    await this.main.getByRole("button", { name: /^Measure/ }).click();
    await expect(n < 4 ? this.wiring(n).getByText("Ω") : this.startButton).toBeVisible();
  }

  /** The run's state, beside the view's title. */
  badge(text: string | RegExp): Locator {
    return this.main.getByText(text, typeof text === "string" ? { exact: true } : {});
  }

  async expectMeasuring(): Promise<void> {
    await expect(this.badge("Measuring").or(this.badge(/^reading /))).toBeVisible();
  }

  async expectEnded(reason: string): Promise<void> {
    const onCard = reason === "user stop" ? /Stopped after/ : new RegExp(reason);
    await expect(this.badge(`ended: ${reason}`).or(this.result.getByText(onCard))).toBeVisible();
  }

  /** How many readings the screen says it has. */
  async samples(): Promise<number> {
    const text = (await this.main.getByText(COUNT).first().textContent()) ?? "";
    const [, before, after] = COUNT.exec(text) ?? [];
    return Number((before ?? after ?? "").replace(/\s/g, ""));
  }

  /** Wait for that many more readings than are on screen now. */
  async measureMore(count: number): Promise<void> {
    await expect(this.main.getByText(COUNT).first()).toBeVisible();
    const target = (await this.samples()) + count;
    await expect.poll(() => this.samples()).toBeGreaterThanOrEqual(target);
  }
}
