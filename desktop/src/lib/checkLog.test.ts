import { test } from "node:test";
import assert from "node:assert/strict";
import type { InstrumentLog } from "../generated/tests";
import { lastCheck, logOf, placeChecks, resistorChecks } from "./checkLog.ts";

const check = (over: Partial<InstrumentLog["checks"][number]> = {}): InstrumentLog["checks"][number] => ({
  date: "2026-12-27T14:05:00-05:00", user: "Ada", sample: "R-17", test: "standard_resistor_check v1", inputs: "", departures: "", headline: "Deviation from nominal",
  value: 0.01, unit: "%", uncertainty: 0.06, verdict: "pass", valid: true, reason: "", file: "a.csv", ...over,
});
const LOGS: InstrumentLog[] = [
  { model: "MODEL 2400", serial: "77", checks: [check()] },
  { model: "MODEL 2420", serial: "77", checks: [check({ verdict: "pass" }), check({ verdict: "fail" })] },
];

test("a log is the instrument's whose model and serial number it has, whatever its firmware", () => {
  assert.equal(logOf(LOGS, "KEITHLEY INSTRUMENTS INC.,MODEL 2420,77,C30 Mar 17 2006")?.model, "MODEL 2420");
  assert.equal(logOf(LOGS, "KEITHLEY INSTRUMENTS INC.,MODEL 2420,78,C30"), null);
});

test("the last check is said, and nothing of an instrument that had none", () => {
  assert.equal(lastCheck(LOGS, "K,MODEL 2420,77,x")?.how, "failed");
  assert.equal(lastCheck([{ ...LOGS[0]!, checks: [check({ verdict: null, value: null })] }], "K,MODEL 2400,77,x")?.how, "no result");
  assert.equal(lastCheck(LOGS, "K,MODEL 2450,1,x"), null);
});

test("zero is in the middle, above it reads high, and every bar is on the chart", () => {
  const { placed, reach } = placeChecks([check({ value: 0, uncertainty: 1 }), check({ value: 2, uncertainty: 1 }), check({ value: null, uncertainty: null })], 90, 100);
  assert.deepEqual(placed.map(({ x }) => x), [15, 45, 75]);
  assert.equal(placed[0]!.y, 50);
  assert.ok(placed[1]!.y! < 50 && placed[1]!.high > 0);
  assert.equal(placed[2]!.y, null);
  assert.ok(reach > 3);
});

test("a note and a day of calibration are no checks, and a self-test has a value of another kind", () => {
  const checks = [check(), check({ test: "Self-test", verdict: "fail", reason: "Negative currents are wrong.", unit: "Ω", value: 1000 }), check({ test: "Calibration", verdict: null, reason: "2027-01-04" }), check({ test: "Note", verdict: null, reason: "moved" })];
  assert.equal(lastCheck([{ ...LOGS[0]!, checks }], "K,MODEL 2400,77,x")?.how, "self-test failed");
  assert.equal(resistorChecks(checks).length, 1);
  assert.equal(lastCheck([{ ...LOGS[0]!, checks: checks.slice(2) }], "K,MODEL 2400,77,x"), null);
});
