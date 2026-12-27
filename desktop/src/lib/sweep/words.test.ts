import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import type { SweepFit, SweepResultPayload } from "../../generated/events.ts";
import type { Leg } from "../../instrument/plane/ivGeometry.ts";
import type { Ask } from "../../instrument/plane/operating.ts";
import { readout } from "../readout.ts";
import { endWords, sweepFinding, unfinished, type SweepFinding } from "./words.ts";

/** The backend's figures for one line, as it sends them; null where it has none. */
const fit = (more: Partial<SweepFit>): SweepFit => ({
  n: 21, in_compliance: 0, not_a_number: 0, r: 100, u_r: 0.2, offset: 0, u_offset: 1e-6, r2: 0.99998, nonlinearity_pct: 0.04, nonlinearity_p: 0.6, curved: false, ...more,
});
const NONE = { r: null, u_r: null, offset: null, u_offset: null, r2: null, nonlinearity_pct: null, nonlinearity_p: null, curved: null };
const oneLeg = (line: SweepFit, sourced: "voltage" | "current" = "voltage"): SweepResultPayload => ({ sourced, forward: line, reverse: null, pooled: line, legs_agree: null, hysteresis_pct: null, hysteresis_at: null });
const up: Leg = { direction: "forward", voltages: [0, 1], currents: [0, 0.01], compliance: ["OK", "OK"] };
const back: Leg = { direction: "reverse", voltages: [1, 0], currents: [0.01, 0], compliance: ["OK", "OK"] };
const ask: Ask = { source: "voltage", drive: { kind: "sweep", start: 0, stop: 1 }, limit: 6e-3 };

const plain = (text: string | null): string | null => text && text.replace(/\u00a0/g, " ");
const said = (finding: SweepFinding) => ({ title: finding.title, note: plain(finding.note), values: finding.readings.map(({ reading }) => reading.value), remark: plain(finding.remark) });
const stat = (finding: SweepFinding, label: string) => {
  const found = finding.stats.find((s) => s.label === label);
  return found && [plain(found.value), plain(found.note ?? null)];
};

test("one line through every point", () => {
  const finding = sweepFinding(oneLeg(fit({})), [up], ask);
  assert.deepEqual(said(finding), { title: "Resistance", note: "straight line through 21 points", values: [100], remark: null });
  assert.equal(finding.readings[0]!.reading.u, 0.2);
  assert.deepEqual(stat(finding, "Non-linearity"), ["0.04 %", "not significant"]);
});

test("points at the limit are counted and said to be left out", () => {
  const finding = sweepFinding(oneLeg(fit({ n: 17, in_compliance: 4 })), [up], ask);
  assert.equal(plain(finding.note), "straight line through 17 of 21 points");
  assert.deepEqual(stat(finding, "At the limit"), ["4 of 21", "left out"]);
});

test("a curved sweep's number is called an average, and why", () => {
  const { title, remark } = said(sweepFinding(oneLeg(fit({ nonlinearity_pct: 9.13, nonlinearity_p: 1e-12, curved: true })), [up], ask));
  assert.equal(title, "Average resistance");
  assert.match(remark!, /curve away/);
});

test("legs that differ give two numbers and no single one", () => {
  const result: SweepResultPayload = { sourced: "voltage", forward: fit({ r: 100 }), reverse: fit({ r: 104 }), pooled: null, legs_agree: false, hysteresis_pct: 3.85, hysteresis_at: 1 };
  const finding = sweepFinding(result, [up, back], ask);
  assert.deepEqual(finding.readings.map(({ label, reading }) => [label, reading.value]), [["Up", 100], ["Back", 104]]);
  assert.match(plain(finding.remark)!, /most at 1.00 V: there is no single resistance/);
  assert.deepEqual(stat(finding, "Up against back"), ["3.9 %", null]);
  assert.equal(finding.fits.length, 2);
});

