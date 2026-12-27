import { test } from "node:test";
import assert from "node:assert/strict";
import { outlineOf, spacingOf } from "./film.ts";

const header = (metadata: Record<string, unknown>) => ({ metadata });

test("the sample is drawn as large as its file says, and not guessed at", () => {
  assert.deepEqual(outlineOf(header({ "spot.sample.shape": "circle", "spot.sample.diameter_mm": 25.4 })), { shape: "circle", diameterMm: 25.4 });
  assert.deepEqual(outlineOf(header({ "spot.sample.shape": "rectangle", "spot.sample.width_mm": 10, "spot.sample.length_mm": 20 })), { shape: "rectangle", widthMm: 10, lengthMm: 20 });
  assert.deepEqual(outlineOf(header({ "spot.sample.shape": "unbounded" })), { shape: "unbounded" });
  assert.equal(outlineOf(header({ "spot.sample.shape": "circle" })), null);
  assert.equal(outlineOf(null), null);
});

test("the tips are as far apart as they were: 0.1016 cm is 1.016 mm", () => {
  assert.equal(spacingOf(header({ "params.probe_spacing_cm": 0.1016 })), 1.016);
  assert.equal(spacingOf(null), 1.016);
});
