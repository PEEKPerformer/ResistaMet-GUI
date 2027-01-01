import { test } from "node:test";
import assert from "node:assert/strict";
import type { Check, RangeResult } from "../generated/self_test";
import { dueText, lineWords, noticesText, oneWayOnly, ORDINARY, planWords, readsText, resistorFrom, scaleText, sinceText } from "./selfTest.ts";

const range = (full_scale: number, quantity: "A" | "V", over: Partial<RangeResult> = {}): RangeResult => ({ full_scale, quantity, tested: true, notices: 0.0042, plus: null, minus: null, zero: null, said: "", ...over });
const line = (over: Partial<Check>): Check => ({ date: "2027-01-08T10:00:00-05:00", user: "Ada", sample: "", test: "Self-test", inputs: "", departures: "", headline: "", value: null, unit: "", uncertainty: null, verdict: null, valid: true, reason: "", file: "", ...over });

test("a range is called as the instrument calls it", () => {
  assert.deepEqual([range(1e-5, "A"), range(1, "A"), range(0.2, "V"), range(20, "V"), range(1000, "V"), range(0.02, "A")].map(scaleText), ["10 µA", "1 A", "200 mV", "20 V", "1 kV", "20 mA"]);
});

test("what a resistor reaches is said before the start, and what it does not", () => {
  const ranges = [range(1e-5, "A"), range(1e-4, "A"), range(1, "A", { tested: false, notices: null }), range(0.2, "V"), range(60, "V", { tested: false, notices: null })];
  assert.deepEqual(planWords({ model: "2420", ranges, seconds: 23 }), { tests: "Tests 10 µA to 100 µA and 200 mV, both ways, in about 30 s.", not: "Not tested with it: 1 A, 60 V." });
  assert.equal(planWords({ model: "2420", ranges: [range(1, "A", { tested: false })], seconds: 1 }).tests, "This resistor reaches none of the ranges.");
  assert.equal(noticesText(ranges[0]!), "0.42 %");
});

test("the same resistor as last time is worth a word when it reads otherwise", () => {
  const since = (change: number, notable: boolean) => sinceText({ resistor: "1k", since_last: { change, notable, date: "2026-01-08T10:00:00-05:00" } });
  assert.match(since(0.0001, false)!, /^1k reads as it did on /);
  assert.match(since(-0.021, true)!, /^1k reads 2\.1 % less than on .*It has changed, or the whole instrument has\.$/);
  assert.equal(sinceText({ resistor: "1k", since_last: null }), null);
});

test("turning the resistor round is asked for when one direction alone is wrong", () => {
  assert.equal(oneWayOnly([range(1, "A", { plus: "pass", minus: "fail" })]), true);
  assert.equal(oneWayOnly([range(1, "A", { plus: "fail", minus: "fail" })]), false);
  assert.equal(oneWayOnly([range(1, "A", { plus: "pass", minus: "pass" })]), false);
});

test("every kind of line in the log has its words", () => {
  assert.deepEqual(lineWords(line({ reason: "All right." })), { what: "Self-test", says: "All right." });
  assert.equal(lineWords(line({ test: "Calibration", reason: "2009-01-21" })).what, "Calibrated");
  assert.match(lineWords(line({ test: "Calibration", reason: "2009-01-21" })).says, /21/);
  assert.deepEqual(lineWords(line({ test: "Note", reason: "Back from repair" })), { what: "Note", says: "Back from repair" });
  assert.deepEqual(lineWords(line({ test: "standard_resistor_check v1", sample: "R-17", verdict: "pass" })), { what: "Resistor check", says: "R-17, Passed" });
  assert.deepEqual(lineWords(line({ test: "standard_resistor_check v1", sample: "R-17", valid: false, reason: "stopped" })), { what: "Resistor check", says: "R-17, No result, stopped" });
});

test("the reminder says since when", () => {
  assert.match(dueText({ last_calibrated: "2009-01-21", last_self_test: null }), /last calibrated on .*2009/);
  assert.match(dueText({ last_calibrated: "2009-01-21", last_self_test: line({}) }), /^The last self-test was on /);
  assert.equal(dueText({ last_calibrated: null, last_self_test: null }), "No self-test and no calibration are in its log.");
});

test("the resistor of last time is kept, and nonsense is not", () => {
  assert.deepEqual(resistorFrom('{"ohms":680,"watts":0.25,"name":"x"}'), { ohms: 680, watts: 0.25, name: "x", four: false });
  assert.equal(resistorFrom('{"ohms":680,"watts":0.25,"name":"x","four":true}').four, true);
  assert.equal(resistorFrom(null), ORDINARY);
  assert.equal(resistorFrom('{"ohms":"many"}'), ORDINARY);
});

test("what the resistor reads stands beside what was entered", () => {
  assert.equal(readsText({ ohms: 1250.4, ohms_entered: 1000 }), "The resistor reads 1.250 kΩ; 1.000 kΩ was entered.");
  assert.equal(readsText({ ohms: null, ohms_entered: 1000 }), "");
});
