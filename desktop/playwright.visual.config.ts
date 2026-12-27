// Pictures of the UI, compared with the ones taken on this machine before a
// change. The baselines are not committed: fonts differ between machines, and
// the pictures are for looking at, not a gate.

import { defineConfig } from "@playwright/test";
import { chromium } from "./e2e/harness/browsers.ts";

export default defineConfig({
  testDir: "e2e/visual",
  outputDir: "test-results-visual",
  snapshotPathTemplate: "e2e/visual/.baselines/{arg}{ext}",
  globalSetup: "./e2e/harness/build.ts",
  workers: 2,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: "list",
  use: {
    ...chromium,
    locale: "en-US",
    timezoneId: "UTC",
    contextOptions: { reducedMotion: "reduce" },
  },
});
