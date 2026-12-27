import { test } from "node:test";
import assert from "node:assert/strict";
import { axisLabels, toSignificant } from "./format.ts";

test("axis labels on 2.5-step ticks say what the ticks are", () => {
  assert.deepEqual(axisLabels([0, 2.5, 5, 7.5, 10]), ["0.0", "2.5", "5.0", "7.5", "10.0"]);
  assert.deepEqual(axisLabels([0, 0.25, 0.5, 0.75, 1]), ["0.00", "0.25", "0.50", "0.75", "1.00"]);
  assert.deepEqual(
    axisLabels([10.07, 10.0725, 10.075, 10.0775, 10.08], "Ω"),
    ["10.0700 Ω", "10.0725 Ω", "10.0750 Ω", "10.0775 Ω", "10.0800 Ω"],
  );
});

test("axis labels carry no more decimals than the ticks need", () => {
  assert.deepEqual(axisLabels([0, 5, 10, 15]), ["0", "5", "10", "15"]);
  assert.deepEqual(axisLabels([0, 0.002, 0.004], "A"), ["0 mA", "2 mA", "4 mA"]);
  // Binary floating point is not a reason for another digit.
  assert.deepEqual(axisLabels([1.1, 1.2, 1.2 + 0.1], "V"), ["1.1 V", "1.2 V", "1.3 V"]);
});

test("a tick by itself is written as short as it is", () => {
  // 1e-5 / 1e-6 is 10.000000000000002 to a computer.
  assert.deepEqual(axisLabels([1e-5], "Ω"), ["10 µΩ"]);
  assert.deepEqual(axisLabels([2.5e-3], "V"), ["2.5 mV"]);
});

test("a spread that is only rounding is 0, not a row of zeros", () => {
  assert.equal(toSignificant(1.4e-14, 2), "0");
  assert.equal(toSignificant(0.0031, 2), "0.0031");
});
