// The Windows app as its installer leaves it, from the first start to the
// uninstaller (e2e/installed/windows.spec.ts). desktop.yml runs it on a machine
// that has never had ResistaMet; the Mac has installed/mac.sh.

import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "e2e/installed",
  outputDir: "test-results-installed",
  workers: 1,
  timeout: 10 * 60_000,
  expect: { timeout: 20_000 },
  reporter: "list",
  use: { actionTimeout: 20_000 },
});
