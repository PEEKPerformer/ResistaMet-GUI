// `test` with a backend of its own and the app open on it.
//
// A backend per test, not per worker: it starts in under a second, and no
// test can leave a run, a profile or a dead process behind for the next one.

import { test as base } from "@playwright/test";
import { App } from "./app.ts";
import { Backend, type Instrument } from "./backend.ts";
import { serveBundle } from "./bundle.ts";

interface Options {
  /** Whether the backend is started on the simulator. */
  simulate: boolean;
  /** `test.use({ instrument: { ohms: 1e6 } })` */
  instrument: Instrument;
}

interface Fixtures {
  backend: Backend;
  app: App;
}

export const test = base.extend<Fixtures & Options>({
  simulate: [true, { option: true }],
  instrument: [{}, { option: true }],

  backend: async ({ simulate, instrument }, use, testInfo) => {
    const backend = new Backend(testInfo.outputPath("backend"), instrument, simulate);
    await backend.start();
    await use(backend);
    await backend.close();
    if (testInfo.status !== testInfo.expectedStatus) {
      await testInfo.attach("backend log", { body: backend.log(), contentType: "text/plain" });
    }
  },

  app: async ({ context, page, backend, browserName, simulate }, use) => {
    await serveBundle(context);
    // The window asks for the instrument when it opens. Without --simulate that
    // would be whatever is on this computer's bus, until practice is on.
    if (!simulate) {
      await context.route("**/instruments/identify", async (route) => {
        // Null when the spec has ended the backend meanwhile: then this request is lost too.
        const session = await backend.call("GET", "/session").catch(() => null);
        if (session === null) await route.abort();
        else if (session.practice) await route.continue();
        else await route.fulfill({ status: 503, json: { detail: "Not in a test." } });
      });
    }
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
