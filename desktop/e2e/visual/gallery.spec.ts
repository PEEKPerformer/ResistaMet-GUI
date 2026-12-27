// The gallery's scenes in both themes and all three sizes, compared like the
// app's own pictures (see visual.spec.ts).

import { expect, SIZES, test } from "../gallery/gallery.ts";

for (const theme of ["dark", "light"] as const) {
  for (const size of SIZES) {
    test(`gallery, ${theme}, ${size.width} x ${size.height}`, async ({ gallery, page }) => {
      await page.setViewportSize(size);
      for (const scene of await gallery.scenes()) {
        await gallery.open(scene, theme);
        await expect.soft(page).toHaveScreenshot(`gallery-${scene}-${theme}-${size.width}x${size.height}.png`);
      }
    });
  }
}
