import { test } from "node:test";
import assert from "node:assert/strict";
import { leadVoltage, outputText } from "./outputState.ts";

// Which setting bounds the voltage on the leads is resistamet_gui/safety.py's
// to decide (_MODE_VOLTAGE_KEYS and is_potentially_hazardous).
test("the most the leads can carry: the voltage sourced, or the limit on one that floats", () => {
  assert.equal(leadVoltage("source_v", { vsource_voltage: -40 }), 40);
  assert.equal(leadVoltage("source_i", { isource_voltage_compliance: 20 }), 20);
  assert.equal(leadVoltage("four_point", { fpp_voltage_compliance: 5 }), 5);
  assert.equal(leadVoltage("vdp", { vdp_voltage_compliance: 2 }), 2);
  assert.equal(leadVoltage("sweep", { sweep_source: "voltage", sweep_start: -60, sweep_stop: 10, sweep_compliance: 0.1 }), 60);
  assert.equal(leadVoltage("sweep", { sweep_source: "current", sweep_start: 0, sweep_stop: 1e-3, sweep_compliance: 21 }), 21);
});

test("where the instrument sets its own limit, no number is claimed", () => {
  assert.equal(leadVoltage("resistance", { res_auto_range: true, res_voltage_compliance: 5 }), null);
  assert.equal(leadVoltage("resistance", { res_auto_range: false, res_voltage_compliance: 5 }), 5);
  assert.equal(leadVoltage("source_v", null), null);
  assert.equal(leadVoltage("source_v", {}), null);
});

test("a paused run has its output on; only a question means it is off", () => {
  assert.equal(outputText("running", 40, false), "Output on, up to 40.00 V");
  assert.equal(outputText("paused", 40, false), "Output on, up to 40.00 V");
  assert.equal(outputText("stopping", null, false), "Output on");
  assert.equal(outputText("awaiting_prompt", 40, false), "Output off");
});

test("without contact nothing is known to be off", () => {
  assert.equal(outputText("awaiting_prompt", 40, true), "Output may still be ON");
  assert.equal(outputText("running", null, true), "Output may still be ON");
});
