import { test } from "node:test";
import assert from "node:assert/strict";
import { readout } from "../readout.ts";
import { basisOf, departuresIn, readingOfRun, statsOf } from "./stats.ts";
import { entry, figure, spotEntry } from "./entry.fixture.ts";

const said = (...args: Parameters<typeof statsOf>) => statsOf(...args).map(({ label, value, note }) => [label, value, note].filter((one) => one !== undefined).join(" | "));

test("a timed run has its spread, its drift and how many readings", () => {
  const r = { n: 1260, mean: 102.539, sd: 0.081, rsd_pct: 0.079, min: 102.322, max: 102.715, drift: 0.02, u_drift: 0.004, u_inst_per_reading: 0.062 };
  assert.deepEqual(said(entry(), { result: { R: r } }), ["SD | 81 mΩ | 0.079 %", "Min | 102.322 Ω", "Max | 102.715 Ω", "Drift | +20.0 mΩ | ± 4.0", "Readings | 1\u202f260"]);
});

test("a source run gives the resistance beside what it measured", () => {
  const run = entry({ mode: "source_v", figure: figure({ name: "Current", unit: "A", quantity: "i" }) });
  const stats = said(run, { result: { I: { n: 9, sd: 1e-7 }, R: { mean: 4.83e6, u_inst_per_reading: 1e4 } } });
  assert.equal(stats.at(-1), "Resistance | 4.830 MΩ | ± 0.010");
});

test("a van der Pauw run puts the difference beside the standard's limit", () => {
  const result = { homogeneity: { asymmetry_pct: 1.4, threshold_pct: 10 }, rho: null };
  assert.deepEqual(said(entry({ mode: "vdp" }), { result }), ["A against B | 1.4 % | F76 limit 10 %"]);
});

test("a one-way sweep says nothing of a way back", () => {
  const result = { n: 21, nonlinearity: { pct_of_span: 0.1 }, intercept: { unit: "A", value: 2e-6, standard_error: 1e-6 } };
  assert.deepEqual(said(entry({ mode: "sweep" }), { result }), ["Non-linearity | 0.10 %", "Current at zero | 2.0 µA | ± 1.0", "Points | 21"]);
  assert.ok(said(entry({ mode: "sweep" }), { result: { ...result, hysteresis: { pct_of_span: 1.2 } } }).includes("Up against back | 1.2 %"));
});

test("a file that could not be summarised has no figures, and none are made up", () => {
  assert.deepEqual(said(entry({ figure: null }), null), []);
  assert.deepEqual(said(entry(), { metadata: {} }), []);
});

test("until the file has been read its figures keep their places", () => {
  const waiting = said(entry(), null);
  assert.deepEqual(waiting, ["SD | –", "Min | –", "Max | –", "Drift | –", "Readings | 1\u202f260"]);
});

test("the number says what it is of", () => {
  assert.equal(basisOf(entry()), "mean of 1\u202f260 readings, ± instrument accuracy, k = 1");
  assert.equal(basisOf(entry({ figure: figure({ n: 1, u: null, u_is: "" }) })), "mean of 1 reading");
  assert.equal(basisOf(entry({ figure: figure({ n: 3, u: null, u_is: "" }), spots: [spotEntry(1), spotEntry(2), spotEntry(3)] })), "mean of 3 spots");
  // One spot that counts: the number is its own, and so are its readings.
  assert.equal(basisOf(entry({ figure: figure({ n: 20, u: null, u_is: "" }), spots: [spotEntry(1), spotEntry(2, {}, false)] })), "mean of 20 readings");
  assert.match(basisOf(entry({ figure: figure({ worked_out: true }) })), /worked out now from the rows/);
  assert.equal(basisOf(entry({ figure: null })), "");
});

test("a run that was at its limit throughout gives the bound its own screen gave", () => {
  const run = entry({ figure: figure({ value: null, u: null, n: 0 }) });
  const summary = (kinds: Record<string, number>, rows = 8) => ({ rows, columns: { R_ohm: { last: 5000 } }, compliance: { rows: 8, kinds }, result: { R: { n: 0 } } });
  const shown = (...args: Parameters<typeof readingOfRun>) => readout(readingOfRun(...args), "Ω").text;
  assert.equal(shown(run, summary({ V_COMP: 8 })), "≥ 5.00 kΩ");
  assert.deepEqual(said(run, summary({ V_COMP: 8 })).at(-1), "Readings | 0 of 8");
  // Not every row was held, or not by a limit: nothing bounds the sample.
  assert.equal(shown(run, summary({ V_COMP: 8 }, 9)), "no reading");
  assert.equal(shown(run, summary({ V_COMP: 7, NO_STATUS: 1 })), "no reading");
  assert.equal(shown(run, null), "no reading");
  assert.equal(shown(entry(), summary({ V_COMP: 3 })), "102.539 ± 0.062 Ω");
});

test("what a run did otherwise than its test is said in the screen's words, not the file's", () => {
  const header = { "test.id": "resistance_over_time", "test.departures.filter_type.test": "repeat", "test.departures.filter_type.used": "moving", "test.departures.res_test_current.test": 0.001, "test.departures.res_test_current.used": 0.0001 };
  assert.deepEqual(departuresIn("resistance", header), ["Filter type Moving, not Repeat", "Current 100 µA, not 1 mA"]);
  assert.deepEqual(departuresIn("resistance", { "test.departures": "none" }), []);
});
