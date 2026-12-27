import { test } from "node:test";
import assert from "node:assert/strict";
import { touchSafety } from "./touchSafety.ts";
import type { Ask } from "../instrument/plane/operating.ts";

const VOLTS: Ask = { source: "voltage", drive: { kind: "level", level: 40 }, limit: 0.1 };
const AMPS: Ask = { source: "current", drive: { kind: "level", level: 1e-3 }, limit: 40 };
const detail = { voltage_v: 40, threshold_v: 30, reason: "Source V", sample_name: "film 9", username: "Ada", started_by: "ui", mode: "source_v" };

test("a sourced voltage and a limit are not the same danger", () => {
  assert.equal(touchSafety(detail, VOLTS).reason, "40 V is above the 30 V touch threshold.");
  assert.equal(touchSafety(detail, VOLTS).bounds, "Limit 100\u00a0mA.");
  const limit = touchSafety({ ...detail, reason: "V compliance" }, AMPS);
  assert.equal(limit.reason, "A lead that comes off goes to the limit: 40 V, above the 30 V touch threshold.");
  assert.equal(limit.bounds, "Source 1\u00a0mA.");
  assert.match(touchSafety({ ...detail, voltage_v: 30 }, VOLTS).reason, /at the 30 V/);
});

test("only a run somebody else started names who asked", () => {
  assert.equal(touchSafety(detail, VOLTS).asker, undefined);
  assert.equal(touchSafety({ ...detail, started_by: "agent" }, VOLTS).asker, "an AI agent, for Ada");
});

test("a question with nothing in it is still a question about a dangerous voltage", () => {
  assert.deepEqual(touchSafety({}, null), {
    volts: "A dangerous voltage",
    asked: undefined,
    leadOnly: false,
    sample: "the sample",
    reason: "A dangerous voltage, above the touch threshold.",
    bounds: undefined,
    asker: undefined,
  });
});

test("what a lost sense lead does is not said to be what goes on", () => {
  const lost = { ...detail, voltage_v: 63, asked_v: 1, reason: "Sense lead off", explanation: "If a sense lead comes off, up to 63 V.", only_if_sense_lead_off: true };
  const said = touchSafety(lost, VOLTS);
  assert.deepEqual([said.volts, said.asked, said.leadOnly, said.reason], ["63 V", "1 V", true, "If a sense lead comes off, up to 63\u00a0V."]);
  const plain = touchSafety({ ...detail, asked_v: 40, explanation: "Source V = 40 V" }, VOLTS);
  assert.deepEqual([plain.asked, plain.leadOnly, plain.reason], [undefined, false, "40 V is above the 30 V touch threshold."]);
});
