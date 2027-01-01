import { test } from "node:test";
import assert from "node:assert/strict";
import type { Check, KnownResistor, RangeResult, SinceLast } from "../generated/self_test";
import { dueText, lineWords, nameFor, nextWords, noticesText, oneWayOnly, ORDINARY, planWords, readsText, resistorFrom, resistorOf, scaleText, sinceText, withOhms } from "./selfTest.ts";

const range = (full_scale: number, quantity: "A" | "V", over: Partial<RangeResult> = {}): RangeResult => ({ full_scale, quantity, tested: true, notices: 0.0042, tried_to: 0.9 * full_scale, plus: null, minus: null, zero: null, said: "", ...over });
const line = (over: Partial<Check>): Check => ({ date: "2027-01-08T10:00:00-05:00", user: "Ada", sample: "", test: "Self-test", inputs: "", departures: "", headline: "", value: null, unit: "", uncertainty: null, verdict: null, valid: true, reason: "", file: "", ...over });

test("a range is called as the instrument calls it", () => {
  assert.deepEqual([range(1e-5, "A"), range(1, "A"), range(0.2, "V"), range(20, "V"), range(1000, "V"), range(0.02, "A")].map(scaleText), ["10 µA", "1 A", "200 mV", "20 V", "1 kV", "20 mA"]);
});

test("what a resistor reaches is said before the start, and what it does not", () => {
  const ranges = [range(1e-5, "A"), range(1e-4, "A"), range(1, "A", { tested: false, notices: null }), range(0.2, "V"), range(60, "V", { tested: false, notices: null })];
  assert.deepEqual(planWords({ model: "2420", ranges, seconds: 23, takes_watts: 0.01 }), { tests: "Tests 10 µA to 100 µA and 200 mV, both ways, in about 30 s.", not: "Not tested with it: 1 A, 60 V.", most: "At most 12\u00a0V." });
  const half = [range(0.2, "V"), range(2, "V"), range(20, "V", { tried_to: 10 })];
  assert.match(planWords({ model: "2420", ranges: half, seconds: 23, takes_watts: 8.1 }).tests, /^Tests 200 mV to 2 V, 20 V up to 10 V, both ways/);
  assert.equal(planWords({ model: "2420", ranges: half, seconds: 23, takes_watts: 8.1 }).most, "At most 12\u00a0V. The resistor takes up to 8.1 W for a few seconds: be sure that it is the right one.");
  assert.equal(planWords({ model: "2420", ranges: [range(1, "A", { tested: false })], seconds: 1, takes_watts: 0 }).tests, "This resistor reaches none of the ranges.");
  assert.equal(noticesText(ranges[0]!), "0.42 %");
});

const known = (name: string, ohms: number): KnownResistor => ({ name, ohms, watts: 0.5, four_leads: false, date: "2026-01-08T10:00:00-05:00" });

test("the same resistor as last time, and what a second one says of a change", () => {
  const since = (over: Partial<SinceLast>) => sinceText({ resistor: "10k-A", since_last: { change: -0.021, within: 0.0022, notable: true, date: "2026-01-08T10:00:00-05:00", calibrated_since: false, other: null, ...over } })!;
  assert.match(since({ change: 0.0001, notable: false }).says, /^10k-A reads as it did on .*, to within 0\.22 %\.$/);
  assert.equal(since({ change: 0.0001, notable: false }).why, null);
  assert.match(since({}).says, /^10k-A reads 2\.1 % less than on /);
  assert.match(since({}).why!, /A second one .* can tell/);
  assert.match(since({ other: { name: "10R-A", changed: "as_much" } }).why!, /^10R-A has changed alike, .* the instrument/);
  assert.match(since({ other: { name: "10R-A", changed: "not" } }).why!, /^10R-A has not changed, .* 10k-A/);
  assert.match(since({ calibrated_since: true, other: { name: "10R-A", changed: "as_much" } }).why!, /calibrated since/);
  assert.equal(sinceText({ resistor: "10k-A", since_last: null }), null);
});

test("the next resistor is named with what it would add", () => {
  const some = [range(0.1, "A"), range(1, "A")];
  assert.equal(nextWords({ ohms: 10, watts: 50, ranges: some }), "Still not tested: 100 mA and 1 A. A 10 Ω, 50 W resistor on all four leads reaches them.");
  assert.equal(nextWords({ ohms: 10_000, watts: 0.5, ranges: [range(1e-6, "A")] }), "Still not tested: 1 µA. A 10 kΩ, ½ W resistor reaches it.");
  assert.match(nextWords({ ohms: 10, watts: 50, ranges: [range(1, "A", { said: "above 500 mA" })] }), /^Still not tested: 1 A above 500 mA\. /);
  // What it bears is for the person to enter: the one that is on may be a small one.
  const ten = { ohms: 10, watts: 50, ranges: some };
  assert.deepEqual(resistorOf(ten, []), { ohms: 10, watts: null, name: "", four: true });
  const small = known("10R-A", 10);
  assert.equal(resistorOf(ten, [small]).watts, null);
  assert.deepEqual(resistorOf(ten, [small, { ...small, name: "10R-B", watts: 50, four_leads: true }]), { ohms: 10, watts: 50, name: "10R-B", four: true });
});

