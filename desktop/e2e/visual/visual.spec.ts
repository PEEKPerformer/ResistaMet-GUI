// Each scene in both themes, at the window's first size and at its smallest.
//
//   npm run e2e:visual -- -u           take the pictures to compare with
//   npm run e2e:visual                 compare
//   RECORD=1 npm run e2e:visual -- -u  record the scenes again first

import { expect, test } from "@playwright/test";
import { record, replay, type Scene } from "./recording.ts";

const SIZES = [
  { width: 1440, height: 900 },
  { width: 1024, height: 640 },
];

const SCENES: Scene[] = [
  {
    name: "resistance-running",
    remembered: { operator: "Ada", sample: "film 3" },
    play: async (app) => {
      await app.startRun();
      await app.measureMore(30);
      await app.mark();
      await app.measureMore(10);
    },
    shown: (app) => app.expectMeasuring(),
  },
  {
    name: "vdp-result",
    remembered: { operator: "Ada", sample: "film 3", view: "vdp" },
    play: async (app) => {
      await app.startRun();
      for (let wiring = 1; wiring <= 4; wiring += 1) await app.measureWiring(wiring);
      await expect(app.badge("Done")).toBeVisible();
    },
    shown: (app) => expect(app.startButton).toBeEnabled(),
  },
];

for (const scene of SCENES) {
  test(scene.name, async ({ page, browser }, testInfo) => {
    if (process.env.RECORD) await record(scene, browser, testInfo.outputPath("backend"));
    await page.clock.setFixedTime("2026-01-05T10:00:00Z");
    const app = await replay(scene, page);
    for (const theme of ["dark", "light"] as const) {
      await page.emulateMedia({ colorScheme: theme });
      await app.open({ ...scene.remembered, theme: "system" });
      for (const size of SIZES) {
        await page.setViewportSize(size);
        await scene.shown(app);
        await page.waitForLoadState("networkidle");
        await expect.soft(page).toHaveScreenshot(`${scene.name}-${theme}-${size.width}x${size.height}.png`);
      }
    }
  });
}
