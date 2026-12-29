// Takes the pictures of the documentation (e2e/docs/pictures.spec.ts) and puts
// them into docs/screenshots:
//
//   npm run docs:pictures
//
// One machine's fonts are not another's, so they are not compared with anything.

import { defineConfig } from "@playwright/test";
import { chromium } from "./e2e/harness/browsers.ts";

// The simulated backend writes the hour into file names and headers.
process.env.TZ = "UTC";

export default defineConfig({
  testDir: "e2e/docs",
  outputDir: "test-results-docs",
  globalSetup: "./e2e/harness/build.ts",
  workers: 2,
  timeout: 90_000,
  expect: { timeout: 10_000 },
  reporter: "list",
  use: {
    ...chromium,
    // The size the window opens with (tauri.conf.json).
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 1.5,
    colorScheme: "light",
    locale: "en-US",
    timezoneId: "UTC",
    contextOptions: { reducedMotion: "reduce" },
    actionTimeout: 10_000,
  },
});
