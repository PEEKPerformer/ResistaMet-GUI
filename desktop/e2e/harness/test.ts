// `test` with a backend of its own and the app open on it.
//
// A backend per test, not per worker: it starts in under a second, and no
// test can leave a run, a profile or a dead process behind for the next one.

import { test as base } from "@playwright/test";
import { App } from "./app.ts";
import { Backend } from "./backend.ts";
import { serveBundle } from "./bundle.ts";

interface Options {
  /** Whether the backend is started on the simulator. */
  simulate: boolean;
  /** What the simulated instrument measures, as the backend's own arguments:
   *  ["--sim-resistance", "1e8"]. */
  simulator: string[];
}

interface Fixtures {
  backend: Backend;
  app: App;
}

export const test = base.extend<Fixtures & Options>({
  simulate: [true, { option: true }],
  simulator: [[], { option: true }],

  backend: async ({ simulate, simulator }, use, testInfo) => {
    const backend = new Backend(testInfo.outputPath("backend"), simulate, simulator);
    await backend.start();
    await use(backend);
    await backend.close();
    if (testInfo.status !== testInfo.expectedStatus) {
      await testInfo.attach("backend log", { body: backend.log(), contentType: "text/plain" });
    }
  },

  app: async ({ context, page, backend, browserName }, use) => {
    await serveBundle(context);
    const faults: string[] = [];
    page.on("pageerror", (error) => {
      // WebKit's word for "the plot was resized twice in one frame".
      if (String(error).includes("ResizeObserver loop")) return;
      // And for a command sent to a backend that is gone. Were the backend
      // refusing the page, the app would never have connected.
      if (browserName === "webkit" && String(error).includes("due to access control checks")) return;
      faults.push(String(error));
    });
    page.on("console", (message) => {
      // Not in WebKit, which holds its own <select> internals to the policy.
      if (browserName === "chromium" && /Content.Security.Policy/i.test(message.text())) faults.push(message.text());
    });
    await use(new App(page, backend));
    // Whatever a spec looked at, the page must not have thrown or been
    // refused something by the policy the shell ships with.
    if (faults.length > 0) throw new Error(`The page reported:\n${faults.join("\n")}`);
  },
});

export { expect } from "@playwright/test";
