// The V-I plane in a browser, drawn from fixed data (gallery/plane/cases.ts):
// the grammar of its lines, the room its words need, and what a new reading
// costs.

import { expect, test as base, type Locator, type Page } from "@playwright/test";
import { ORIGIN, serveBundle } from "./harness/bundle.ts";

const test = base.extend<{ gallery: (query?: string) => Promise<void> }>({
  gallery: async ({ context, page, browserName }, use) => {
    await serveBundle(context, "dist-gallery");
    const faults: string[] = [];
    page.on("pageerror", (error) => faults.push(String(error)));
    page.on("console", (message) => {
      if (
        message.type() === "error" &&
        (browserName === "chromium" || !/Content.Security.Policy/i.test(message.text()))
      )
        faults.push(message.text());
    });
    await use(async (query = "") => {
      await page.goto(`${ORIGIN}/gallery/plane/${query}`);
      await expect(page.getByRole("img").first()).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
    });
    expect(faults).toEqual([]);
  },
});

const part = (page: Page, name: string, shape: string): Locator =>
  page.locator(`figure[id="${name}"] [class*="_${shape}_"]`);
const dashed = (shapes: Locator): Promise<boolean[]> =>
  shapes.evaluateAll((all) => all.map((shape) => getComputedStyle(shape).strokeDasharray !== "none"));

test("asked is dashed, reported is solid, and only a live output is filled", async ({ page, gallery }) => {
  await gallery();
  // [case, source edge dashed, limit edge dashed, filled]
  const states: [string, boolean, boolean, boolean][] = [
    ["ready", true, true, false],
    ["running", false, false, true],
    ["running-asked", true, true, true],
    ["running-source-only", false, true, true],
    ["running-auto-ohms", false, true, true],
    ["stopped", false, false, false],
    ["lost", true, true, false],
  ];
  for (const [name, source, limit, filled] of states) {
    expect(await dashed(part(page, name, "edge")), name).toEqual([source, limit]);
    await expect(part(page, name, "area"), name).toHaveCount(filled ? 1 : 0);
    await expect(part(page, name, "point"), name).toHaveCount(filled ? 1 : 0);
  }
  expect(await dashed(part(page, "lost", "needle"))).toEqual([true]);
  await expect(part(page, "stopped", "rest")).toHaveCount(1);
});

test("nothing is written over anything else or cut off", async ({ page, gallery }) => {
  for (const [width, height, cases] of [
    [1920, 1080, /^(ready-1920|running(?!-(352|256))|stopped|lost|iv(?!-1024))/],
    [1440, 900, /^(ready(?!-1920|-1024)|running-352)/],
    [1024, 640, /(1024|256)/],
  ] as const) {
    await page.setViewportSize({ width, height });
    await gallery();
    const clashes = await page.evaluate((pattern) => {
      const found: string[] = [];
      for (const figure of document.querySelectorAll("figure")) {
        if (!new RegExp(pattern).test(figure.id)) continue;
        const plane = figure.querySelector("[class*=_plane_]")!.getBoundingClientRect();
        const texts = [...figure.querySelectorAll("svg text, p")].map((text) => {
          const range = document.createRange();
          range.selectNodeContents(text);
          return { said: text.textContent, box: range.getBoundingClientRect() };
        });
        texts.forEach(({ said, box }, k) => {
          if (
            box.left < plane.left - 1 ||
            box.right > plane.right + 1 ||
            box.top < plane.top - 1 ||
            box.bottom > plane.bottom + 1
          )
            found.push(`${figure.id}: "${said}" is cut off`);
          for (const other of texts.slice(k + 1)) {
            const across = Math.min(box.right, other.box.right) - Math.max(box.left, other.box.left);
            const down = Math.min(box.bottom, other.box.bottom) - Math.max(box.top, other.box.top);
            // Line boxes are taller than the letters in them.
            if (across > 1 && down > 5) found.push(`${figure.id}: "${said}" on "${other.said}"`);
          }
        });
      }
      return found;
    }, cases.source);
    expect.soft(clashes, `${width} x ${height}`).toEqual([]);
  }
});

test("the drawing says in words what it shows", async ({ page, gallery }) => {
  await gallery();
  const words = async (name: string): Promise<string> =>
    ((await page.locator(`figure[id="${name}"]`).getByRole("img").getAttribute("aria-label")) ?? "").replace(
      /\u00a0/g,
      " ",
    );
  expect(await words("running")).toContain(
    "Output on. 102.4 mV, 1.000 mA, 102.4 \u03a9. Current source 1 mA, reported. Limit 5 V, reported.",
  );
  expect(await words("running-hazard")).toContain("Reaches 60 V, above the 30 V touch threshold.");
  expect(await words("lost")).toContain("Output not known. Last reading:");
  expect(await words("lamp-on")).toContain("Output on. 102.4 mV, 1.000 mA.");
  expect(await words("iv")).toContain("12 at the limit.");
});

test("a new reading touches a few shapes and moves no layout", async ({ page, gallery }) => {
  await gallery("?case=live");
  const seen = await page.evaluate(async () => {
    const root = document.querySelector("[data-count]")!;
    const [ground, front] = root.querySelectorAll("svg");
    const box = () => JSON.stringify([...root.querySelectorAll("svg")].map((svg) => svg.getBoundingClientRect()));
    const before = box();
    const counts = { readings: 0, ground: 0, front: 0, nodes: 0 };
    const watch = (target: Node, key: "ground" | "front"): MutationObserver => {
      const observer = new MutationObserver((records) => {
        counts[key] += records.length;
        counts.nodes += records.filter((record) => record.type === "childList").length;
      });
      observer.observe(target, { attributes: true, childList: true, subtree: true, characterData: true });
      return observer;
    };
    const observers = [watch(ground!, "ground"), watch(front!, "front")];
    await new Promise<void>((done) => {
      const readings = new MutationObserver(() => {
        counts.readings += 1;
        if (counts.readings === 20) done();
      });
      readings.observe(root, { attributes: true, attributeFilter: ["data-count"] });
      observers.push(readings);
    });
    observers.forEach((observer) => observer.disconnect());
    return { ...counts, moved: box() !== before };
  });
  expect(seen.moved).toBe(false);
  expect(seen.ground, "the ground is not redrawn").toBe(0);
  expect(seen.nodes, "no element comes or goes").toBe(0);
  // The needle, the flag, the point, the three ages of the cloud, the words.
  expect(seen.front / seen.readings).toBeLessThan(25);
});
