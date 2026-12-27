// The drawn current against what is known of it: the arcs of the unbounded
// sheet, no flow through an edge, and the tabulated probe factors.

import { test } from "node:test";
import assert from "node:assert/strict";
import { probeTips, type Outline, type Point } from "../../lib/map/geometry.ts";
import { cornerLines, probeLines, sheetField, type Field } from "./currentLines.ts";

const close = (a: number, b: number, tolerance: number, message = "") => assert.ok(Math.abs(a - b) <= tolerance, `${message} ${a} vs ${b}`);

const disc = (diameterMm: number): Outline => ({ shape: "circle", diameterMm });
const rectangle = (lengthMm: number, widthMm: number): Outline => ({ shape: "rectangle", lengthMm, widthMm });
const SHEET: Outline = { shape: "unbounded" };

/** The angle under which the source and the sink are seen from `p`. */
const seen = (p: Point, a: Point, b: Point): number => {
  const [ax, ay, bx, by] = [a.x - p.x, a.y - p.y, b.x - p.x, b.y - p.y];
  return Math.abs(Math.atan2(ax * by - ay * bx, ax * bx + ay * by));
};

test("on an unbounded sheet every line is an arc through both current tips", () => {
  const first = { x: -1.5, y: 0 };
  const last = { x: 1.5, y: 0 };
  const count = 12;
  probeLines(SHEET, first, last, count).forEach((line, k) => {
    // A line that leaves at an angle to the chord runs on the circle from
    // which the chord is seen under the supplement of that angle (Euclid III.32).
    const launch = ((k + 0.5) / count) * 2 * Math.PI;
    const expected = Math.PI - (launch > Math.PI ? 2 * Math.PI - launch : launch);
    for (const p of line.slice(1, -1)) close(seen(p, first, last), expected, 0.03, `line ${k}`);
  });
});

test("no current crosses an edge, wherever the probe is", () => {
  const through = (field: Field, p: Point, normal: Point): number => {
    const e = field(p);
    return (e.x * normal.x + e.y * normal.y) / Math.hypot(e.x, e.y);
  };
  const round = probeTips({ x: 14, y: -9 }, 35, 1.016);
  const onDisc = sheetField(disc(50), round[0], round[3]);
  for (let k = 0; k < 24; k++) {
    const n = { x: Math.cos(0.1 + k), y: Math.sin(0.1 + k) };
    close(through(onDisc, { x: 25 * n.x, y: 25 * n.y }, n), 0, 1e-9, `rim ${k}`);
  }
  for (const [length, width] of [[30, 10], [10, 30], [20, 20]] as const) {
    const tips = probeTips({ x: 0.2 * length, y: -0.1 * width }, 60, 1.016);
    const field = sheetField(rectangle(length, width), tips[0], tips[3]);
    for (const part of [-0.43, -0.11, 0.07, 0.38]) {
      close(through(field, { x: length / 2, y: part * width }, { x: 1, y: 0 }), 0, 1e-9, `${length} x ${width}, end`);
      close(through(field, { x: part * length, y: -width / 2 }, { x: 0, y: 1 }), 0, 1e-9, `${length} x ${width}, side`);
    }
  }
});

/** The probe factor F in Rs = F V / I that this field stands for: 2 pi over the
 *  line integral of the field between the voltage tips (midpoint rule). */
function factorOf(outline: Outline): number {
  const [a, b, c, d] = probeTips({ x: 0, y: 0 }, 0, 1);
  const field = sheetField(outline, a, d);
  const n = 4000;
  let drop = 0;
  for (let k = 0; k < n; k++) drop += (field({ x: b.x + ((k + 0.5) / n) * (c.x - b.x), y: 0 }).x * (c.x - b.x)) / n;
  return (2 * Math.PI) / drop;
}

test("the field is the one the tabulated probe factors come from", () => {
  close(factorOf(SHEET), Math.PI / Math.LN2, 1e-6, "unbounded");
  close(factorOf(disc(10)), 4.171, 6e-4, "ASTM F84 Table 3, S/D = 0.100");
  // Smits, Bell Syst. Tech. J. 37 (1958) 711: d is the width, across the array.
  close(factorOf(rectangle(4, 4)), 3.1137, 1e-3, "square, d/s = 4");
  close(factorOf(rectangle(10, 10)), 4.2209, 1e-3, "square, d/s = 10");
  close(factorOf(rectangle(10, 5)), 3.5749, 1e-3, "2 to 1, d/s = 5");
  close(factorOf(rectangle(7.5, 2.5)), 2.3541, 1e-3, "3 to 1, d/s = 2.5");
});

test("every line stays on the sample and ends at the sink", () => {
  const [first, , , last] = probeTips({ x: -18.7, y: 6.8 }, 0, 1.016);
  for (const line of probeLines(disc(50), first, last)) {
    assert.deepEqual(line[line.length - 1], last);
    for (const p of line) assert.ok(Math.hypot(p.x, p.y) <= 25.01, JSON.stringify(p));
  }
});

test("between two corners of a square the lines are the same from either corner", () => {
  const top = { x: 0.5, y: 0.5 };
  const bottom = { x: 0.5, y: -0.5 };
  const lines = cornerLines(top, bottom, 8);
  const farthest = (line: Point[]) => Math.min(...line.map((p) => p.x));
  for (const line of lines) {
    assert.deepEqual(line[line.length - 1], bottom);
    for (const p of line) assert.ok(Math.abs(p.x) <= 0.5005 && Math.abs(p.y) <= 0.5005, JSON.stringify(p));
    // Half way down, a line is as far from the edge as it gets.
    const middle = line.reduce((best, p) => (Math.abs(p.y) < Math.abs(best.y) ? p : best));
    close(middle.x, farthest(line), 2e-3);
  }
  // Each line lies inside the one before it.
  const reach = lines.map(farthest).sort((a, b) => a - b);
  assert.equal(new Set(reach.map((x) => x.toFixed(2))).size, 8);
});
