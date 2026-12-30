// The README's own pictures that are not the app: three download buttons, three
// small cards made of the pictures of readme.spec.ts, and the card that a link
// to the repository shows. Run it after readme.spec.ts and demo.spec.ts.

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "@playwright/test";

const HERE = import.meta.dirname;
const DOCS = join(HERE, "..", "..", "..", "docs");
const SCREENSHOTS = join(DOCS, "screenshots");
const data = (path: string, type: string) => `data:${type};base64,${readFileSync(path).toString("base64")}`;
const FONT = data(join(HERE, "..", "..", "public", "fonts", "sofia-sans-semi-condensed", "SofiaSansSemiCondensed-wght.woff2"), "font/woff2");
const LOOK = {
  light: { end: "", key: "#14181a", ink: "#ffffff", quiet: "#c3cbc6", card: "#ffffff", text: "#14181a", line: "#c9d0cb" },
  dark: { end: "_dark", key: "#f3f5f2", ink: "#14181a", quiet: "#4d5658", card: "#0b0f10", text: "#f3f5f2", line: "#3b4347" },
};
const page_of = (style: string, body: string) => `<style>
  @font-face { font-family: Sofia; src: url(${FONT}); font-weight: 1 1000; }
  * { box-sizing: border-box; margin: 0; } body { background: transparent; font-family: Sofia; } ${style}</style>${body}`;

test.use({ deviceScaleFactor: 3, viewport: { width: 700, height: 400 } });

for (const { end, key, ink, quiet, card, text, line } of Object.values(LOOK)) {
  for (const [file, name, below] of [["windows", "Download for Windows", "Windows 10 or 11"], ["mac", "Download for Mac", "Apple silicon"], ["linux", "Download for Linux", "Ubuntu or Debian"]]) {
    test(`the button for ${file}${end}`, async ({ page }) => {
      // The margin keeps two of them apart, side by side and one above the other.
      await page.setContent(page_of(`#all { width: 250px; padding: 5px 7px; }
        #key { height: 62px; border-radius: 7px; background: ${key}; color: ${ink}; display: grid; place-content: center; text-align: center; font: 640 20px/24px Sofia; }
        small { font: 460 14px/18px Sofia; color: ${quiet}; }`, `<div id="all"><div id="key">${name}<small>${below}</small></div></div>`));
      await page.evaluate(() => document.fonts.ready);
      await page.locator("#all").screenshot({ path: join(SCREENSHOTS, `readme_${file}${end}.png`), omitBackground: true });
    });
  }
  for (const [file, name] of [["resistance", "Resistance over time"], ["sweep", "I-V sweep"], ["van_der_pauw", "van der Pauw"]]) {
    test(`the card of ${file}${end}`, async ({ page }) => {
      await page.setContent(page_of(`#all { width: 274px; padding: 5px; }
        #card { border: 1px solid ${line}; border-radius: 7px; overflow: hidden; background: ${card}; }
        img { display: block; width: 100%; } p { padding: 7px 0 9px; text-align: center; font: 620 17px/22px Sofia; color: ${text}; border-top: 1px solid ${line}; }`,
        `<div id="all"><div id="card"><img src="${data(join(SCREENSHOTS, "parts", `${file}${end}.png`), "image/png")}"><p>${name}</p></div></div>`));
      await page.evaluate(() => document.fonts.ready);
      await expect(page.locator("img")).toHaveJSProperty("complete", true);
      await page.locator("#all").screenshot({ path: join(SCREENSHOTS, `readme_${file}${end}.png`), omitBackground: true });
    });
  }
}

test.describe("the card of a link", () => {
  test.use({ deviceScaleFactor: 1, viewport: { width: 1280, height: 640 } });
  test("the repository's social preview", async ({ page }) => {
    await page.setContent(page_of(`#all { width: 1280px; height: 640px; background: #cfd4ce; position: relative; overflow: hidden; color: #14181a; }
      #words { position: absolute; left: 60px; top: 76px; width: 470px; } #words img { width: 74px; margin-bottom: 22px; }
      h1 { font: 700 76px/80px Sofia; } p { font: 460 32px/40px Sofia; margin-top: 22px; }
      #shot { position: absolute; left: 560px; top: 76px; width: 960px; border-radius: 10px; box-shadow: 0 10px 40px #0005; }`,
      `<div id="all"><div id="words"><img src="${data(join(DOCS, "logo.png"), "image/png")}"><h1>ResistaMet</h1><p>Resistance, I-V curves and sheet resistance with a Keithley 2400.</p><p>Free, for Windows, Mac and Linux.</p></div>
      <img id="shot" src="${data(join(SCREENSHOTS, "readme_four_point.png"), "image/png")}"></div>`));
    await page.evaluate(() => document.fonts.ready);
    await page.locator("#all").screenshot({ path: join(SCREENSHOTS, "social_preview.png") });
  });
});
