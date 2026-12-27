import { test } from "node:test";
import assert from "node:assert/strict";
import { project } from "./axis.ts";
import { histogramBins, histogramPlot, readHistogram, readSpotPlot, spotPlot, type Quantity, type SpotValue } from "./distribution.ts";
import { SCREEN } from "./figure.ts";

const RS: Quantity = { label: "Rs", unit: "Ω/sq", color: "derived" };
const frame = { id: "t", width: 600, height: 300, palette: SCREEN };

test("every sample is in exactly one bin, the highest included", () => {
  const values = Array.from({ length: 48 }, (_, i) => 450 + (i % 16) / 10);
  const bins = histogramBins(values);
  assert.equal(bins.length, 16);
  assert.equal(bins.reduce((n, b) => n + b.count, 0), 48);
  assert.equal(bins[0]!.from, 450);
  assert.ok(Math.abs(bins.at(-1)!.to - 451.5) < 1e-9);
});

test("lost and overflowed samples are not counted", () => {
  const bins = histogramBins([1, 2, null, NaN, 9.9e37, 3]);
  assert.equal(bins.reduce((n, b) => n + b.count, 0), 3);
  assert.ok(bins.at(-1)!.to < 4);
  assert.deepEqual(histogramBins([null, NaN]), []);
});

test("equal samples are one bar, not a spread of rounding", () => {
  const bins = histogramBins([453.2, 453.2 + 1e-13, 453.2]);
  assert.equal(bins.length, 1);
  assert.equal(bins[0]!.count, 3);
});

test("a histogram's bars stand on zero and are counted in whole samples", () => {
  const bins = histogramBins([1, 1.1, 1.25, 1.9, 2]);
  const figure = histogramPlot(bins, RS, 1.45, frame);
  assert.equal(figure.panels[0]!.scale.min, 0);
  const counts = figure.scene.prims.flatMap((p) => (p.kind === "text" && p.anchor === "end" && /^[\d.]+$/.test(p.text) ? [Number(p.text)] : []));
  assert.ok(counts.length > 0 && counts.every(Number.isInteger), `${counts}`);
  assert.match(readHistogram(bins, RS, figure, project(1.05, figure.x.scale, figure.x.from, figure.x.to))!, /2 samples$/);
});

const SPOTS: SpotValue[] = [
  { label: "1", value: 450, u: 2 },
  { label: "2", value: null, u: null },
  { label: "edge", value: 460, u: null },
];

test("a spot with no result keeps its place, and does not move the axis", () => {
  const figure = spotPlot(SPOTS, RS, 455, frame);
  const { min, max } = figure.panels[0]!.scale;
  assert.ok(min > 440 && min <= 448 && max >= 460 && max < 470, `${min} to ${max}`);
  const names = figure.scene.prims.flatMap((p) => (p.kind === "text" && ["1", "2", "edge"].includes(p.text) ? [p.text] : []));
  assert.deepEqual(names, ["1", "2", "edge"]);
  const at = (spot: number) => project(spot, figure.x.scale, figure.x.from, figure.x.to);
  assert.deepEqual(readSpotPlot(SPOTS, RS, figure, at(2)), { text: "2   no result", dots: [] });
  assert.equal(readSpotPlot(SPOTS, RS, figure, at(1))?.text, "1   450.0 ± 2.0 Ω/sq");
});

test("a map with no results yet still has a chart to fill", () => {
  const figure = spotPlot([], RS, null, frame);
  assert.ok(figure.scene.prims.length > 0);
  assert.equal(readSpotPlot([], RS, figure, 300), null);
});
