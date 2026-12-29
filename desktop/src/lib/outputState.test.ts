import { test } from "node:test";
import assert from "node:assert/strict";
import { clockTime } from "./format.ts";
import { leadVoltage, outputOf, type OutputFacts } from "./outputState.ts";
import { besideQuestion, edgeOf, lampWords } from "../frame/output.ts";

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

const NOW = Date.UTC(2026, 11, 27, 14, 0, 0);
const RUNNING: OutputFacts = {
  status: { state: "running", mode: "source_i" },
  lost: false,
  energized: true,
  measurement: { isource_voltage_compliance: 5 },
  limit: "5 V",
  reading: { volts: 0.1024, at: NOW - 14_000 },
  inDoubt: false,
  seenOffAt: null,
  offAt: null,
  unasked: false,
  asking: false,
  nulling: false,
  address: "GPIB0::24::INSTR",
  now: NOW,
};
const IDLE: OutputFacts = { ...RUNNING, status: { state: "idle", mode: "source_i" }, energized: false, reading: null };
const inState = (state: "paused" | "stopping" | "awaiting_prompt"): OutputFacts => ({ ...RUNNING, status: { state, mode: "source_i" } });

test("a paused run has its output on, and one that is stopping has it on until it is off", () => {
  assert.equal(outputOf(RUNNING).state, "on");
  assert.equal(outputOf(inState("paused")).state, "on");
  assert.equal(outputOf(inState("stopping")).state, "on");
  // Told to go off, and not confirmed: nobody is to take that for off.
  assert.deepEqual(outputOf(inState("awaiting_prompt")), { state: "off", readBack: null });
  assert.deepEqual(outputOf({ ...inState("awaiting_prompt"), offAt: NOW - 1000 }), { state: "off", readBack: clockTime(NOW - 1000) });
});

test("the question before a run has touched the instrument says no more than was known before it", () => {
  // It said "Output is off." of an output that a hand or another program may have on.
  const first = { ...inState("awaiting_prompt"), energized: false, reading: null };
  assert.equal(lampWords(outputOf(first)).word, "Not connected");
  assert.equal(besideQuestion(outputOf(first)), "Whether the output is off is not known.");
  assert.equal(besideQuestion(outputOf({ ...first, unasked: true })), "Whether the output is off is not known.");
  assert.deepEqual(outputOf({ ...first, offAt: NOW - 1000 }), { state: "off", readBack: clockTime(NOW - 1000) });
});

test("before anything has reached the instrument there is nothing to doubt: not connected, and where it would be", () => {
  const morning = outputOf(IDLE);
  assert.deepEqual(lampWords(morning), { word: "Not connected", volts: null, small: "GPIB0::24::INSTR" });
  assert.equal(edgeOf(morning), "unconnected");
  // The first run on its way there; it has turned nothing on yet.
  assert.equal(lampWords(outputOf({ ...RUNNING, energized: false, reading: null })).word, "Connecting");
  assert.equal(lampWords(outputOf({ ...IDLE, status: null })).word, "Connecting");
});

test("while the window asks who is there it is connecting, and what was read off stays off", () => {
  assert.equal(lampWords(outputOf({ ...IDLE, asking: true })).word, "Connecting");
  assert.equal(outputOf({ ...IDLE, asking: true, offAt: NOW }).state, "off");
  assert.equal(outputOf({ ...IDLE, asking: true, inDoubt: true }).state, "unknown");
  // A 2450 answers, and is not asked for its output: connected, and not known.
  assert.deepEqual(lampWords(outputOf({ ...IDLE, unasked: true })), { word: "Unknown", volts: null, small: "Output, not read from this model" });
});

test("the leads are measured with the output on, whatever was read back before", () => {
  const measured = { ...IDLE, nulling: true, offAt: NOW - 60_000 };
  assert.deepEqual(lampWords(outputOf(measured)), { word: "On", volts: null, small: "Output" });
  assert.equal(edgeOf(outputOf(measured)), "on");
  assert.equal(edgeOf(outputOf({ ...measured, lost: true })), "lost");
});

test("without contact nothing is known to be off, whatever the run was doing", () => {
  assert.equal(edgeOf(outputOf({ ...RUNNING, lost: true })), "lost");
  assert.match(lampWords(outputOf({ ...RUNNING, lost: true })).small, /was on 0:14 ago/);
  assert.equal(edgeOf(outputOf({ ...inState("awaiting_prompt"), lost: true })), "lost");
  assert.equal(outputOf({ ...IDLE, lost: true }).state, "unknown");
});

