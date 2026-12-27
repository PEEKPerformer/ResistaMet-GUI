import { test } from "node:test";
import assert from "node:assert/strict";
import { edgeClearanceS, type Outline } from "./geometry.ts";
import { nextPoint, patternPoints } from "./pattern.ts";

const WAFER: Outline = { shape: "circle", diameterMm: 50 };
const S = 1.016;

test("five points on a wafer: the centre and four at half the radius", () => {
  assert.deepEqual(patternPoints("five", WAFER, 0, S), [
    { x: 0, y: 0 },
    { x: 12.5, y: 0 },
    { x: 0, y: 12.5 },
    { x: -12.5, y: 0 },
    { x: 0, y: -12.5 },
  ]);
});

test("nine points on a rectangle are a grid along its sides", () => {
  const points = patternPoints("nine", { shape: "rectangle", lengthMm: 60, widthMm: 30 }, 0, S);
  assert.deepEqual([...new Set(points.map((p) => p.x))].sort((a, b) => a - b), [-20, 0, 20]);
  assert.deepEqual([...new Set(points.map((p) => p.y))].sort((a, b) => a - b), [-10, 0, 10]);
  assert.equal(new Set(points.map((p) => `${p.x} ${p.y}`)).size, 9);
});

test("on a small film every tip stays on it, a spacing from the edge", () => {
  // 10 mm across: two thirds out along the array would put a tip at 4.9 mm.
  for (const outline of [{ shape: "circle", diameterMm: 10 }, { shape: "rectangle", lengthMm: 10, widthMm: 10 }] as Outline[]) {
    const points = patternPoints("nine", outline, 0, S);
    assert.equal(points.length, 9);
    for (const p of points) assert.ok(edgeClearanceS(outline, p, 0, S)! >= 1);
  }
});

test("a film the probe barely fits on, or without edges, has no pattern", () => {
  assert.deepEqual(patternPoints("five", { shape: "circle", diameterMm: 4 }, 0, S), []);
  assert.deepEqual(patternPoints("five", { shape: "unbounded" }, 0, S), []);
  assert.deepEqual(patternPoints("free", WAFER, 0, S), []);
});

test("the next place is the first that has no spot", () => {
  const points = patternPoints("five", WAFER, 0, S);
  assert.deepEqual(nextPoint(points, []), { at: { x: 0, y: 0 }, number: 1, of: 5 });
  // The second was moved 2 mm off a scratch, and the fourth came early.
  const measured = [{ x: 0, y: 0 }, { x: 12.5, y: 2 }, { x: -12.5, y: 0 }];
  assert.deepEqual(nextPoint(points, measured), { at: { x: 0, y: 12.5 }, number: 3, of: 5 });
  assert.equal(nextPoint(points, points), null);
});
