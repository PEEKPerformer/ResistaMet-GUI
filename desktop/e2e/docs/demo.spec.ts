// The moving picture of the README: a film of five spots, played on the
// simulated instrument. Writes numbered frames and how long each is shown.

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "../harness/test.ts";

const FRAMES = process.env.DEMO_FRAMES ?? "";
const THEME = (process.env.DEMO_THEME ?? "light") as "light" | "dark";
const CLOCK = "2026-01-14T10:20:00Z";

test.skip(!FRAMES, "only when a folder for the frames is named");
test.use({ instrument: { ohms: 80.2, noise: 1.2e-3, clock: CLOCK, readingS: 0.1 }, viewport: { width: 1198, height: 812 }, deviceScaleFactor: 1.5 });

test("the demo", async ({ app, backend, page }) => {
  test.setTimeout(120_000);
  mkdirSync(FRAMES, { recursive: true });
  await page.clock.install({ time: CLOCK });
  await app.open({ operator: "Ada", theme: THEME, sample: "wafer 07", view: "four_point" });
  await app.main.getByRole("combobox", { name: "Film" }).selectOption("circle");
  await app.setField("Diameter", "50.8");
  await app.setField("Thickness", "200 nm");
  await app.setField("Current", "1 mA");
  await page.getByRole("radio", { name: "5 points" }).click();
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
  await page.mouse.move(0, 0);

  const shown: string[] = [];
  let n = 0, filming = true;
  const film = (async () => {
    while (filming) {
      const began = performance.now();
      const name = `f${String(n++).padStart(4, "0")}.png`;
      await page.screenshot({ path: join(FRAMES, name), caret: "hide" });
      await new Promise((done) => setTimeout(done, Math.max(0, 80 - (performance.now() - began))));
      shown.push(`${name} ${Math.round(performance.now() - began)}`);
    }
  })();
  const wait = (ms: number) => new Promise((done) => setTimeout(done, ms));

  await wait(700);
  for (const [i, ohms] of [80.2, 80.9, 79.6, 80.4, 82.3].entries()) {
    await backend.connectSample(ohms);
    await app.main.getByRole("button", { name: `Start spot ${i + 1}`, exact: true }).click();
    await page.mouse.move(0, 0);
    await expect(app.main.getByRole("button", { name: `Start spot ${i + 2}`, exact: true })).toBeEnabled();
    await wait(900);
  }
  await wait(1200);
  filming = false;
  await film;
  writeFileSync(join(FRAMES, "shown.txt"), shown.join("\n"));
});