test("a person who has looked at the front panel ends the alarm, and is not taken for the instrument", () => {
  const output = outputOf({ ...RUNNING, lost: true, seenOffAt: NOW });
  assert.equal(edgeOf(output), "unknown");
  assert.match(lampWords(output).small, /seen off at \d/);
  // Contact again, and the run is still going: it is on after all.
  assert.equal(outputOf({ ...RUNNING, seenOffAt: NOW }).state, "on");
});

test("with no run, off is said only once the instrument has read back off", () => {
  assert.notEqual(outputOf(IDLE).state, "off");
  assert.equal(outputOf({ ...IDLE, offAt: NOW }).state, "off");
  // An earlier off does not answer for an output that was left in doubt.
  assert.equal(edgeOf(outputOf({ ...IDLE, offAt: NOW, inDoubt: true })), "lost");
  assert.equal(edgeOf(outputOf({ ...IDLE, inDoubt: true })), "lost");
  // Nor does a run that has only begun to connect to it.
  assert.equal(edgeOf(outputOf({ ...RUNNING, energized: false, reading: null, inDoubt: true })), "lost");
});

test("a question asked before the run has reached an output left on does not call it off", () => {
  // The touch-safety question comes before the instrument is opened, and only
  // the run's reset turns off what a crash left on.
  assert.equal(edgeOf(outputOf({ ...inState("awaiting_prompt"), energized: false, reading: null, inDoubt: true })), "lost");
});

test("the hazard is what the leads can reach, not what they read", () => {
  // 0.1 V across the sample; lifted off it, the probe goes to the limit.
  assert.equal(edgeOf(outputOf({ ...RUNNING, measurement: { isource_voltage_compliance: 40 } })), "hazard");
  assert.equal(edgeOf(outputOf({ ...RUNNING, measurement: { isource_voltage_compliance: 29.9 } })), "on");
  // The profile's own threshold holds; a warning turned off does not raise it.
  assert.equal(edgeOf(outputOf({ ...RUNNING, measurement: { isource_voltage_compliance: 20, safety_voltage_warn_v: 15 } })), "hazard");
  assert.equal(edgeOf(outputOf({ ...RUNNING, measurement: { isource_voltage_compliance: 40, safety_voltage_warn_v: 0 } })), "hazard");
  // Settings nobody here has seen: the reading still counts.
  assert.equal(edgeOf(outputOf({ ...RUNNING, measurement: null, reading: { volts: -60, at: NOW } })), "hazard");
});

test("stopping in the middle of a reading, the output is on until that is over", () => {
  const offWhen = (state: "running" | "stopping", seconds: number) => {
    const output = outputOf({ ...RUNNING, status: { state, mode: "sweep", reading_ends_at: NOW / 1000 + seconds } });
    return output.state === "on" ? output.offWhen : "not on";
  };
  assert.equal(offWhen("stopping", 56), "in about 56\u00a0s");
  // Past the estimate it is still on, and still nothing cuts it short.
  assert.equal(offWhen("stopping", 0.5), "any moment now");
  assert.equal(offWhen("stopping", -40), "any moment now");
  // Before anybody asked it to stop, nothing goes off.
  assert.equal(offWhen("running", 56), undefined);
});

test("a voltage the limit keeps the output under is a bound, not a reading", () => {
  const volts = (volts: number, below: boolean) => lampWords(outputOf({ ...RUNNING, reading: { volts, below, at: NOW } })).volts;
  assert.deepEqual([volts(60, true), volts(-60, true), volts(60, false)], ["≤ 60.00 V", "≥ -60.00 V", "60.00 V"]);
});

test("what was read back here says nothing while another ResistaMet has the instrument", () => {
  const elsewhere = (output_on: boolean) => outputOf({ ...IDLE, offAt: NOW, status: { state: "idle", mode: null, in_use_elsewhere: { address: "GPIB0::24::INSTR", program: null, output_on } } });
  assert.deepEqual([edgeOf(elsewhere(true)), lampWords(elsewhere(true)).word], ["on", "On"]);
  assert.deepEqual([edgeOf(elsewhere(false)), lampWords(elsewhere(false)).word], ["unknown", "In use"]);
  for (const on of [true, false]) assert.doesNotMatch(besideQuestion(elsewhere(on)), /output is off\.$/i);
  // Nor does the other one say anything of an address that was set since.
  const moved = outputOf({ ...IDLE, address: "GPIB0::25::INSTR", status: { state: "idle", mode: null, in_use_elsewhere: { address: "GPIB0::24::INSTR", program: null, output_on: true } } });
  assert.deepEqual(lampWords(moved), { word: "Not connected", volts: null, small: "GPIB0::25::INSTR" });
});
