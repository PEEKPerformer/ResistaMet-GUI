import assert from "node:assert/strict";
import { test } from "node:test";
import { askFor, readingFrom } from "./fromBackend.ts";

test("each mode's settings as an ask", () => {
  assert.deepEqual(askFor("resistance", { res_auto_range: false, res_test_current: 1e-3, res_voltage_compliance: 5 }), {
    source: "current",
    drive: { kind: "level", level: 1e-3 },
    limit: 5,
  });
  assert.deepEqual(askFor("source_v", { vsource_voltage: -20, vsource_current_compliance: 0.1 }), {
    source: "voltage",
    drive: { kind: "level", level: -20 },
    limit: 0.1,
  });
  assert.deepEqual(askFor("source_i", { isource_current: 0, isource_voltage_compliance: 5 }), {
    source: "current",
    drive: { kind: "level", level: 0 },
    limit: 5,
  });
  assert.deepEqual(askFor("vdp", { vdp_current: 0.01, vdp_voltage_compliance: 2 }), {
    source: "current",
    drive: { kind: "reversal", level: 0.01 },
    limit: 2,
  });
  assert.deepEqual(
    askFor("sweep", { sweep_source: "current", sweep_start: 0, sweep_stop: 1e-3, sweep_compliance: 10 }),
    { source: "current", drive: { kind: "sweep", start: 0, stop: 1e-3 }, limit: 10 },
  );
});

test("delta mode reverses the four-point current", () => {
  const settings = { fpp_current: 1e-4, fpp_voltage_compliance: 5 };
  assert.equal(askFor("four_point", { ...settings, fpp_delta_mode: true })?.drive.kind, "reversal");
  assert.equal(askFor("four_point", { ...settings, fpp_delta_mode: false })?.drive.kind, "level");
});

test("auto-ohms leaves both to the instrument, whatever is set", () => {
  const ask = askFor("resistance", { res_auto_range: true, res_test_current: 1e-3, res_voltage_compliance: 5 });
  assert.deepEqual(ask, { source: "current", drive: { kind: "level", level: null }, limit: null, unused: { level: 1e-3, limit: 5 } });
});

test("no ask is made up from missing settings", () => {
  assert.equal(askFor("source_i", { isource_current: 1e-3 }), null);
  assert.equal(
    askFor("sweep", { sweep_source: "voltage", sweep_start: "0", sweep_stop: 1, sweep_compliance: 1 }),
    null,
  );
});

test("a sample of a current source carries its own uncertainties", () => {
  const values = { voltage: 0.1, current: 1e-3, voltage_unc: 3e-4, current_unc: 5e-7, resistance_unc: 0.3 };
  assert.deepEqual(readingFrom({ values, compliance: "OK" }), {
    v: 0.1,
    i: 1e-3,
    ohms: null,
    uV: 3e-4,
    uI: 5e-7,
    atLimit: false,
    below: false,
  });
});

test("a resistance sample gives the resistance the file holds", () => {
  // With a cable null the value is not V / I.
  const reading = readingFrom({ values: { voltage: 0.1, current: 1e-3, resistance: 99.5 }, compliance: "V_COMP" });
  assert.deepEqual([reading?.ohms, reading?.uV, reading?.atLimit], [99.5, null, true]);
});

test("a four-point sample shows V / I, not the sheet resistance", () => {
  const derived = { ratio: 100, rs: 453.2, rho: NaN, sigma: NaN, v_unc: 4e-6, i_unc: 5e-8, method: "legacy" };
  const reading = readingFrom({ values: { voltage: 0.01, current: 1e-4 }, derived, compliance: "OK" });
  assert.deepEqual([reading?.ohms, reading?.uV, reading?.uI], [100, 4e-6, 5e-8]);
});

test("a sample without V and I is no reading", () => {
  assert.equal(readingFrom({ values: { aux: "fault" }, compliance: "OK" }), null);
});

test("a reading of something else than was asked for has no place on the plane", () => {
  const values = { voltage: 0.1, current: 1e-3, resistance: 100 };
  assert.equal(readingFrom({ values, compliance: "STATE_MISMATCH" }), null);
  // One whose status could not be read is a reading all the same.
  assert.equal(readingFrom({ values, compliance: "NO_STATUS" })?.ohms, 100);
});

test("at its limit a voltage source is under the voltage that was set; a current source is at the one that is read", () => {
  const values = { voltage: 60, current: 0.1 };
  const below = (mode: string, compliance: string) => readingFrom({ mode, values, compliance })?.below;
  assert.equal(below("source_v", "I_COMP"), true);
  assert.equal(below("source_v", "RANGE_COMP"), true);
  assert.equal(below("source_v", "OK"), false);
  assert.equal(below("source_i", "V_COMP"), false);
});
