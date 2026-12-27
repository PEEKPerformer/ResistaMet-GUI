// Every scene in both themes and all three sizes: readable, whole, named.

import { readdir, readFile } from "node:fs/promises";
import { join } from "node:path";
import { badlyPlaced, faintText, unnamed } from "./audit.ts";
import { expect, SIZES, test } from "./gallery.ts";

for (const theme of ["dark", "light"] as const) {
  for (const size of SIZES) {
    test(`every scene is readable and whole, ${theme}, ${size.width} x ${size.height}`, async ({ gallery, page }) => {
      await page.setViewportSize(size);
      const scenes = await gallery.scenes();
      expect(scenes.length).toBeGreaterThan(10);
      for (const scene of scenes) {
        await gallery.open(scene, theme);
        expect.soft(await faintText(page), `${scene}: faint`).toEqual([]);
        expect.soft(await unnamed(page), `${scene}: unnamed`).toEqual([]);
        // The sheet of primitives scrolls; the frame never does.
        if (scene !== "parts") expect.soft(await badlyPlaced(page), `${scene}: placed`).toEqual([]);
      }
    });
  }
}

test("the typeface is the one that is bundled", async ({ gallery, page }) => {
  await gallery.open("running");
  expect(await page.evaluate(() => [...document.fonts].map(({ family, status }) => [family.replaceAll('"', ""), status]))).toEqual([
    ["Sofia Sans Semi Condensed", "loaded"],
  ]);
});

test("the theme follows the system while the window is open", async ({ gallery, page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await gallery.open("ready", "system");
  const ink = () => page.getByRole("heading", { name: "Resistance" }).evaluate((heading) => getComputedStyle(heading).color);
  expect(await ink()).toBe("rgb(243, 245, 241)");
  await page.emulateMedia({ colorScheme: "light" });
  await expect.poll(ink).toBe("rgb(20, 25, 27)");
});

test("nothing moves when the system asks for less motion", async ({ gallery, page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await gallery.open("parts");
  const slowest = await page.evaluate(() =>
    Math.max(...[...document.querySelectorAll("*")].flatMap((element) => {
      const { transitionDuration, animationDuration } = getComputedStyle(element);
      return [transitionDuration, animationDuration].flatMap((list) => list.split(",").map(Number.parseFloat));
    })),
  );
  expect(slowest).toBe(0);
});

test("the app carries the typeface with its licence, and not the gallery", async () => {
  const dist = join(import.meta.dirname, "..", "..", "dist");
  const files: string[] = await readdir(dist, { recursive: true });
  const licence = files.find((file) => file.endsWith("OFL.txt"));
  expect(files.filter((file) => file.endsWith(".woff2"))).toHaveLength(1);
  expect(await readFile(join(dist, licence!), "utf8")).toContain("SIL OPEN FONT LICENSE Version 1.1");
  expect(files.filter((file) => /gallery/i.test(file))).toEqual([]);
  for (const script of files.filter((file) => file.endsWith(".js"))) {
    expect(await readFile(join(dist, script), "utf8")).not.toContain("Stand-in for");
  }
});
