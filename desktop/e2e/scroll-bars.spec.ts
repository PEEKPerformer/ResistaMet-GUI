// Scroll bars that take room, as on Windows. Playwright hides them, and with
// them what they push aside. In a file of its own: the browser starts anew.

import { chromium } from "./harness/browsers.ts";
import { expect, test } from "./harness/test.ts";

test.use({ launchOptions: { ...chromium.launchOptions, ignoreDefaultArgs: ["--hide-scrollbars"] } });
test.skip(({ browserName }) => browserName !== "chromium", "WebView2 is what runs on Windows");

test("the four-point test's screen stands still in the window the app opens with", async ({ app, page }) => {
  // A Mac's lie over the page unless they are styled.
  await page.addInitScript(() => {
    document.addEventListener("DOMContentLoaded", () => {
      const sheet = new CSSStyleSheet();
      sheet.replaceSync("* { scrollbar-width: auto !important } *::-webkit-scrollbar { width: 15px }");
      document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
    });
  });
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.openTest("Film sheet resistance (four-point)");
  await expect(app.startButton).toBeEnabled();
  const places = await app.main.getByRole("button", { name: "Map", exact: true }).evaluate(async (key) => {
    const seen = new Set<number>();
    for (let frame = 0; frame < 30; frame += 1) {
      await new Promise(requestAnimationFrame);
      seen.add(key.getBoundingClientRect().y);
    }
    return [...seen];
  });
  expect(places).toHaveLength(1);
});
