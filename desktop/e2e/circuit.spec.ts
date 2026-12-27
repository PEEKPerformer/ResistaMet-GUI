// The circuit's drawings on their own, from fixed data: how the probe is
// placed, and that every state fits its box and keeps to the shell's policy.

import { expect, test as base, type Page } from "@playwright/test";
import { toFigure, type Point } from "../src/lib/map/geometry.ts";
import { layoutProbe } from "../src/instrument/circuit/probeLayout.ts";
import { ORIGIN, serveBundle } from "./harness/bundle.ts";

const test = base.extend<{ open: (query: string) => Promise<void> }>({
  open: async ({ context, page, browserName }, use) => {
    await serveBundle(context, "dist-gallery");
    const faults: string[] = [];
    page.on("pageerror", (error) => faults.push(String(error)));
    page.on("console", (message) => {
      // WebKit reports the policy for things the page did not do.
      const policy = /Content.Security.Policy/i.test(message.text());
      if (message.type() === "error" && (browserName === "chromium" || !policy)) faults.push(message.text());
    });
    await use(async (query) => {
      await page.goto(`${ORIGIN}/gallery/circuit/?${query}`);
      await page.evaluate(() => document.fonts.ready);
    });
    expect(faults).toEqual([]);
  },
});

/** The play page's probe: 720 x 470, a 50 mm disc. */
const { view } = layoutProbe(720, 470, { x: 25, y: 25 });

async function clientPoint(page: Page, mm: Point): Promise<Point> {
  const box = (await page.getByRole("group", { name: /^Four-point probe/ }).boundingBox())!;
  const at = toFigure(view, mm);
  return { x: box.x + at.x, y: box.y + at.y };
}

const chosen = async (page: Page) => JSON.parse((await page.locator("output").textContent())!);
const position = (page: Page) => page.getByRole("application", { name: /^Probe position/ });

test("a click places the probe, and taking hold of it does not move it", async ({ page, open }) => {
  await open("play=probe");
  await expect(position(page)).toHaveAccessibleName(/no position/);
  const first = await clientPoint(page, { x: -5, y: 15 });
  await page.mouse.click(first.x, first.y);
  expect((await chosen(page)).at.x).toBeCloseTo(-5, 0);
  const placed = (await chosen(page)).at as Point;
  expect(placed.y).toBeCloseTo(15, 0);

  // Held 5 px off its middle and carried 40 px: it goes 40 px, not 45.
  await page.mouse.move(first.x + 5, first.y);
  await page.mouse.down();
  expect((await chosen(page)).at).toEqual(placed);
  await page.mouse.move(first.x + 45, first.y, { steps: 4 });
  await page.mouse.up();
  const carried = (await chosen(page)).at as Point;
  expect(carried.x - placed.x).toBeCloseTo(40 / view.pxPerMm, 0);
  expect(Math.abs(carried.x - placed.x - 40 / view.pxPerMm)).toBeLessThan(0.11);
  await page.mouse.move(first.x, first.y);
  expect((await chosen(page)).at).toEqual(carried);
});

test("the keys move, turn and clear the probe", async ({ page, open }) => {
  await open("play=probe");
  await position(page).focus();
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Shift+ArrowUp");
  await page.keyboard.press("Shift+ArrowUp");
  expect((await chosen(page)).at).toEqual({ x: 0.1, y: 2 });
  await page.keyboard.press("[");
  expect((await chosen(page)).angle).toBe(1);
  await expect(position(page)).toHaveAccessibleName(/x 0\.1, y 2\.0 mm, 1°/);
  await page.keyboard.press("Escape");
  expect((await chosen(page)).at).toBeNull();
});

test("the handle at the last tip turns the array without moving it", async ({ page, open }) => {
  await open("play=probe");
  const centre = await clientPoint(page, { x: 5, y: -15 });
  await page.mouse.click(centre.x, centre.y);
  const { at } = await chosen(page);
  const middle = await clientPoint(page, at);
  // 2.3 tip spacings to the ring, and the handle 17 px beyond it.
  const reach = 2.3 * 1.016 * view.pxPerMm + 17;
  await page.mouse.move(middle.x + reach, middle.y);
  await page.mouse.down();
  await page.mouse.move(middle.x + 30, middle.y - 30, { steps: 3 });
  await page.mouse.move(middle.x, middle.y - 60, { steps: 3 });
  await page.mouse.up();
  expect(await chosen(page)).toEqual({ at, angle: 90, selected: null });
});

test("a spot is picked by pointer or key, and the probe stays", async ({ page, open }) => {
  await open("play=probe");
  const spot = page.getByRole("button", { name: "Spot 9, 48.40 Ω/sq, x −14.1, y −14.1 mm, edge effect +2.4 %" });
  await spot.click();
  expect(await chosen(page)).toEqual({ at: null, angle: 0, selected: 9 });
  await expect(spot).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: /^Spot 6, .*excluded$/ }).press("Enter");
  expect((await chosen(page)).selected).toBe(6);
});

