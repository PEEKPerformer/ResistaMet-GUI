// The rule is the usual one for stating a result (GUM 7.2.6: the uncertainty
// to at most two significant digits, the estimate rounded to agree with it).

import { test } from "node:test";
import assert from "node:assert/strict";
import { readout } from "./readout.ts";

const split = (value: number, u: number, unit = "Ω") => {
  const { sure, doubtful, uncertainty, unit: shown } = readout({ value, u }, unit);
  return [sure, doubtful, uncertainty, shown];
};

test("the digits the uncertainty reaches are set apart, none is dropped", () => {
  assert.deepEqual(split(102.4081, 0.0614), ["102.4", "08", "0.061", "Ω"]);
  assert.deepEqual(split(12.5293e-6, 0.0158e-6, "A"), ["12.5", "29", "0.016", "µA"]);
  assert.deepEqual(split(453.42, 2.13, "Ω/sq"), ["45", "3.4", "2.1", "Ω/sq"]);
});

test("an uncertainty in the tens reaches whole digits", () => {
  assert.deepEqual(split(1234.4, 25, "Ω/sq"), ["12", "34", "25", "Ω/sq"]);
  assert.deepEqual(split(48020, 29), ["48.0", "20", "0.029", "kΩ"]);
});

test("the uncertainty is rounded before its first figure is found", () => {
  assert.deepEqual(split(100.0432, 0.0996), ["100.", "04", "0.10", "Ω"]);
});

test("a value smaller than its uncertainty has no digit to trust, and keeps its sign", () => {
  assert.deepEqual(split(-0.3, 1.2), ["−", "0.3", "1.2", "Ω"]);
  assert.deepEqual(split(-5, 120, "Ω/sq"), ["−", "5", "120", "Ω/sq"]);
  assert.deepEqual(split(0.004, 1.2), ["", "0.0", "1.2", "Ω"]);
});

test("without an uncertainty no digit is set apart", () => {
  for (const u of [null, undefined, 0, Number.NaN]) {
    const shown = readout({ value: -102.4081, u }, "Ω");
    assert.deepEqual([shown.sure, shown.doubtful, shown.uncertainty], ["−102.41", "", null]);
  }
});

// Every reading in the traces taken from the instrument (tests/fixtures) has
// seven figures.
test("no number has more digits than the instrument sends", () => {
  assert.equal(readout({ value: 100.0000004, u: 3e-9 }, "Ω").text, "100.00 Ω");
  assert.equal(readout({ value: 100.00004, u: 1e-4 }, "Ω").text, "100.0000 ± 0.0001 Ω");
  assert.equal(readout({ value: 1.0002061, u: 2.4e-6 }, "V").text, "1.000206 ± 0.000002 V");
});

test("a bound says so and claims no uncertainty", () => {
  const shown = readout({ value: 5012, u: 3, bound: "≥" }, "Ω");
  assert.deepEqual([shown.bound, shown.sure, shown.doubtful, shown.uncertainty, shown.unit], ["≥", "5.01", "", null, "kΩ"]);
  assert.equal(shown.text, "≥ 5.01 kΩ");
});

test("the instrument's overflow value is never shown as a number", () => {
  // 2400 User's Manual, remote operation: +9.9E37 is overflow, +9.91E37 is NAN.
  for (const value of [9.9e37, -9.9e37, 9.91e37]) assert.equal(readout({ value, u: 1 }, "Ω").text, "over range");
  assert.equal(readout({ value: null }, "Ω").text, "no reading");
  assert.equal(readout({ value: Number.NaN }, "Ω").text, "no reading");
});

test("the text is the whole statement", () => {
  assert.equal(readout({ value: 0.81422, u: 0.0009 }, "Ω").text, "814.22 ± 0.90 mΩ");
});

test("a number without a unit takes no prefix", () => {
  assert.equal(readout({ value: 0.52, u: 0.04 }).text, "0.520 ± 0.040");
  assert.equal(readout({ value: 2310, u: null }).text, "2310.0");
});