test("two points a leg: not said to differ, but that nobody can tell", () => {
  const two = { n: 2, u_r: null, nonlinearity_pct: null, curved: null };
  const result: SweepResultPayload = { sourced: "voltage", forward: fit({ ...two, r: 100 }), reverse: fit({ ...two, r: 101 }), pooled: null, legs_agree: false, hysteresis_pct: 1, hysteresis_at: 1 };
  assert.match(sweepFinding(result, [up, back], ask).remark!, /Too few points/);
});

test("a line through two points comes without an uncertainty and says so", () => {
  const finding = sweepFinding(oneLeg(fit({ n: 2, u_r: null, nonlinearity_pct: null, nonlinearity_p: null, curved: null, r2: 1 })), [up], ask);
  assert.equal(finding.readings[0]!.reading.u, null);
  assert.match(finding.remark!, /Two points/);
  assert.deepEqual(stat(finding, "Non-linearity"), ["\u2013", "needs 5 points"]);
});

test("an open lead under a voltage gives no number", () => {
  // A slope of 3 +- 5 pA/V: 1/slope is 330 Gohm and means nothing.
  const finding = sweepFinding(oneLeg(fit({ r: 3.3e11, u_r: 5.5e11, r2: 0.02 })), [up], ask);
  assert.deepEqual(finding.readings[0]!.reading, { value: null });
  assert.match(finding.remark!, /does not follow the voltage.*open lead/);
  assert.deepEqual(finding.fits, []);
});

test("a short under a current keeps its number, which is a bound", () => {
  const finding = sweepFinding(oneLeg(fit({ r: 2e-4, u_r: 3e-4 }), "current"), [up], { ...ask, source: "current" });
  assert.equal(finding.readings[0]!.reading.value, 2e-4);
  assert.match(finding.remark!, /short/);
});

test("every point at the limit: which limit, and what that means for each source", () => {
  const all = fit({ n: 0, in_compliance: 21, ...NONE });
  assert.equal(plain(sweepFinding(oneLeg(all), [up], ask).remark), "Every point is at the 6 mA limit: a short, or a limit too low for this sample.");
  const driven: Ask = { source: "current", drive: { kind: "sweep", start: 0, stop: 1e-3 }, limit: 2 };
  assert.match(plain(sweepFinding(oneLeg(all, "current"), [up], driven).remark)!, /2 V limit: an open lead/);
});

test("one point left of the limit makes no line", () => {
  const finding = sweepFinding(oneLeg(fit({ n: 1, in_compliance: 20, ...NONE })), [up], ask);
  assert.match(plain(finding.remark)!, /^Too few of the 21 points are left for a line: 20 at the 6 mA limit\. A short/);
});

test("a point the instrument held for a reason of its own is not put down to the limit that was set", () => {
  // The backend leaves every flagged point out under one count; the points say
  // which flag it was.
  const flagged: Leg = { direction: "forward", voltages: [0, 0.2, 0.4, 0.6, 0.8, 1], currents: [0, 1, 2, 3, 3, 3].map((mA) => mA / 1e3), compliance: ["OK", "OK", "OK", "COMP", "RANGE_COMP", "RANGE_COMP"] };
  const some = sweepFinding(oneLeg(fit({ n: 3, in_compliance: 3 })), [flagged], ask);
  assert.deepEqual(stat(some, "At the limit"), ["1 of 6", "left out"]);
  assert.deepEqual(some.stats.filter((s) => /2 of 6/.test(plain(s.value)!)).length, 1, "and the other two under their own name");

  const all: Leg = { ...flagged, compliance: flagged.voltages.map(() => "RANGE_COMP") };
  const none = sweepFinding(oneLeg(fit({ n: 0, in_compliance: 6, ...NONE })), [all], ask);
  assert.doesNotMatch(none.remark!, /6.mA limit|a short/);
});

test("readings past the range are not points at the limit", () => {
  assert.match(sweepFinding(oneLeg(fit({ n: 0, not_a_number: 21, ...NONE })), [up], ask).remark!, /past the measurement range/);
});

