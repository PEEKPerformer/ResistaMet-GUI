// Every state of the circuit's drawings, in both themes. See visual.spec.ts
// for how to take the pictures and compare with them.

import { expect, test } from "@playwright/test";
import { ORIGIN, serveBundle } from "../harness/bundle.ts";

for (const sheet of ["wiring", "probe", "vdp"]) {
  for (const theme of ["light", "dark"]) {
    test(`${sheet}, ${theme}`, async ({ context, page }) => {
      await serveBundle(context, "dist-gallery");
      await page.setViewportSize({ width: 1560, height: 1000 });
      await page.goto(`${ORIGIN}/gallery/circuit/?sheet=${sheet}&theme=${theme}`);
      await page.evaluate(() => document.fonts.ready);
      await expect(page).toHaveScreenshot(`circuit-${sheet}-${theme}.png`, { fullPage: true });
    });
  }
}
