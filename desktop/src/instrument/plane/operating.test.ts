// Expected values are Ohm's law worked by hand, in the comments beside them.

import assert from "node:assert/strict";
import { test } from "node:test";
import { envelopeOf } from "./envelope.ts";
import {
  beyondModel,
  loadLineVerdict,
  operatingPoint,
  peakSource,
  reachableVolts,
  readableRange,
  sourceJump,
  type Ask,
  type Reading,
} from "./operating.ts";

const amps = (level: number | null, limit: number | null): Ask => ({
  source: "current",
  drive: { kind: "level", level },
  limit,
});
const volts = (level: number, limit: number): Ask => ({ source: "voltage", drive: { kind: "level", level }, limit });
const sweep = (source: Ask["source"], start: number, stop: number, limit: number): Ask => ({
  source,
  drive: { kind: "sweep", start, stop },
  limit,
});
const reversal = (level: number, limit: number): Ask => ({
  source: "current",
  drive: { kind: "reversal", level },
  limit,
});

function near(actual: number | undefined, expected: number): void {
  assert.ok(
    actual !== undefined && Math.abs(actual - expected) <= 1e-9 * Math.max(1e-15, Math.abs(expected)),
    `${actual} is not ${expected}`,
  );
}

test("a current source reads up to limit over level", () => {
  assert.deepEqual(readableRange(amps(1e-3, 5)), { side: "up to", ohms: 5000 }); // 5 V / 1 mA
  assert.deepEqual(readableRange(amps(-2, 5)), { side: "up to", ohms: 2.5 }); // 5 V / 2 A
  near(readableRange(reversal(1e-4, 5))?.ohms, 50e3); // 5 V / 100 uA
});

test("a voltage source reads down to level over limit", () => {
  assert.deepEqual(readableRange(volts(10, 1e-3)), { side: "down to", ohms: 10e3 }); // 10 V / 1 mA
  near(readableRange(sweep("voltage", -1, 0.5, 6e-3))?.ohms, 166.6666666667); // 1 V / 6 mA, at the far end
});

test("zero or unknown source or limit reads nothing", () => {
  for (const ask of [amps(0, 5), amps(1e-3, 0), volts(0, 1e-3), amps(null, null), amps(1e-3, null)])
    assert.equal(readableRange(ask), null);
});

const POINTS: [string, Ask, number, number, number, boolean][] = [
  ["1 mA through 102.47 ohm", amps(1e-3, 5), 102.47, 0.10247, 1e-3, false],
  ["2 A asked, 5 V limit, 100 ohm: 5 V and 50 mA", amps(2, 5), 100, 5, 0.05, true],
  ["-1 mA through 100 ohm", amps(-1e-3, 5), 100, -0.1, -1e-3, false],
  ["-2 A into the limit", amps(-2, 5), 100, -5, -0.05, true],
  ["60 V across 5 Mohm: 12 uA", volts(60, 1e-3), 5e6, 60, 12e-6, false],
  ["10 V across 1 ohm at 1 mA: 1 mV", volts(10, 1e-3), 1, 1e-3, 1e-3, true],
  ["1 nA into 100 Gohm with 20 V: 200 pA", amps(1e-9, 20), 1e11, 20, 2e-10, true],
  ["3 A through 10 mohm: 30 mV", amps(3, 2), 0.01, 0.03, 3, false],
  ["a sweep, at its larger end", sweep("voltage", -2, 1, 1), 100, -2, -0.02, false],
  ["exactly the largest readable resistance is at the limit", amps(1e-3, 5), 5000, 5, 1e-3, true],
];
for (const [name, ask, ohms, v, i, atLimit] of POINTS) {
  test(`operating point: ${name}`, () => {
    const point = operatingPoint(ask, ohms);
    near(point?.v, v);
    near(point?.i, i);
    assert.equal(point?.atLimit, atLimit);
  });
}

