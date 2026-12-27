// A recording is every answer the backend gave to a page that was loaded with
// the app in some state. Loading the page against it shows that state again,
// the same to the pixel, without a backend.
//
// Only HTTP is recorded: a page that loads reads the whole run back from
// GET /session/events, and the socket then has nothing to add.

import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import type { Browser, Page, Request } from "@playwright/test";
import { App, type Remembered } from "../harness/app.ts";
import { Backend } from "../harness/backend.ts";
import { serveBundle } from "../harness/bundle.ts";

export interface Scene {
  name: string;
  remembered: Remembered;
  /** Bring a freshly opened app into the state to be shown. */
  play: (app: App) => Promise<void>;
  /** Wait until that state is on screen. */
  shown: (app: App) => Promise<void>;
}

const file = (scene: Scene) => join(import.meta.dirname, "recordings", `${scene.name}.json`);
const key = (request: Request) => `${request.method()} ${new URL(request.url()).pathname}`;

/** Play the scene on a simulated backend, reload, and keep what it answers. */
export async function record(scene: Scene, browser: Browser, folder: string): Promise<void> {
  const backend = new Backend(folder);
  const context = await browser.newContext();
  try {
    await backend.start();
    await serveBundle(context);
    const app = new App(await context.newPage(), backend);
    await app.open(scene.remembered);
    await scene.play(app);

    const answers: Record<string, unknown> = {};
    await context.route(`${backend.url}/**`, async (route) => {
      const response = await route.fetch();
      answers[key(route.request())] = await response.json();
      await route.fulfill({ response });
    });
    await app.page.reload();
    await scene.shown(app);
    await app.page.waitForLoadState("networkidle");
    await context.unrouteAll({ behavior: "wait" });
    await writeFile(file(scene), JSON.stringify(answers, null, 1) + "\n");
  } finally {
    await context.close();
    await backend.close();
  }
}

/** The app, to be opened on the scene's recording. */
export async function replay(scene: Scene, page: Page): Promise<App> {
  const answers = JSON.parse(await readFile(file(scene), "utf8"));
  const url = "http://127.0.0.1:9";
  await serveBundle(page.context());
  await page.route(`${url}/**`, async (route) => {
    const json = answers[key(route.request())];
    if (json === undefined) throw new Error(`${key(route.request())} is not in the recording of ${scene.name}`);
    await route.fulfill({ headers: { "access-control-allow-origin": "*" }, json });
  });
  await page.routeWebSocket(`${url.replace("http", "ws")}/**`, () => undefined);
  return new App(page, { url, token: "recorded", addOperator: async () => undefined, call: async () => undefined });
}