test("the line drawn is the backend's, in volts over amps for either source", () => {
  // i = 10 uA + v / 100: at no current the voltage is -1 mV.
  const [line] = sweepFinding(oneLeg(fit({ r: 100, offset: 1e-5 })), [up], ask).fits;
  assert.ok(Math.abs(line!.offsetV + 1e-3) < 1e-15);
  const [driven] = sweepFinding(oneLeg(fit({ r: 100, offset: 2e-3 }), "current"), [up], ask).fits;
  assert.equal(driven!.offsetV, 2e-3);
});

test("what rounding leaves of a sweep without noise is neither an uncertainty nor an offset", () => {
  const finding = sweepFinding(oneLeg(fit({ r: 100, u_r: 2e-15, offset: 1.7e-18, u_offset: 6e-19 })), [up], ask);
  assert.equal(readout(finding.readings[0]!.reading, "Ω").uncertainty, null);
  assert.equal(stat(finding, "Current at zero"), undefined);
  // 20 uA beside 10 mA is one.
  assert.deepEqual(stat(sweepFinding(oneLeg(fit({ offset: 2e-5, u_offset: 1e-6 })), [up], ask), "Current at zero"), ["20.0 µA", "± 1.0 µA"]);
  assert.equal(stat(sweepFinding(oneLeg(fit({ offset: -1.5e-7, u_offset: 3.2e-5 })), [up], ask), "Current at zero"), undefined, "less than its own scatter");
});

test("points without a result are still a sweep to look at", () => {
  const held = unfinished([up, { ...back, compliance: ["COMP", "OK"] }]);
  assert.deepEqual(stat(held, "At the limit"), ["1 of 4", "left out"]);
  const { title, note, values, remark } = said(held);
  assert.deepEqual([title, note, values], ["Resistance", "4 points", [null]]);
  assert.match(remark!, /no result/);
});

test("a stopped sweep is not called done", () => {
  assert.equal(plain(endWords({ reason: "user_stop", durationS: 12, samples: 41 })), "41 points. Stopped after 12 s.");
  assert.match(endWords({ reason: "sweep_error", durationS: 3, samples: 0 }), /sweep error/);
});

// Samples that do not behave, with the figures the backend works out for them
// (gallery/sweep/make_results.py).
const CASES = JSON.parse(readFileSync(new URL("../../../gallery/sweep/results.json", import.meta.url), "utf8")) as Record<string, { ask: Ask; legs: Leg[]; result: SweepResultPayload }>;
const found = (name: string): SweepFinding => sweepFinding(CASES[name]!.result, CASES[name]!.legs, CASES[name]!.ask);

test("a sample that switches is said to curve, not to be a short", () => {
  // Driven past its breakdown its line is -15 +- 13 ohm: no more than its
  // scatter, but the scatter is the curve.
  const { title, remark } = said(found("fold-back"));
  assert.equal(title, "Average resistance");
  assert.match(remark!, /curve/);
  assert.doesNotMatch(remark!, /short/);
});

test("a curve that no line describes is not called an open lead", () => {
  // Even in the voltage, like a rectifier bridge: the line through it is flat.
  const bridge = fit({ r: 9e5, u_r: 8e5, r2: 0.01, nonlinearity_pct: 60, nonlinearity_p: 1e-9, curved: true });
  const { values, remark } = said(sweepFinding(oneLeg(bridge), [up], ask));
  assert.deepEqual(values, [null]);
  assert.match(remark!, /curve/);
  assert.doesNotMatch(remark!, /open/);
});

test("where there is no resistance there are no percentages of the noise either", () => {
  assert.deepEqual(found("open").stats, []);
  assert.deepEqual(found("open-driven").stats.map((s) => s.label), ["At the limit"]);
});

test("each sample that does not behave gets its own reason", () => {
  const reasons: Record<string, RegExp> = {
    open: /does not follow the voltage/,
    "open-driven": /Every point is at the 2 V limit: an open lead/,
    short: /40 at the 6 mA limit\. A short/,
    "short-driven": /a short, or too little current/,
    "two-points": /Two points/,
    "legs-differ": /no single resistance/,
    contact: /curve away/,
  };
  for (const [name, reason] of Object.entries(reasons)) assert.match(said(found(name)).remark ?? "", reason, name);
  assert.equal(said(found("ohmic")).remark, null);
});
