import assert from "node:assert/strict";
import { test } from "node:test";
import { amps } from "./asks.fixture.ts";
import { atDecades, LINEAR_I, LINEAR_V } from "./axis.ts";
import { envelopeOf } from "./envelope.ts";
import type { Ask } from "./operating.ts";
import {
  boxesOf,
  frameOf,
  hatching,
  hazardBands,
  labelBox,
  loadLine,
  outlinePath,
  overlap,
  placed,
  scaleLabel,
  scalePath,
  type Frame,
  type Label,
  type XY,
} from "./planeGeometry.ts";

const M2400 = envelopeOf({
  model: "2400",
  max_source_v: 210,
  max_source_i: 1.05,
  max_power_w: 22,
  source_limits: [
    [21, 1.05],
    [210, 0.105],
  ],
})!;
const M2420 = envelopeOf({
  model: "2420",
  max_source_v: 63,
  max_source_i: 3.15,
  max_power_w: 66,
  source_limits: [
    [21, 3.15],
    [63, 1.05],
  ],
})!;
const AREA = { left: 0, top: 0, right: 800, bottom: 600 };
const frame = frameOf(AREA, M2400, 0.5, 20);

const vertices = (d: string): XY[] =>
  [...d.matchAll(/(-?[\d.]+) (-?[\d.]+)/g)].map(([, x, y]) => ({ x: Number(x), y: Number(y) }));
const close = (a: XY, b: XY, within = 0.11): boolean => Math.abs(a.x - b.x) <= within && Math.abs(a.y - b.y) <= within;
const spot = (f: Frame, v: number, i: number): XY => ({ x: f.x(v), y: f.y(i) });

test("the model's range fills the area, with zero in the middle", () => {
  assert.deepEqual(spot(frame, 0, 0), { x: 400, y: 300 });
  assert.ok(close(spot(frame, 210, 1.05), { x: 800, y: 0 }));
  assert.ok(close(spot(frame, -210, -1.05), { x: 0, y: 600 }));
});

test("a value beyond the range is drawn outside it, but not far", () => {
  assert.ok(frame.x(400) > 800);
  assert.equal(frame.x(1e9), 820);
  assert.equal(frame.y(-1e9), 620);
});

test("a lower origin gives the first quadrant the room", () => {
  const low = frameOf(AREA, M2400, 0.8);
  assert.equal(low.cy, 480);
  assert.ok(close(spot(low, 210, 1.05), { x: 800, y: 0 }));
  assert.ok(low.y(-1.05) > AREA.bottom);
});

for (const ohms of [0.01, 1e3, 4.79e6, 1e11]) {
  test(`every point of the ${ohms} ohm line obeys Ohm's law`, () => {
    // Large enough that a tenth of a pixel is a small part of a decade.
    const big = frameOf({ left: 0, top: 0, right: 20000, bottom: 20000 }, M2400);
    const [perVolt, perAmp] = [big.x(1e-2) - big.x(1e-3), big.y(1e-4) - big.y(1e-3)];
    const points = vertices(loadLine(big, ohms, Math.min(210, 1.05 * ohms)));
    assert.deepEqual(points[0], { x: 10000, y: 10000 });
    for (const p of points.slice(1)) {
      const v = atDecades((p.x - 10000) / perVolt, LINEAR_V);
      const i = atDecades((10000 - p.y) / perAmp, LINEAR_I);
      assert.ok(Math.abs(v / i / ohms - 1) < 0.02 || Math.min(v, i) < 1e-11, `${v} V, ${i} A`);
    }
    assert.ok(close(points.at(-1)!, spot(big, Math.min(210, 1.05 * ohms), Math.min(1.05, 210 / ohms))));
  });
}

test("a negative voltage draws the line into the third quadrant", () => {
  const end = vertices(loadLine(frame, 100, -0.1)).at(-1)!;
  assert.ok(close(end, spot(frame, -0.1, -1e-3)));
});

test("the outline is closed and the same in all four quadrants", () => {
  const points = vertices(outlinePath(frame, M2400));
  assert.equal(points.length, 16, "four quarters of five points, sharing the four on the axes");
  for (const p of points) {
    for (const mirrored of [
      { x: 800 - p.x, y: p.y },
      { x: p.x, y: 600 - p.y },
    ])
      assert.ok(
        points.some((q) => close(q, mirrored)),
        `${p.x},${p.y}`,
      );
  }
});

test("what 1 mA with a 5 V limit can read runs along the steps to 5 kohm", () => {
  const points = vertices(scalePath(frame, M2400, 0, 5000));
  // 210 V over 5 kohm is 42 mA.
  const expected = [
    [0, 1.05],
    [21, 1.05],
    [21, 0.105],
    [210, 0.105],
    [210, 0.042],
  ].map(([v, i]) => spot(frame, v!, i!));
  assert.equal(points.length, expected.length);
  points.forEach((p, k) => assert.ok(close(p, expected[k]!), `${k}: ${p.x},${p.y}`));
});

test("what 10 V with a 100 mA limit can read begins at 100 ohm", () => {
  const points = vertices(scalePath(frame, M2400, 100, Infinity));
  // 21 V over 100 ohm is 210 mA; the corners at 200 ohm and 2 kohm follow.
  const expected = [
    [21, 0.21],
    [21, 0.105],
    [210, 0.105],
    [210, 0],
  ].map(([v, i]) => spot(frame, v!, i!));
  assert.equal(points.length, expected.length);
  points.forEach((p, k) => assert.ok(close(p, expected[k]!), `${k}: ${p.x},${p.y}`));
});

const sweep = (start: number, stop: number): Ask => ({
  source: "voltage",
  drive: { kind: "sweep", start, stop },
  limit: 0.01,
});

