import assert from "node:assert/strict";
import { test } from "node:test";
import {
  curveFrame,
  fitEnds,
  fitPath,
  headingAt,
  legName,
  legPaths,
  pointsOf,
  windowOf,
  type CurvePoint,
  type Leg,
  type Window,
} from "./ivGeometry.ts";
import type { Ask } from "./operating.ts";

const leg = (points: [number, number][], direction: Leg["direction"] = "forward", stopped: number[] = []): Leg => ({
  direction,
  voltages: points.map((p) => p[0]),
  currents: points.map((p) => p[1]),
  compliance: points.map((_, k) => (stopped.includes(k) ? "I_COMP" : "OK")),
});
const real = (points: (CurvePoint | null)[]): CurvePoint[] => points.filter((p) => p !== null);
const sweep = (source: Ask["source"], start: number, stop: number, limit: number): Ask => ({
  source,
  drive: { kind: "sweep", start, stop },
  limit,
});

const AREA = { left: 0, top: 0, right: 100, bottom: 100 };
const TEN = { min: 0, max: 10, log: false };
const frame = curveFrame(AREA, TEN, TEN);

test("a curve that folds back is drawn in the order it was measured", () => {
  // Snap-back: 6 V is met twice, and the second time comes last.
  const { line, dots } = legPaths(
    frame,
    pointsOf(
      leg([
        [0, 0],
        [6, 1],
        [8, 2],
        [6, 3],
        [4, 5],
      ]),
    ),
  );
  assert.equal(line, "M0 100L60 90L80 80L60 70L40 50");
  assert.equal(dots.match(/M/g)?.length, 5, "no two points merged");
});

test("a missing or overflowed reading breaks the line", () => {
  const { line, dots } = legPaths(
    frame,
    pointsOf(
      leg([
        [0, 0],
        [1, 1],
        [2, 9.9e37],
        [NaN, 3],
        [4, 4],
        [5, 5],
      ]),
    ),
  );
  assert.equal(line, "M0 100L10 90M40 60L50 50");
  assert.equal(dots.match(/M/g)?.length, 4);
});

test("points at the limit are drawn apart from the others", () => {
  const { dots, stopped } = legPaths(
    frame,
    pointsOf(
      leg(
        [
          [1, 1],
          [2, 2],
          [2, 2],
        ],
        "forward",
        [1, 2],
      ),
    ),
  );
  assert.equal(dots, "M10 90h0");
  assert.equal(stopped.match(/M/g)?.length, 2);
});

test("a point keeps what was said of it", () => {
  const stopped = {
    ...leg([
      [1, 1],
      [2, 2],
    ]),
    compliance: ["OK", "V_COMP"],
  };
  assert.deepEqual(
    real(pointsOf(stopped)).map((p) => p.flag),
    ["OK", "V_COMP"],
  );
});

test("before the first point the paper is the ask", () => {
  assert.deepEqual(windowOf(sweep("voltage", -1, 1, 6e-3), []), {
    v: [-1, 1],
    i: [-6e-3, 6e-3],
    walls: { upper: true, lower: true },
  });
  assert.deepEqual(windowOf(sweep("voltage", 0, 1, 6e-3), []), {
    v: [0, 1],
    i: [0, 6e-3],
    walls: { upper: true, lower: false },
  });
  assert.deepEqual(windowOf(sweep("current", 0, 5e-3, 2), []), {
    v: [0, 2],
    i: [0, 5e-3],
    walls: { upper: true, lower: false },
  });
});

test("a limit far above the curve does not flatten it", () => {
  const points = real(
    pointsOf(
      leg([
        [0, 0],
        [1, 2.3e-3],
      ]),
    ),
  );
  const window = windowOf(sweep("voltage", 0, 1, 0.1), points);
  assert.equal(window.walls.upper, false);
  assert.ok(window.i[1] >= 2.3e-3 && window.i[1] <= 3e-3, String(window.i[1]));
  assert.equal(windowOf(sweep("voltage", 0, 1, 5e-3), points).i[1], 5e-3, "a limit within reach stays on the paper");
});

test("every point is on the paper, wherever it fell", () => {
  const strays: [number, number][] = [
    [-0.02, -1e-5],
    [0.4, 7e-3],
    [1.03, -2e-3],
  ];
  const points = real(pointsOf(leg(strays)));
  for (const ask of [null, sweep("voltage", 0, 1, 6e-3), sweep("current", 0, 6e-3, 1)]) {
    const { v, i } = windowOf(ask, points);
    for (const p of points) assert.ok(p.v >= v[0] && p.v <= v[1] && p.i >= i[0] && p.i <= i[1], `${p.v}, ${p.i}`);
  }
});

