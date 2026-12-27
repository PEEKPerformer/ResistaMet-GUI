import { test } from "node:test";
import assert from "node:assert/strict";
import { inkOn, viridis } from "./colormap.ts";

/** WCAG 2.2 relative luminance. */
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

const SCALE = Array.from({ length: 101 }, (_, i) => i / 100);

test("a spot's number is readable on every colour of the scale", () => {
  // WCAG 2.2, 1.4.3: 4.5 to 1 for text of this size.
  for (const t of SCALE) {
    const fill = viridis(t);
    assert.ok(contrast(inkOn(fill), fill) >= 4.5, `${fill} at ${t}: ${contrast(inkOn(fill), fill).toFixed(2)}`);
  }
});