test("a name is short, and nobody else's", () => {
  assert.deepEqual([10, 680, 4700, 10_000, 1e6].map((ohms) => nameFor(ohms, [])), ["10R-A", "680R-A", "4.7k-A", "10k-A", "1M-A"]);
  assert.equal(nameFor(10_000, [known("10k-A", 10_000), known("10k-B", 10_000)]), "10k-C");
});

test("another value keeps neither the name of a resistor that is known nor its power", () => {
  const mine = { ohms: 10_000, watts: 0.5, name: "10k-A", four: false };
  assert.equal(withOhms(mine, 100, [known("10k-A", 10_000)]).name, "");
  assert.equal(withOhms(mine, 10_000, [known("10k-A", 10_000)]).name, "10k-A");
  assert.equal(withOhms(mine, 10_010, [known("10k-A", 10_000)]).name, "10k-A");
  assert.equal(withOhms(mine, 100, []).name, "10k-A");
  const big = { ohms: 10, watts: 50, name: "", four: true };
  assert.deepEqual([10.1, 12, 47, 100, 1000, null].map((ohms) => withOhms(big, ohms, []).watts), [50, null, null, null, 0.5, null]);
  const quarter = { ...known("10k-A", 10_000), watts: 0.25 };
  assert.equal(resistorOf({ ohms: 10_000, watts: 0.5, ranges: [] }, [quarter]).name, "10k-A");
});

test("turning the resistor round is asked for when one direction alone is wrong", () => {
  assert.equal(oneWayOnly([range(1, "A", { plus: "pass", minus: "fail" })]), true);
  assert.equal(oneWayOnly([range(1, "A", { plus: "fail", minus: "fail" })]), false);
  assert.equal(oneWayOnly([range(1, "A", { plus: "pass", minus: "pass" })]), false);
});

test("every kind of line in the log has its words", () => {
  assert.deepEqual(lineWords(line({ sample: "10k-A", verdict: "pass", reason: "The ranges that were tested agree with each other, both ways: 1 mA to 1 A." })), { what: "Self-test", says: "10k-A, passed: 1 mA to 1 A." });
  assert.equal(lineWords(line({ sample: "10k-A", verdict: "fail", reason: "Currents are wrong.", departures: "10k-A reads 1 % more than on 2026-01-08" })).says, "10k-A: Currents are wrong. 10k-A reads 1 % more than on 2026-01-08.");
  assert.equal(lineWords(line({ test: "Calibration", reason: "2009-01-21" })).what, "Calibrated");
  assert.match(lineWords(line({ test: "Calibration", reason: "2009-01-21" })).says, /21/);
  assert.deepEqual(lineWords(line({ test: "Note", reason: "Back from repair" })), { what: "Note", says: "Back from repair" });
  assert.deepEqual(lineWords(line({ test: "standard_resistor_check v1", sample: "R-17", verdict: "pass" })), { what: "Resistor check", says: "R-17, Passed" });
  assert.deepEqual(lineWords(line({ test: "standard_resistor_check v1", sample: "R-17", valid: false, reason: "stopped" })), { what: "Resistor check", says: "R-17, No result, stopped" });
});

test("the reminder says since when", () => {
  assert.match(dueText({ last_self_test: line({}) }), /^The last one was on /);
});

test("the resistor of last time is kept, and nonsense is not", () => {
  assert.deepEqual(resistorFrom('{"ohms":1000,"watts":0.25,"name":"x"}'), { ohms: 1000, watts: 0.25, name: "x", four: false });
  // Another one may be on since, and a small one of few ohms could burn.
  assert.deepEqual(resistorFrom('{"ohms":10,"watts":50,"name":"10R-A"}'), { ohms: 10, watts: null, name: "10R-A", four: false });
  assert.equal(resistorFrom('{"ohms":680,"watts":0.25,"name":"x","four":true}').four, true);
  assert.equal(resistorFrom(null), ORDINARY);
  assert.equal(resistorFrom('{"ohms":"many"}'), ORDINARY);
});

test("what the resistor reads stands beside what was entered", () => {
  assert.equal(readsText({ ohms: 1250.4, ohms_entered: 1000 }), "The resistor reads 1.250 kΩ; 1.000 kΩ was entered.");
  assert.equal(readsText({ ohms: null, ohms_entered: 1000 }), "");
});
