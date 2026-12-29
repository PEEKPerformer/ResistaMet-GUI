// The behaviour suite: the built UI against a simulated backend.
//
// There is no web server and no port to collide on: harness/bundle.ts answers
// the page's own origin from dist/, and every test starts a backend of its own.

import { defineConfig } from "@playwright/test";
import { chromium, webkit } from "./e2e/harness/browsers.ts";

const viewport = { width: 1440, height: 900 };

export default defineConfig({
  testDir: "e2e",
  testIgnore: ["visual/**", "docs/**", "installed/**"],
  globalSetup: "./e2e/harness/build.ts",
  fullyParallel: true,
  workers: 2,
  forbidOnly: !!process.env.CI,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: { actionTimeout: 10_000, trace: "retain-on-failure", screenshot: "only-on-failure" },
  projects: [
    { name: "chromium", use: { ...chromium, viewport } },
    { name: "webkit", use: { ...webkit, viewport } },
  ],
});
