import { test } from "node:test";
import assert from "node:assert/strict";
import type { Hazard } from "./api.ts";
import { hazardText } from "./hazardText.ts";

const HAZARD: Hazard = { hazardous: true, voltage_v: 40, threshold_v: 30, reason: "Source V" };
const NOW = Date.UTC(2026, 11, 27, 12);
const text = (hazard: Hazard | null, measurement = {}) => hazardText(hazard, measurement, NOW);

test("the voltage is stated, and that the run will ask", () => {
  assert.equal(
    text(HAZARD),
    "Source V = 40 V is at or above the 30 V touch-safety threshold. You will be asked to acknowledge before the output turns on.",
  );
  assert.equal(text({ ...HAZARD, hazardous: false }), null);
  assert.equal(text(null), null);
});

test("a silenced profile is told that it will not be asked", () => {
  assert.match(text(HAZARD, { safety_voltage_warn_silenced: true })!, /You will not be asked: the warning is silenced for this profile/);
  const soon = NOW / 1000 + 3600;
  assert.match(text(HAZARD, { safety_voltage_warn_silenced_until: soon })!, /You will not be asked: the warning is silenced until /);
  // The voltage is said all the same.
  assert.match(text(HAZARD, { safety_voltage_warn_silenced: true })!, /^Source V = 40 V/);
});

test("a silence that has run out is none", () => {
  assert.match(text(HAZARD, { safety_voltage_warn_silenced_until: NOW / 1000 - 1 })!, /You will be asked/);
});

test("the backend's own word on whether it will ask is the one that counts", () => {
  assert.match(text({ ...HAZARD, will_prompt: true }, { safety_voltage_warn_silenced: true })!, /You will be asked/);
  assert.match(text({ ...HAZARD, will_prompt: false })!, /You will not be asked/);
});

test("the backend's words and its end of the silence are used", () => {
  const lost = { ...HAZARD, explanation: "If a sense lead comes off, up to 63 V.", will_prompt: false, silenced_until: NOW / 1000 + 3600 };
  assert.match(text(lost)!, /^If a sense lead comes off, up to 63 V\. You will not be asked: the warning is silenced until /);
});
