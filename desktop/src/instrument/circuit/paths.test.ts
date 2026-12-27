import { test } from "node:test";
import assert from "node:assert/strict";
import { distance, fitted, middleOfLongest, outerTangents, pointAlong, roundedPath } from "./paths.ts";

const close = (a: number, b: number, tolerance = 1e-9) => assert.ok(Math.abs(a - b) <= tolerance, `${a} vs ${b}`);

test("a corner is rounded by the radius, or by half the shorter leg", () => {
  const corner = [{ x: 0, y: 0 }, { x: 100, y: 0 }, { x: 100, y: 10 }];
  assert.equal(roundedPath(corner, 3), "M0 0L97 0Q100 0 100 3L100 10");
  assert.equal(roundedPath(corner, 30), "M0 0L95 0Q100 0 100 5L100 10");
});

test("a point along a path is found by length, with the direction of travel", () => {
  const path = [{ x: 0, y: 0 }, { x: 30, y: 0 }, { x: 30, y: 10 }];
  assert.deepEqual(pointAlong(path, 0.5), { at: { x: 20, y: 0 }, degrees: 0 });
  const later = pointAlong(path, 0.875);
  close(later.at.x, 30);
  close(later.at.y, 5);
  close(later.degrees, 90);
});

test("an arrow sits in the middle of the longest run", () => {
  assert.deepEqual(middleOfLongest([{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 10, y: -40 }, { x: 25, y: -40 }]), { at: { x: 10, y: -20 }, degrees: -90 });
});

test("the magnifier's lines touch both circles without crossing them", () => {
  const a = { x: 0, y: 0 };
  const b = { x: 60, y: 80 };
  const lines = outerTangents(a, 40, b, 10)!;
  for (const [p, q] of lines) {
    close(distance(a, p), 40);
    close(distance(b, q), 10);
    // A tangent stands at right angles to the radius it touches at.
    close((q.x - p.x) * p.x + (q.y - p.y) * p.y, 0, 1e-6);
  }
  assert.equal(outerTangents(a, 40, { x: 5, y: 0 }, 10), null);
});

test("a name that does not fit is cut and says so", () => {
  assert.equal(fitted("wafer A3", 100, 16), "wafer A3");
  const cut = fitted("AgNW-C-07 second anneal", 80, 16);
  assert.equal(cut, "AgNW-C-07…");
});
