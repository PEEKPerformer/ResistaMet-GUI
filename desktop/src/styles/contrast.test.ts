// The contrast of what is written and drawn, in both themes, as WCAG 2.2
// defines it (relative luminance; 1.4.3 text 4.5:1, 1.4.11 graphics 3:1).
// These two tables are also the rule for which ink may go on which surface.

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const QUANTITIES = ["quantity-r", "quantity-v", "quantity-i"];
const DISPLAY_INKS = ["ink", "ink-2", "ink-3", "hazard-ink", "alarm", ...QUANTITIES];

const WRITTEN_ON: Record<string, string[]> = {
  panel: ["ink", "ink-2", "hazard-ink", "alarm"],
  key: ["ink", "ink-2"],
  well: DISPLAY_INKS,
  glass: DISPLAY_INKS,
  inside: DISPLAY_INKS,
  lit: ["on-lit"],
  hazard: ["on-hazard"],
  stop: ["on-stop"],
  "stop-press": ["on-stop"],
};

const DRAWN_ON: Record<string, string[]> = {
  panel: ["edge", "stop", "alarm", "focus", "lit", "hazard-mark", ...QUANTITIES],
  well: ["edge", "focus"],
  glass: ["edge", "focus", "lit", "hazard-mark"],
  inside: ["edge", "focus", "lit", "hazard-mark"],
};

type Theme = Record<string, string>;

function theme(name: "dark" | "light"): Theme {
  const css = readFileSync(new URL("./theme.css", import.meta.url), "utf8");
  const block = new RegExp(`\\[data-theme="${name}"\\] \\{([^}]*)\\}`).exec(css)?.[1] ?? "";
  return Object.fromEntries([...block.matchAll(/--([a-z0-9-]+): (#[0-9a-f]{6});/g)].map(([, token, hex]) => [token, hex]));
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((at) => {
    const c = Number.parseInt(hex.slice(at, at + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [low, high] = [luminance(a), luminance(b)].sort((x, y) => x - y) as [number, number];
  return (high + 0.05) / (low + 0.05);
}

function tooFaint(colours: Theme, table: Record<string, string[]>, least: number): string[] {
  return Object.entries(table).flatMap(([surface, inks]) =>
    inks
      .map((ink) => ({ ink, ratio: contrast(colours[ink]!, colours[surface]!) }))
      .filter(({ ratio }) => !(ratio >= least))
      .map(({ ink, ratio }) => `--${ink} on --${surface}: ${ratio.toFixed(2)}`),
  );
}

test("the contrast formula gives WCAG's own extremes", () => {
  assert.equal(contrast("#000000", "#ffffff"), 21);
  // Published for #767676, the lightest grey that passes on white.
  assert.equal(contrast("#767676", "#ffffff").toFixed(2), "4.54");
});

for (const name of ["dark", "light"] as const) {
  test(`text is readable in the ${name} theme`, () => {
    assert.deepEqual(tooFaint(theme(name), WRITTEN_ON, 4.5), []);
  });
  test(`edges and marks can be seen in the ${name} theme`, () => {
    assert.deepEqual(tooFaint(theme(name), DRAWN_ON, 3), []);
  });
}

test("both themes name the same colours, none of them green", () => {
  const [dark, light] = [theme("dark"), theme("light")];
  assert.deepEqual(Object.keys(light).sort(), Object.keys(dark).sort());
  const green = (hex: string) => {
    const [r, g, b] = [1, 3, 5].map((at) => Number.parseInt(hex.slice(at, at + 2), 16)) as [number, number, number];
    return g > r + 24 && g > b + 24;
  };
  assert.deepEqual(Object.entries({ ...dark, ...light }).filter(([, hex]) => green(hex)), []);
});