test("a box reaches from zero to the level and to the limit", () => {
  assert.deepEqual(boxesOf(amps(1e-3, 5), M2420), [
    { start: { v: 0, i: 0 }, level: { v: 0, i: 1e-3 }, corner: { v: 5, i: 1e-3 }, foot: { v: 5, i: 0 }, sign: 1 },
  ]);
});

test("a negative source has its box, limit and all, in the third quadrant", () => {
  const [box, ...more] = boxesOf(amps(-1e-3, 5), M2420);
  assert.equal(more.length, 0);
  assert.deepEqual([box!.corner, box!.sign], [{ v: -5, i: -1e-3 }, -1]);
});

test("a reversed current has two mirrored boxes", () => {
  const boxes = boxesOf({ source: "current", drive: { kind: "reversal", level: 1e-4 }, limit: 5 }, M2420);
  assert.deepEqual(
    boxes.map((b) => b.corner),
    [
      { v: 5, i: 1e-4 },
      { v: -5, i: -1e-4 },
    ],
  );
});

test("a sweep covers what it sweeps, not what lies before its start", () => {
  assert.deepEqual(
    boxesOf(sweep(0.5, 1), M2420).map((b) => [b.start.v, b.level.v]),
    [[0.5, 1]],
  );
  assert.deepEqual(
    boxesOf(sweep(2, -0.5), M2420).map((b) => [b.start.v, b.level.v]),
    [
      [0, 2],
      [0, -0.5],
    ],
  );
  assert.deepEqual(
    boxesOf(sweep(-2, -1), M2420).map((b) => [b.start.v, b.level.v]),
    [[-1, -2]],
  );
});

test("a source at zero has a box without height, and auto-ohms has none", () => {
  assert.deepEqual(
    boxesOf(amps(0, 5), M2420).map((b) => b.corner),
    [{ v: 5, i: 0 }],
  );
  assert.deepEqual(boxesOf(amps(null, null), M2420), []);
});

test("an unknown limit leaves the box open to the model's own", () => {
  assert.equal(boxesOf(amps(2, null), M2420)[0]!.corner.v, 21);
  assert.equal(boxesOf(amps(1e-3, null), M2420)[0]!.corner.v, 63);
});

test("the hazard zone begins at the threshold and ends with the model, on the sides the ask reaches it", () => {
  const f = frameOf(AREA, M2420);
  const zone = (ask: Ask, threshold = 30) => hazardBands(f, M2420, threshold, boxesOf(ask, M2420)).map(({ left, right }) => [left, right]);
  const [above, below] = [[f.x(30), 800], [0, f.x(-30)]];
  assert.deepEqual(zone(amps(1e-3, 60)), [above]);
  assert.deepEqual(zone(amps(-1e-3, 30)), [below]);
  assert.deepEqual(zone(sweep(-40, 40)), [above, below]);
  assert.deepEqual(zone(sweep(0, 1)), []);
  assert.deepEqual(zone(amps(1e-3, 60), 0), [], "switched off");
  assert.deepEqual(zone(amps(1e-3, 60), 63), [], "out of the model's reach");
});

/** Start of each tick, and where its other end is. */
const ticks = (d: string): (XY & { tipX: number; tipY: number })[] =>
  [...d.matchAll(/M(\S+) (\S+)l(\S+) (\S+?)(?=M|$)/g)].map(([, x, y, dx, dy]) => ({
    x: Number(x),
    y: Number(y),
    tipX: Number(x) + Number(dx),
    tipY: Number(y) + Number(dy),
  }));

test("the hatching lies behind the wall and within its length", () => {
  const right = ticks(hatching({ x: 100, y: 20 }, { x: 100, y: 80 }, 1, 9));
  const left = ticks(hatching({ x: 100, y: 20 }, { x: 100, y: 80 }, -1, 9));
  const lid = ticks(hatching({ x: 20, y: 50 }, { x: 80, y: 50 }, 1, 9));
  const floor = ticks(hatching({ x: 20, y: 50 }, { x: 80, y: 50 }, -1, 9));
  for (const wall of [right, left, lid, floor]) assert.ok(wall.length >= 5);
  assert.ok(right.every((t) => t.x === 100 && t.tipX > 100) && left.every((t) => t.x === 100 && t.tipX < 100));
  assert.ok(lid.every((t) => t.y === 50 && t.tipY < 50) && floor.every((t) => t.y === 50 && t.tipY > 50));
  for (const t of [...right, ...left])
    assert.ok(Math.min(t.y, t.tipY) >= 20 && Math.max(t.y, t.tipY) <= 80, `${t.y} to ${t.tipY}`);
  for (const t of [...lid, ...floor])
    assert.ok(Math.min(t.x, t.tipX) >= 20 && Math.max(t.x, t.tipX) <= 80, `${t.x} to ${t.tipX}`);
});

test("labels on the scale sit outside the outline", () => {
  const top = scaleLabel(frame, M2400, 1, "1 ohm", 8);
  assert.ok(labelBox(top).bottom < frame.y(1.05));
  const side = scaleLabel(frame, M2400, 1e6, "1 Mohm", 8);
  assert.ok(labelBox(side).left > frame.x(210));
});

test("labels never overlap, and the important ones win", () => {
  const label = (text: string, x: number): Label => ({ text, x, y: 100, anchor: "middle" });
  const kept = placed([label("1 kohm", 100), label("10 kohm", 120), label("1 Mohm", 200), label("off the edge", 5)], {
    left: 0,
    top: 0,
    right: 400,
    bottom: 200,
  });
  assert.deepEqual(
    kept.map((l) => l.text),
    ["1 kohm", "1 Mohm"],
  );
  assert.ok(!overlap(labelBox(kept[0]!), labelBox(kept[1]!)));
});
