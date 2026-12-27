import assert from "node:assert/strict";
import { test } from "node:test";
import { fromCm, lengthUnit, thicknessText, toCm } from "./thickness.ts";

test("each size has the unit people say it in", () => {
  // 150 nm of ITO, a 525 µm wafer, a 1.5 mm slab; 1 µm and 1 mm themselves.
  assert.deepEqual([1.5e-5, 5.25e-2, 0.15, 1e-4, 0.1].map(thicknessText), ["150 nm", "525 µm", "1.5 mm", "1 µm", "1 mm"]);
});

test("a thickness that is not given waits for a film's", () => {
  assert.equal(lengthUnit(0), "nm");
});

test("what is typed is stored without the noise of the conversion", () => {
  assert.equal(toCm(150, "nm"), 0.000015);
  assert.equal(toCm(0.3, "µm"), 0.00003);
  assert.equal(fromCm(toCm(123.4, "nm"), "nm"), 123.4);
});
