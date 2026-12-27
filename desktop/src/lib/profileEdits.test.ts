import { test } from "node:test";
import assert from "node:assert/strict";
import { editsAfter, withEdit, wiringOf } from "./profileEdits.ts";

const STORED = {
  measurement: { nplc: 1, sampling_rate: 10 },
  agent_limits: { max_voltage_v: 30, max_current_a: null },
};

test("only what differs from the profile is an edit", () => {
  const edits = withEdit({}, STORED, "measurement", "nplc", 5);
  assert.deepEqual(edits, { measurement: { nplc: 5 } });
  assert.deepEqual(withEdit(edits, STORED, "measurement", "nplc", 1), {});
});

test("clearing a limit is an edit, and a key the profile lacks is one too", () => {
  assert.deepEqual(withEdit({}, STORED, "agent_limits", "max_voltage_v", null), { agent_limits: { max_voltage_v: null } });
  assert.deepEqual(withEdit({}, STORED, "agent_limits", "max_current_a", null), {});
  assert.deepEqual(withEdit({}, STORED, "output", "format", undefined), { output: { format: undefined } });
});

test("a value changed again while the first was being stored is not lost", () => {
  const sent = { measurement: { nplc: 5, sampling_rate: 4 } };
  const now = { measurement: { nplc: 2, sampling_rate: 4 } };
  const stored = { ...STORED, measurement: { nplc: 5, sampling_rate: 4 } };
  assert.deepEqual(editsAfter(now, sent, stored), { measurement: { nplc: 2 } });
});

test("a value put back to what it was, while the change was being stored, is stored again", () => {
  const sent = { measurement: { nplc: 5 } };
  const stored = { ...STORED, measurement: { nplc: 5, sampling_rate: 10 } };
  // The person undid it: 1 differs from what is stored by now.
  assert.deepEqual(editsAfter({ measurement: { nplc: 1 } }, sent, stored), { measurement: { nplc: 1 } });
});

test("an address is compared without the spaces pasted around it", () => {
  assert.equal(wiringOf({ gpib_address: " GPIB0::5::INSTR\n" }).gpib_address, "GPIB0::5::INSTR");
  assert.deepEqual(wiringOf(undefined), { gpib_address: "", visa_library: "", gpib_interface: "" });
});
