import { test } from "node:test";
import assert from "node:assert/strict";
import { outlineFromSettings } from "./geometry.ts";
import { hasFactor, isComplete, reshaped, settingsFor, sizeOf, sizeWords, twoSizes, type SampleSize } from "./sampleSize.ts";

const SIZES: [SampleSize, geometry: string, cm: number][] = [
  [{ shape: "circle", diameter: 50.8 }, "circle", 5.08],
  [{ shape: "square", side: 12 }, "square", 1.2],
  [{ shape: "rectangle", length: 75, width: 25 }, "rectangle_3", 2.5],
  [{ shape: "endless" }, "circle", 0],
];

test("one size sets the factor and the outline alike", () => {
  for (const [size, geometry, cm] of SIZES) {
    const settings = settingsFor(size);
    assert.equal(settings.fpp_geometry, geometry);
    assert.equal(settings.fpp_diameter_cm, cm);
    assert.equal(twoSizes(settings), null);
    assert.deepEqual(sizeOf(settings), size);
  }
  assert.deepEqual(outlineFromSettings(settingsFor({ shape: "rectangle", length: 75, width: 25 })), { shape: "rectangle", lengthMm: 75, widthMm: 25 });
});

test("a square stays one until its side is typed, and starts nothing meanwhile", () => {
  const settings = settingsFor({ shape: "square", side: null });
  assert.deepEqual(sizeOf(settings), { shape: "square", side: null });
  assert.equal(isComplete(sizeOf(settings)), false);
  assert.equal(settings.fpp_diameter_cm, 0);
  assert.equal(twoSizes(settings), null);
  assert.deepEqual(sizeOf(settingsFor({ shape: "rectangle", length: null, width: null })), { shape: "rectangle", length: null, width: null });
});

test("a rectangle the tables do not have keeps its outline and gets no other's factor", () => {
  const size: SampleSize = { shape: "rectangle", length: 25, width: 12 };
  const settings = settingsFor(size);
  assert.equal(hasFactor(size), false);
  assert.equal(settings.fpp_diameter_cm, 0);
  assert.deepEqual(sizeOf(settings), size);
  assert.equal(twoSizes(settings), null);
  // Across the array and not along it: 1:2 is not 2:1.
  assert.equal(hasFactor({ shape: "rectangle", length: 10, width: 20 }), false);
});

test("a profile from before outlines has the size its factor is for", () => {
  assert.deepEqual(sizeOf({ fpp_geometry: "rectangle_2", fpp_diameter_cm: 1, fpp_sample_shape: "unbounded" }), { shape: "rectangle", length: 20, width: 10 });
  assert.equal(twoSizes({ fpp_geometry: "rectangle_2", fpp_diameter_cm: 1, fpp_sample_shape: "unbounded" }), null);
});

test("a profile with two sizes is asked about", () => {
  const square = { fpp_sample_shape: "rectangle", fpp_sample_length_mm: 10, fpp_sample_width_mm: 10 };
  assert.deepEqual(twoSizes({ ...square, fpp_geometry: "circle", fpp_diameter_cm: 0 }), { corrected: { shape: "endless" }, outlined: { shape: "square", side: 10 } });
  assert.deepEqual(twoSizes({ ...square, fpp_geometry: "circle", fpp_diameter_cm: 1 })?.corrected, { shape: "circle", diameter: 10 });
  assert.notEqual(twoSizes({ ...square, fpp_geometry: "square", fpp_diameter_cm: 1.1 }), null);
  assert.equal(twoSizes({ ...square, fpp_geometry: "square", fpp_diameter_cm: 1 }), null);
});

test("a size half entered is not one yet, and is no conflict", () => {
  const half = settingsFor({ shape: "circle", diameter: null });
  assert.equal(isComplete(sizeOf(half)), false);
  assert.equal(outlineFromSettings(half), null);
  assert.equal(twoSizes({ ...half, fpp_diameter_cm: 5 }), null);
});

test("another shape does not inherit a length that is not its own", () => {
  assert.deepEqual(reshaped({ shape: "circle", diameter: 50 }, "square"), { shape: "square", side: null });
  assert.deepEqual(reshaped({ shape: "square", side: 10 }, "rectangle"), { shape: "rectangle", length: 10, width: null });
});

test("a size in words", () => {
  assert.equal(sizeWords({ shape: "circle", diameter: 50.8 }), "Ø 50.8 mm");
  assert.equal(sizeWords({ shape: "rectangle", length: 25, width: null }), "25 × ? mm");
});
