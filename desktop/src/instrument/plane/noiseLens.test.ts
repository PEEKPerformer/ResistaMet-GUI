import assert from "node:assert/strict";
import { test } from "node:test";
import { cloudOf, lastReading, LENS_READINGS, tangents } from "./noiseLens.ts";

const dots = (d: string): [number, number][] =>
  [...d.matchAll(/M(\S+) (\S+?)h0/g)].map(([, x, y]) => [Number(x), Number(y)]);
const mean = (values: number[]): number => values.reduce((a, b) => a + b, 0) / values.length;

/** Readings whose voltage steps evenly about `v`, at a current that is held. */
const comb = (count: number, v: number, step: number, i: number): { v: number[]; i: number[] } => ({
  v: Array.from({ length: count }, (_, k) => v + (((k * 7) % 11) - 5) * step),
  i: Array.from({ length: count }, () => i),
});

test("the lens takes the last readings and sorts them by age", () => {
  const cloud = cloudOf(comb(1000, 0.1, 1e-6, 1e-3), null, { v: 5e-6, i: 1e-7 }, 70)!;
  assert.equal(cloud.count, LENS_READINGS);
  assert.deepEqual(
    cloud.ages.map((d) => dots(d).length),
    [LENS_READINGS - 50, 40, 10],
  );
});

test("a drift ends in the newest dots", () => {
  const drifting = {
    v: Array.from({ length: 150 }, (_, k) => 0.1 + k * 1e-7),
    i: Array.from({ length: 150 }, () => 1e-3),
  };
  const [old, middle, young] = cloudOf(drifting, null, { v: 5e-6, i: 1e-7 }, 70)!.ages.map((d) =>
    mean(dots(d).map(([x]) => x)),
  );
  assert.ok(old! < middle! && middle! < young!);
});

test("one uncertainty is the same length for the square and for the dots", () => {
  const u = { v: 10e-6, i: 1e-7 };
  const cloud = cloudOf({ v: [0.1 - 10e-6, 0.1 + 10e-6], i: [1e-3, 1e-3] }, null, u, 70)!;
  assert.deepEqual(dots(cloud.ages[2]), [
    [-cloud.square!, 0],
    [cloud.square!, 0],
  ]);
});

test("a thermal voltage shows as the gap between the two directions", () => {
  // V+ = IR + e and V- = -IR + e; turned over, the second is IR - e: 2e apart.
  const [ir, e, u] = [0.01, 2e-6, 4e-6];
  const flat = (v: number, i: number) => ({ v: Array(60).fill(v) as number[], i: Array(60).fill(i) as number[] });
  const cloud = cloudOf(flat(ir + e, 1e-4), flat(-ir + e, -1e-4), { v: u, i: 1e-8 }, 70)!;
  const gap = mean(dots(cloud.ages.join("")).map(([x]) => x)) - mean(dots(cloud.turned).map(([x]) => x));
  assert.ok(Math.abs(gap / cloud.square! - (2 * e) / u) < 0.01, `${gap} px`);
});

test("a wild reading goes to the rim and leaves the scale alone", () => {
  const calm = comb(149, 0.1, 1e-6, 1e-3);
  const wild = { v: [...calm.v, 0.1005], i: [...calm.i, 1e-3] };
  const u = { v: 5e-6, i: 1e-7 };
  const cloud = cloudOf(wild, null, u, 70)!;
  const out = dots(cloud.ages[2]).at(-1)!;
  assert.ok(Math.abs(Math.hypot(...out) - 67) < 0.1);
  // Half a millivolt is a hundred uncertainties; the comb is one wide.
  assert.equal(cloud.square, cloudOf(calm, null, u, 70)!.square);
  assert.ok(dots(cloud.ages.join("")).every(([x, y]) => Math.hypot(x, y) <= 67.1));
});

test("without an uncertainty there is no square, and a held current stays level", () => {
  const cloud = cloudOf(comb(150, 0.1, 1e-6, 1e-3), null, null, 70)!;
  assert.equal(cloud.square, null);
  const all = dots(cloud.ages.join(""));
  assert.ok(all.every(([, y]) => y === 0));
  // The comb is 5 uV to either side: the rim is the next round number.
  assert.deepEqual([cloud.rim!.v.toExponential(3), cloud.rim!.i], ["5.000e-6", Infinity]);
  assert.equal(Math.max(...all.map(([x]) => x)), 67, "a point on the rim is drawn just inside it");
});

test("overflow and missing readings are not part of the cloud", () => {
  const cloud = cloudOf({ v: [0.1, 9.9e37, NaN, 0.1], i: [1e-3, 1e-3, 1e-3, 1e-3] }, null, null, 70)!;
  assert.equal(cloud.count, 2);
  assert.equal(cloudOf({ v: [9.9e37], i: [1e-3] }, null, null, 70), null);
  assert.equal(cloudOf({ v: [], i: [] }, null, null, 70), null);
  assert.equal(lastReading({ v: [0.1, 9.9e37], i: [1e-3, 1e-3] }), null);
  assert.deepEqual(lastReading({ v: [0.1, 0.2], i: [1e-3, 2e-3] }), { v: 0.2, i: 2e-3 });
});

test("the lens's leads touch it", () => {
  // Five away from a circle of three: the lines to it are four long.
  const [a, b] = tangents({ x: 5, y: 0 }, { x: 0, y: 0, r: 3 })!;
  for (const point of [a, b]) {
    const [x, y] = point.split(" ").map(Number) as [number, number];
    assert.ok(Math.abs(Math.hypot(x, y) - 3) < 0.1 && Math.abs(Math.hypot(x - 5, y) - 4) < 0.1, point);
  }
  assert.notEqual(a, b);
  assert.equal(tangents({ x: 1, y: 1 }, { x: 0, y: 0, r: 3 }), null);
});