test("no operating point without a source, a limit or a resistance", () => {
  for (const ask of [amps(0, 5), amps(1e-3, 0), amps(null, null)]) assert.equal(operatingPoint(ask, 100), null);
  for (const ohms of [0, -5, NaN, Infinity]) assert.equal(operatingPoint(amps(1e-3, 5), ohms), null);
});

test("a hundred times the last source is pointed out, less is not", () => {
  near(sourceJump(amps(2, 5), amps(1e-3, 5)) ?? undefined, 2000);
  near(sourceJump(amps(0.1, 5), amps(1e-3, 5)) ?? undefined, 100);
  near(sourceJump(amps(-0.1, 5), amps(1e-3, 5)) ?? undefined, 100);
  assert.equal(sourceJump(amps(0.099, 5), amps(1e-3, 5)), null);
  assert.equal(sourceJump(amps(1e-3, 5), amps(0.1, 5)), null);
  assert.equal(sourceJump(volts(1, 5), amps(1e-3, 5)), null, "volts against amps");
  assert.equal(sourceJump(amps(1e-3, 5), amps(0, 5)), null);
});

test("what the model cannot give is found, and what it can is left alone", () => {
  const m2410 = envelopeOf({
    model: "2410",
    max_source_v: 1100,
    max_source_i: 1.05,
    max_power_w: 22,
    source_limits: [
      [21, 1.05],
      [1100, 0.021],
    ],
  })!;
  assert.deepEqual(beyondModel(amps(0.05, 200), m2410), { part: "limit", most: 21 });
  assert.deepEqual(beyondModel(volts(200, 0.05), m2410), { part: "limit", most: 0.021 });
  assert.deepEqual(beyondModel(amps(-2, 5), m2410), { part: "source", most: 1.05 });
  assert.deepEqual(beyondModel(volts(1200, 1e-3), m2410), { part: "source", most: 1100 });
  for (const allowed of [amps(1.05, 21), amps(0.021, 1100), volts(21, 1.05), volts(-1100, 0.021), amps(null, null)])
    assert.equal(beyondModel(allowed, m2410), null);
});

test("an open lead takes a current source to its limit, a voltage source to its level", () => {
  assert.equal(reachableVolts(amps(1e-6, 200)), 200);
  assert.equal(reachableVolts(volts(-60, 1e-3)), 60);
  assert.equal(reachableVolts(sweep("voltage", -40, 10, 1)), 40);
  assert.equal(reachableVolts(amps(null, null)), null);
});

test("the peak keeps its sign", () => {
  assert.equal(peakSource(sweep("voltage", 1, -2, 1)), -2);
  assert.equal(peakSource(reversal(-1e-4, 5)), 1e-4);
});

const VERDICTS: [string, Partial<Reading> & { v: number; i: number }, string][] = [
  ["an ordinary reading", { v: 0.1, i: 1e-3 }, "drawn"],
  ["105 pA known to 300 pA", { v: 20, i: 105e-12, uV: 0.01, uI: 300e-12 }, "current too small"],
  ["105 pA known to 0.1 pA", { v: 20, i: 105e-12, uV: 0.01, uI: 0.1e-12 }, "drawn"],
  ["half a nanoamp, uncertainty not sent", { v: 20, i: 0.5e-9 }, "current too small"],
  ["10 uV known to 300 uV", { v: 10e-6, i: 1e-3, uV: 300e-6, uI: 1e-7 }, "voltage too small"],
  ["a negative reading", { v: -0.1, i: -1e-3 }, "drawn"],
  ["volts and amps of opposite sign", { v: 0.1, i: -1e-3 }, "signs differ"],
  ["the overflow value", { v: 9.9e37, i: 1e-3 }, "no reading"],
  ["not a number", { v: NaN, i: 1e-3 }, "no reading"],
  ["at the limit", { v: 5, i: 1e-3, atLimit: true }, "at limit"],
];
for (const [name, reading, verdict] of VERDICTS) {
  test(`load line for ${name}: ${verdict}`, () =>
    assert.equal(loadLineVerdict({ atLimit: false, ...reading }), verdict));
}
