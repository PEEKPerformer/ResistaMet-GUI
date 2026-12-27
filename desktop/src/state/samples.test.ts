import { test } from "node:test";
import assert from "node:assert/strict";
import { applySample, getLatest, getSeries, resetSamples } from "./samples.ts";
import type { Event } from "../generated/events.ts";

function sample(i: number): Event<"sample"> {
  return {
    type: "sample", seq: i + 1, t: 0, run_id: "run-1", v: 1,
    payload: { elapsed_s: i * 0.01, t_unix: 0, compliance: "OK", values: { resistance: 100 + (i % 10) } },
  } as unknown as Event<"sample">;
}

function reading(values: Record<string, unknown>, compliance = "OK", derived?: Record<string, unknown>): Event<"sample"> {
  return {
    type: "sample", seq: 1, t: 0, run_id: "run-1", v: 1,
    payload: { elapsed_s: getSeries().t.length, t_unix: 0, compliance, values, derived },
  } as unknown as Event<"sample">;
}

test("an overflow reading is a flagged gap, on the plot and in the readout", () => {
  resetSamples("resistance", "run-1");
  applySample(reading({ voltage: 0.1, current: 1e-3, resistance: 100 }));
  applySample(reading({ voltage: 9.9e37, current: 1e-3, resistance: 9.9e37 }, "V_COMP"));
  const { values, flags } = getSeries();
  assert.deepEqual(values.resistance, [100, NaN]);
  assert.deepEqual(values.voltage, [0.1, NaN]);
  assert.deepEqual(values.current, [1e-3, 1e-3]);
  assert.deepEqual(flags, ["OK", "OVERFLOW"]);
  assert.ok(Number.isNaN(getLatest()?.values.resistance));
  // The backend's own word for the sample is left as it came.
  assert.equal(getLatest()?.compliance, "V_COMP");
});

test("a reading the backend could not parse is a flagged gap", () => {
  resetSamples("source_v", "run-1");
  applySample(reading({ voltage: 1, current: null }));
  assert.deepEqual(getSeries().values.current, [NaN]);
  assert.deepEqual(getSeries().flags, ["MISSING"]);
});

test("an auxiliary channel with nothing to say does not flag the sample", () => {
  resetSamples("source_v", "run-1");
  applySample(reading({ voltage: 1, current: 1e-3, aux_t: "open" }));
  assert.deepEqual(getSeries().values.aux_t, [NaN]);
  assert.deepEqual(getSeries().flags, ["OK"]);
});

test("V/I is kept for a mode that sends no resistance, and not taken from a limit", () => {
  resetSamples("source_v", "run-1");
  applySample(reading({ voltage: 1, current: 1e-3 }));
  applySample(reading({ voltage: 1, current: 1e-2 }, "I_COMP"));
  applySample(reading({ voltage: 1, current: 0 }));
  applySample(reading({ voltage: 1, current: 9.9e37 }, "I_COMP"));
  assert.deepEqual(getSeries().values.v_over_i, [1000, NaN, NaN, NaN]);
  resetSamples("resistance", "run-2");
  applySample(reading({ voltage: 0.1, current: 1e-3, resistance: 99.8 }));
  assert.equal("v_over_i" in getSeries().values, false);
});

test("a four-point value worked out from the compliance limit is not drawn as measured", () => {
  resetSamples("four_point", "run-1");
  applySample(reading({ voltage: 0.01, current: 1e-3 }, "OK", { rs: 45.3, method: "f84" }));
  applySample(reading({ voltage: 5, current: 1e-3 }, "V_COMP", { rs: 22660, method: "f84" }));
  assert.deepEqual(getSeries().values.derived_rs, [45.3, NaN]);
});

test("a long run's series stops growing but its sample count does not", () => {
  resetSamples("resistance", "run-1");
  const total = 250_000;
  for (let i = 0; i < total; i++) applySample(sample(i));
  const series = getSeries();
  assert.ok(series.t.length < 235_000, `rows ${series.t.length}`);
  assert.equal((series.values.resistance as number[]).length, series.t.length);
  assert.equal(getLatest()?.count, total);
  assert.equal(getLatest()?.thinned, true);
  resetSamples();
  assert.equal(getSeries().thinning.level, 0);
});
