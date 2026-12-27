import { test } from "node:test";
import assert from "node:assert/strict";
import { colorScale, inkOn, resistanceRamp, viridis } from "./colormap.ts";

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

for (const [name, ramp] of [["viridis", viridis], ["resistance", resistanceRamp]] as const) {
  test(`a spot's number is readable on every colour of the ${name} scale`, () => {
    // WCAG 2.2, 1.4.3: 4.5 to 1 for text of this size.
    for (const t of SCALE) {
      const fill = ramp(t);
      assert.ok(contrast(inkOn(fill), fill) >= 4.5, `${fill} at ${t}: ${contrast(inkOn(fill), fill).toFixed(2)}`);
    }
  });
}

test("the resistance scale darkens evenly, so equal steps in value look equal without colour", () => {
  // CIE 1976 lightness of each colour, against a straight line between the ends.
  const lightness = SCALE.map((t) => 116 * Math.cbrt(luminance(resistanceRamp(t))) - 16);
  const [first, last] = [lightness[0]!, lightness[100]!];
  assert.ok(first - last > 60, `${first} to ${last}`);
  lightness.forEach((l, i) => assert.ok(Math.abs(l - (first + ((last - first) * i) / 100)) < 2, `${l.toFixed(1)} at ${i} %`));
});

test("a scale takes its ends from the values and leaves out what is not a number", () => {
  const scale = colorScale([48.4, null, 46.3, NaN], resistanceRamp);
  assert.deepEqual([scale.min, scale.max, scale.flat], [46.3, 48.4, false]);
  assert.equal(scale.color(48.4), "#602202");
  assert.notEqual(scale.color(null), scale.color(46.3));
});
