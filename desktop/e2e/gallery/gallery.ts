// `test` with the gallery open on a scene: the primitives and the frame, built
// as the app is and under the shell's content security policy, no backend.

import { expect, test as base, type Page } from "@playwright/test";
import { ORIGIN, serveBundle } from "../harness/bundle.ts";

export const SIZES = [
  { width: 1920, height: 1080 },
  { width: 1440, height: 900 },
  { width: 1024, height: 640 },
];

export type Theme = "dark" | "light" | "system";

export class Gallery {
  constructor(private readonly page: Page) {}

  async scenes(): Promise<string[]> {
    await this.page.goto(`${ORIGIN}/gallery/`);
    const lines = await this.page.getByRole("listitem").allTextContents();
    return lines.map((line) => line.split(":")[0]!);
  }

  async open(scene: string, theme: Theme = "dark"): Promise<void> {
    await this.page.goto("about:blank");
    await this.page.goto(`${ORIGIN}/gallery/#scene=${scene}&theme=${theme}`);
    await this.page.evaluate(() => document.fonts.ready);
  }
}

export const test = base.extend<{ gallery: Gallery }>({
  gallery: async ({ context, page, browserName }, use) => {
    await serveBundle(context, "dist-gallery");
    const faults: string[] = [];
    page.on("pageerror", (error) => faults.push(String(error)));
    page.on("console", (message) => {
      // WebKit holds its own <select> internals to the policy.
      const policy = /Content.Security.Policy/i.test(message.text());
      if (policy ? browserName === "chromium" : message.type() === "error") faults.push(message.text());
    });
    await use(new Gallery(page));
    expect(faults).toEqual([]);
  },
});

export { expect };
