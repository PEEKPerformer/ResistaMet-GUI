import { test } from "node:test";
import assert from "node:assert/strict";
import type { SpotPreflight } from "../../generated/maps";
import { askedOfSpot, cautions, correctionWords, differsWords, uncertaintyWords } from "./correctionWords.ts";
import type { SampleSize } from "./sampleSize.ts";

// Answers of POST /spots/preflight, cut down to what is read here.
type Facts = Pick<SpotPreflight, "correction" | "factor_rows" | "centre_error" | "edge_warn_pct">;
const K: Facts = { correction: { method: "legacy", factor: 4.532, k_factor: 4.532, alpha: 1, rho_from: "none" }, factor_rows: 4.532, centre_error: -8e-5, edge_warn_pct: 1 };
const F84: Facts = {
  correction: { method: "f84", f84_inputs: ["size"], factor: 4.516424, thickness_ratio: 4.92e-4, thickness_term: 1, rho_from: "thickness" },
  factor_rows: 4.516424,
  centre_error: 4.6e-5,
  edge_warn_pct: 1,
};
const ENDLESS: SampleSize = { shape: "endless" };
const WAFER: SampleSize = { shape: "circle", diameter: 50 };
const ODD: SampleSize = { shape: "rectangle", length: 25, width: 12 };

test("the line says the factor, what chose it, and what is missing", () => {
  assert.deepEqual(correctionWords(K, ENDLESS), { method: "K", formula: "Rs = 4.532 × V/I", because: "for an infinite sheet", rho: "ρ needs the thickness" });
  assert.deepEqual(correctionWords(F84, WAFER), { method: "F84", formula: "Rs = 4.516 × V/I", because: "for Ø 50 mm, t/s 0.00049", rho: "ρ = Rs × t" });
});

test("a thick sample shows both factors, and the temperature is said of ρ only", () => {
  // 4.517 (F84 Table 3 at s/D = 0.02) × 0.921 (Table 4 at w/S = 1).
  const thick: Facts = { ...F84, correction: { ...F84.correction, f84_inputs: ["size", "temperature"], factor: 4.16, thickness_term: 0.921, thickness_ratio: 1, temperature_c: 25, dopant_type: "p" }, factor_rows: 4.517 };
  const words = correctionWords(thick, WAFER);
  assert.equal(words.because, "for Ø 50 mm, for the temperature entered, F2 4.517 × F(t/s) 0.9210, t/s 1.0");
  assert.equal(words.rho, "ρ = Rs × t, from 25.0 °C to 23 °C for p-type Si");
  assert.doesNotMatch(words.formula, /23/);
});

test("a silicon temperature F84 has no coefficients for leaves Rs and takes ρ", () => {
  const hot = correctionWords({ ...F84, correction: { ...F84.correction, f84_inputs: ["size", "temperature"], rho_from: "outside_f84" } }, WAFER);
  assert.equal(hot.formula, "Rs = 4.516 × V/I");
  assert.match(hot.rho, /^no ρ: .*18 to 28 °C/);
});

test("a thick sample on K is told what to expect and what would mend it", () => {
  const thick: Facts = { ...K, correction: { ...K.correction, thickness_ratio: 1, thickness_error: 0.0853, rho_from: "thickness" } };
  assert.deepEqual(cautions(thick, ENDLESS), [{ title: "Rs and ρ read about 8.5 % high", text: "t/s is 1.0, and K has no thickness term. F84 has one: enter the film’s size." }]);
  assert.deepEqual(cautions(K, ENDLESS), []);
});

test("a rectangle without a factor says so, and what it costs", () => {
  const odd: Facts = { ...K, centre_error: 0.0532 };
  assert.match(correctionWords(odd, ODD).because, /there is no factor for 25 × 12 mm/);
  assert.equal(cautions(odd, ODD)[0]?.title, "Rs reads 5.3 % high at the center");
  assert.equal(cautions({ ...odd, centre_error: -0.02 }, ODD)[0]?.title, "Rs reads 2.0 % low at the center");
  // Under the operator's own threshold nothing is said.
  assert.deepEqual(cautions({ ...odd, edge_warn_pct: 10 }, ODD), []);
});

test("no Rs is not written as a factor", () => {
  const none: Facts = { ...F84, correction: { ...F84.correction, factor: null }, factor_rows: null };
  assert.equal(correctionWords(none, { shape: "circle", diameter: 2 }).formula, "No Rs: the probe does not fit on this size");
});

test("what differs between the spots has the screen's names", () => {
  assert.equal(differsWords(["thickness_um", "k_factor"]), "The spots were not all measured with the same thickness, K.");
  assert.equal(differsWords([]), null);
});

test("what a run was asked for", () => {
  const settings = { fpp_current: 1e-4, fpp_voltage_compliance: 5, fpp_samples: 20, sampling_rate: 10, fpp_delta_mode: true };
  assert.deepEqual(askedOfSpot(settings, null), ["100.0 µA", "limit 5.00 V", "+I and −I", "20 readings", "10 Hz"]);
  assert.equal(askedOfSpot({ ...settings, fpp_samples: 0 }, 0.02)[0], "20.00 mA, found");
  assert.ok(askedOfSpot({ ...settings, fpp_samples: 0 }, null).includes("until stopped"));
});

test("what is in the ± of a film is said once, or why it has none", () => {
  const without = "Not in it: probe spacing, thickness, position.";
  assert.equal(uncertaintyWords(5, 14), `±: spread of the spots and instrument, k = 1. ${without}`);
  assert.equal(uncertaintyWords(1, 14), `±: scatter and instrument, k = 1. ${without}`);
  assert.equal(uncertaintyWords(5, null), "No ±: a spot has no instrument uncertainty in its file.");
  assert.equal(uncertaintyWords(0, null), null);
});
