import { test } from "node:test";
import assert from "node:assert/strict";
import type { MapSpot, QuantityStats } from "../../generated/maps";
import { edgeWords, positionWords, probeSpots, rangeLabels, spotWords } from "./probeSpots.ts";

const none: QuantityStats = { n: 0 };
const spot = (over: Partial<MapSpot>): MapSpot => ({
  file: "a.csv",
  index: 3,
  label: "Spot 3",
  x_mm: 10,
  y_mm: 0,
  stats: { n: 20, rs: { mean: 47.62, n: 20 }, rho: none, sigma: none },
  ...over,
});

test("a spot keeps the backend's value and says when it is left out", () => {
  const [shown] = probeSpots([spot({})], "rs", 1, new Set([3]));
  assert.deepEqual([shown!.value, shown!.excluded, shown!.at], [47.62, true, { x: 10, y: 0 }]);
  assert.equal(spotWords(shown!, "rs"), "Spot 3, 47.62 Ω/sq, x 10.0, y 0.0 mm, excluded");
  assert.equal(probeSpots([spot({ x_mm: null })], "rho", 1, new Set())[0]!.at, null);
});

test("the edge is noted past the warning, by the error in the file's own Rs when there is one", () => {
  const note = (over: Partial<MapSpot>) => probeSpots([spot(over)], "rs", 1, new Set())[0]!.edgeNote;
  assert.equal(note({ relative_error: 0.004, relative_error_rows: 0.0241 }), "+2.4 %");
  assert.equal(note({ relative_error: -0.031 }), "−3.1 %");
  assert.equal(note({ relative_error: 0.0099 }), null);
});

test("the ends of the scale share a prefix and show the difference between the spots", () => {
  assert.deepEqual(rangeLabels(46.31234, 48.4, "Ω/sq"), { low: "46.3", high: "48.4", unit: "Ω/sq" });
  assert.deepEqual(rangeLabels(0.00151, 0.00153, "Ω·cm"), { low: "1.510", high: "1.530", unit: "mΩ·cm" });
  assert.deepEqual(rangeLabels(46, 58.9, "Ω/sq"), { low: "46", high: "59", unit: "Ω/sq" });
});

test("a position is written with the decimals it has", () => {
  assert.equal(positionWords({ x: -18.7, y: 6.8 }, 0), "x −18.7, y 6.8 mm");
  assert.equal(positionWords({ x: 0.25, y: -0.001 }, -30), "x 0.25, y 0.00 mm, −30°");
});

test("a tip off the sample outranks the size of the edge effect", () => {
  assert.equal(edgeWords({ state: "caution", relativeError: 0.024 }, []), "Edge effect +2.4 %");
  assert.equal(edgeWords({ state: "off", relativeError: null }, [3, 4]), "Tips 3 and 4 are off the sample");
  assert.equal(edgeWords(null, [4]), "Tip 4 is off the sample");
  assert.equal(edgeWords(null, []), null);
});