test("the photograph is dragged and scaled under a still outline", async ({ page, open }) => {
  await open("play=photo");
  const before = (await chosen(page)).registration;
  const strip = layoutProbe(720, 470, { x: 15, y: 9 }, true).view;
  const box = (await page.getByRole("group", { name: /^Four-point probe/ }).boundingBox())!;
  const at = { x: box.x + strip.originX, y: box.y + strip.originY };
  await page.mouse.move(at.x, at.y);
  await page.mouse.down();
  await page.mouse.move(at.x + 5 * strip.pxPerMm, at.y - 2 * strip.pxPerMm, { steps: 25 });
  await page.mouse.up();
  const dragged = (await chosen(page)).registration;
  // WebKit counts the pointer in whole pixels, of which there are 13 to a mm.
  expect(Math.abs(dragged.centreXmm - before.centreXmm - 5)).toBeLessThan(1.5 / strip.pxPerMm);
  expect(Math.abs(dragged.centreYmm - before.centreYmm - 2)).toBeLessThan(1.5 / strip.pxPerMm);
  expect(dragged.mmPerPx).toBe(before.mmPerPx);
  await page.mouse.wheel(0, -200);
  await expect.poll(async () => (await chosen(page)).registration.mmPerPx).toBeGreaterThan(before.mmPerPx);

  // Two notches within one frame count twice.
  const once = (await chosen(page)).registration.mmPerPx;
  await page.locator("svg").first().evaluate((svg, { x, y }) => {
    for (const _ of [1, 2]) svg.dispatchEvent(new WheelEvent("wheel", { deltaY: -100, clientX: x, clientY: y, bubbles: true, cancelable: true }));
  }, at);
  await expect.poll(async () => (await chosen(page)).registration.mmPerPx / once).toBeCloseTo(Math.exp(0.3), 4);
});

test("two clicks on the photograph give the two points of its scale", async ({ page, open }) => {
  await open("play=photo&scale");
  const box = (await page.getByRole("group", { name: /^Four-point probe/ }).boundingBox())!;
  const { pane, view: shown } = layoutProbe(720, 470, { x: 21.6, y: 16.2 });
  const [x, y] = [box.x + pane.x + pane.width / 2, box.y + pane.y + pane.height / 2];
  await page.mouse.click(x - 50, y);
  await page.mouse.click(x + 50, y);
  const { points } = (await chosen(page)) as { points: Point[] };
  expect(points).toHaveLength(2);
  // 100 px apart on the level, and each click within a pixel of where it was.
  const pixel = 1 / shown.pxPerMm;
  expect(Math.abs(points[1]!.x - points[0]!.x - 100 * pixel)).toBeLessThan(1.1 * pixel);
  expect(Math.abs(points[1]!.y - points[0]!.y)).toBeLessThan(1.1 * pixel);
});

test("a wiring can be taken again, and the moves are readable without the picture", async ({ page, open }) => {
  await open("play=vdp");
  await expect(page.getByRole("heading")).toHaveText("Move every lead one corner counter-clockwise");
  await expect(page.getByRole("img", { name: /Force HI to contact 4, Force LO to contact 3, Sense HI to contact 1, Sense LO to contact 2/ })).toBeVisible();
  await expect(page.getByLabel("from contact 3 to contact 4")).toBeVisible();
  await page.getByRole("button", { name: "Retake wiring 2" }).click();
  expect((await chosen(page)).retaken).toEqual([1]);
});

test("the current moves only for those who have not asked for less motion", async ({ page, open }) => {
  const beads = page.locator('path[stroke-dasharray="0 26"]');
  await open("sheet=wiring");
  await expect(beads.first()).toBeVisible();
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(beads.first()).toBeHidden();
});

for (const sheet of ["wiring", "probe", "vdp"]) {
  test(`every state of the ${sheet} sheet keeps its writing in its box`, async ({ page, open }) => {
    await open(`sheet=${sheet}`);
    const outside = await page.locator("figure").evaluateAll((figures) =>
      figures.flatMap((figure) => {
        const box = figure.lastElementChild!.getBoundingClientRect();
        return [...figure.querySelectorAll("text, h2, p, li span, button")].flatMap((element) => {
          const r = element.getBoundingClientRect();
          if (r.width === 0) return []; // not shown at this size
          const fits = r.left >= box.left && r.right <= box.right && r.top >= box.top && r.bottom <= box.bottom;
          return fits ? [] : [`${figure.querySelector("figcaption")!.textContent}: ${element.textContent}`];
        });
      }),
    );
    expect(outside).toEqual([]);
  });
}