test("zero stays on the paper unless the sweep is far from it", () => {
  assert.deepEqual(windowOf(sweep("voltage", 0.5, 1, 1), []).v, [0, 1]);
  assert.deepEqual(windowOf(sweep("voltage", 99, 100, 1), []).v, [99, 100]);
  assert.deepEqual(windowOf(sweep("voltage", -1, -0.5, 1), []).v, [-1, 0]);
});

test("no ask and no points still make a paper", () => {
  const { v, i } = windowOf(null, []);
  assert.ok(v[1] > v[0] && i[1] > i[0]);
  const flat = windowOf(sweep("voltage", 0, 0, 1), real(pointsOf(leg([[0, 0]]))));
  assert.ok(flat.v[1] > flat.v[0] && flat.i[1] > flat.i[0]);
});

test("the straight line is cut where it leaves the paper", () => {
  const window: Window = { v: [-1, 1], i: [-6e-3, 6e-3], walls: { upper: true, lower: true } };
  // v = 0.1 + 100 i: at -6 mA it is at -0.5 V, at 6 mA at 0.7 V.
  const [from, to] = fitEnds(window, 100, 0.1)!;
  assert.ok(Math.abs(from.v + 0.5) < 1e-12 && Math.abs(from.i + 6e-3) < 1e-12);
  assert.ok(Math.abs(to.v - 0.7) < 1e-12 && Math.abs(to.i - 6e-3) < 1e-12);
  // 1 kohm reaches the sides first: 1 V is 1 mA.
  assert.deepEqual(
    fitEnds(window, 1000, 0)!.map((p) => p.i),
    [-1e-3, 1e-3],
  );
  assert.equal(fitEnds(window, 100, 50), null, "it misses the paper");
});

test("the arrowhead points the way the leg went", () => {
  const up: [number, number][] = [
    [0, 0],
    [5, 0],
    [10, 0],
  ];
  assert.deepEqual(headingAt(frame, pointsOf(leg(up)), 0.7), { x: 70, y: 100, degrees: 0 });
  assert.deepEqual(headingAt(frame, pointsOf(leg([...up].reverse(), "reverse")), 0.7), { x: 30, y: 100, degrees: 180 });
  assert.equal(
    headingAt(
      frame,
      pointsOf(
        leg([
          [0, 0],
          [1, 0],
        ]),
      ),
      0.5,
    ),
    null,
  );
});

test("the arrowhead never sits in a hole", () => {
  const holed = pointsOf(
    leg([
      [0, 0],
      [3, 0],
      [5, NaN],
      [7, 0],
      [10, 0],
    ]),
  );
  for (const share of [0.2, 0.5, 0.8]) {
    const { x } = headingAt(frame, holed, share)!;
    assert.ok(x <= 30 || x >= 70, String(x));
  }
});

test("the arrowhead stays on the paper when the leg runs off it", () => {
  const long = pointsOf(leg([[0, 5], [5, 5], [10, 5], [40, 5], [90, 5]]));
  const { x } = headingAt(frame, long, 0.72)!;
  assert.ok(x <= 100, String(x));
});

test("zero has no place on a logarithmic axis: the line breaks there", () => {
  const decades = curveFrame(AREA, TEN, { min: 1e-3, max: 1, log: true });
  const { line } = legPaths(decades, pointsOf(leg([[0, -1], [2, -0.1], [4, 0], [6, 0.1], [8, 1]])));
  // -1 and 1 are at the top, a tenth of it a third of the way down.
  assert.equal(line, "M0 0L20 33.3M60 33.3L80 0");
});

test("a straight line on logarithmic axes keeps to v = offset + R i", () => {
  // 1 V over 100 ohm is 10 mA, and 10 V 100 mA: from corner to corner.
  const scales = [{ min: 1, max: 10, log: true }, { min: 1e-2, max: 0.1, log: true }] as const;
  const straight = fitPath(curveFrame(AREA, ...scales), 100, 0, [1]);
  assert.ok(straight.startsWith("M0 100L") && straight.endsWith("L100 0"), straight);
  // With 1 V of offset no current flows at 1 V, which such an axis cannot show.
  assert.ok(!fitPath(curveFrame(AREA, ...scales), 100, 1, [1]).startsWith("M0 "));
});

test("no line is drawn for a fit that gave none", () => {
  for (const ohms of [NaN, 0, Infinity]) assert.equal(fitPath(frame, ohms, 0, [1]), "");
});

test("a leg is named for the way it went", () => {
  assert.equal(legName(leg([[-1, -1], [1, 1]])), "Up");
  assert.equal(legName(leg([[1, 1], [-1, -1]])), "Down");
  assert.equal(legName(leg([[1, 1], [-1, -1]], "reverse")), "Back");
  assert.equal(legName(leg([[0, 1], [0, -1]])), "Down", "a short: only the sourced current moves");
});
