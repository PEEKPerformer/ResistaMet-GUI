import { test } from "node:test";
import assert from "node:assert/strict";
import { lastRunOf } from "./lastRun.ts";

// The header keys as docs/file-format.md lists them.
const RESISTANCE = { "params.test_current_A": 1e-3, "params.voltage_compliance_V": 5, "params.auto_range": false };

test("the last run is what its file says it asked and found", () => {
  assert.deepEqual(lastRunOf("resistance", "wafer A2", { metadata: RESISTANCE, result: { R: { mean: 102.47 } } }), {
    name: "wafer A2",
    ohms: 102.47,
    ask: { source: "current", drive: { kind: "level", level: 1e-3 }, limit: 5 },
  });
  const volts = lastRunOf("source_v", "film", { metadata: { "params.source_voltage_V": 20, "params.current_compliance_A": 1e-3 }, result: { R: { mean: 4.79e6 } } });
  assert.deepEqual(volts?.ask, { source: "voltage", drive: { kind: "level", level: 20 }, limit: 1e-3 });
});

test("a run in auto range did not use the current in its header", () => {
  const last = lastRunOf("resistance", "wafer A2", { metadata: { ...RESISTANCE, "params.auto_range": true }, result: { R: { mean: 102.47 } } });
  assert.deepEqual(last?.ask.drive, { kind: "level", level: null });
});

test("a run held at its limit found no resistance to compare with", () => {
  assert.equal(lastRunOf("resistance", "open", { metadata: RESISTANCE, result: { R: { mean: null } } }), null);
  assert.equal(lastRunOf("resistance", "old", { metadata: {} }), null);
});
