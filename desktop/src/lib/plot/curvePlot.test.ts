import { test } from "node:test";
import assert from "node:assert/strict";
import type { Prim } from "../map/scene.ts";
import { project, unproject } from "./axis.ts";
import { curvePlot, IV_AXES as IV, readCurvePlot, type XYCurve } from "./curvePlot.ts";
import { SCREEN, type PlotFigure } from "./figure.ts";

const frame = { id: "t", width: 900, height: 500, palette: SCREEN };
const plain = { logX: false, logY: false, zero: false };

const paths = (figure: PlotFigure) => figure.scene.prims.filter((p): p is Prim & { kind: "path" } => p.kind === "path");
const lines = (figure: PlotFigure) => paths(figure).filter((p) => !p.fill);
const texts = (figure: PlotFigure) => figure.scene.prims.flatMap((p) => (p.kind === "text" ? [p.text] : []));

/** The vertices of a drawn line, read back off the picture in data units. */
function vertices(d: string, figure: PlotFigure): [number, number][] {
  const panel = figure.panels[0]!;
  return [...d.matchAll(/(-?[\d.]+) (-?[\d.]+)/g)].map(([, x, y]) => [
    unproject(Number(x), figure.x.scale, figure.x.from, figure.x.to),
    unproject(Number(y), panel.scale, panel.bottom, panel.top),
  ]);
}

/** Every measured point is a vertex of the line, in the order measured. */
function assertDrawnAsMeasured(curve: XYCurve): void {
  const figure = curvePlot([curve], IV, plain, null, frame);
  const drawn = vertices(lines(figure)[0]!.d, figure);
  assert.equal(drawn.length, curve.x.length);
  const xSpan = figure.x.scale.max - figure.x.scale.min;
  const ySpan = figure.panels[0]!.scale.max - figure.panels[0]!.scale.min;
  drawn.forEach(([x, y], i) => {
    assert.ok(Math.abs(x - curve.x[i]!) < 1e-3 * xSpan, `point ${i}: x ${x}, measured ${curve.x[i]}`);
    assert.ok(Math.abs(y - curve.y[i]!) < 1e-3 * ySpan, `point ${i}: y ${y}, measured ${curve.y[i]}`);
  });
}

test("a snapback curve is drawn folding back, not sorted by voltage", () => {
  assertDrawnAsMeasured({ label: "Forward", color: "v", x: [0, 1, 2, 3, 1.4, 1.2, 1.4, 2], y: [0, 1e-3, 2e-3, 3e-3, 4e-3, 5e-3, 6e-3, 7e-3] });
});

test("points clamped at one voltage are all drawn, the clamped ones hollow", () => {
  const curve: XYCurve = {
    label: "Forward", color: "v",
    x: [0, 1, 2, 2, 2], y: [0, 1e-3, 2e-3, 2.4e-3, 2.2e-3],
    compliance: ["OK", "OK", "I_COMP", "RANGE_COMP", "I_COMP"],
  };
  assertDrawnAsMeasured(curve);
  const figure = curvePlot([curve], IV, plain, null, frame);
  const hollow = paths(figure).find((p) => p.fill === SCREEN.plot);
  assert.equal(hollow?.d.match(/M/g)?.length, 3);
  // Each by its name: the range that holds the source is not the limit that was set.
  assert.ok(texts(figure).includes("at the current limit, held by the measurement range"));
});

test("two legs over the same voltages stay two curves, told apart without colour", () => {
  const up: XYCurve = { label: "Forward", color: "v", x: [0, 1, 2], y: [0, 1, 2] };
  const down: XYCurve = { label: "Reverse", color: "i", dashed: true, x: [2, 1, 0], y: [2, 1.5, 0.5] };
  const figure = curvePlot([up, down], IV, plain, null, frame);
  assert.equal(lines(figure).length, 2);
  assert.deepEqual(lines(figure).map((p) => p.dash !== undefined), [false, true]);
  assert.ok(texts(figure).includes("Forward") && texts(figure).includes("Reverse"));
});

test("an overflow in a sweep is neither drawn nor allowed to set the scale", () => {
  const figure = curvePlot([{ label: "Forward", color: "v", x: [0, 1, 2, 3], y: [0, 1, 9.9e37, 3] }], IV, plain, null, frame);
  assert.ok(figure.panels[0]!.scale.max < 5);
  assert.equal(vertices(lines(figure)[0]!.d, figure).length, 2);
});

test("a semi-log plot of a diode shows both directions as magnitudes, and says so", () => {
  const curve: XYCurve = { label: "Forward", color: "v", x: [-1, 0, 0.3, 0.6], y: [-1e-9, 0, 1e-6, 1e-3] };
  const figure = curvePlot([curve], IV, { ...plain, logY: true }, null, frame);
  assert.ok(texts(figure).includes("|I| (A)"));
  assert.ok(figure.panels[0]!.scale.min <= 1e-9 && figure.panels[0]!.scale.min > 1e-11);
});

test("the cursor reads the measured point nearest it", () => {
  const curve: XYCurve = { label: "Forward", color: "v", x: [0, 1, 1], y: [0, 1e-3, 2e-3], compliance: ["OK", "OK", "COMP"] };
  const figure = curvePlot([curve], IV, plain, null, frame);
  const { scale, top, bottom } = figure.panels[0]!;
  const x = project(1, figure.x.scale, figure.x.from, figure.x.to);
  const y = project(2e-3, scale, bottom, top);
  assert.equal(readCurvePlot([curve], IV, figure, x - 9, y + 12)?.text, "point 3   V 1.00000 V   I 2.00000 mA   at the limit");
  assert.equal(readCurvePlot([curve], IV, figure, x - 200, y), null);
});
