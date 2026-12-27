import { test } from "node:test";
import assert from "node:assert/strict";
import { hazardNote, rateNote } from "./startNote.ts";

const NOW = Date.UTC(2026, 11, 27, 12);
const resolved = (will_prompt: boolean | null, hazardous = true, measurement = {}) => ({
  settings: { measurement },
  hazard: { hazardous, voltage_v: 60, threshold_v: 30, reason: "Voltage", will_prompt },
});

test("a dangerous voltage is named before Start, with whether it will be asked about", () => {
  assert.equal(hazardNote(resolved(true), NOW), "60\u00a0V on the leads, touch threshold 30\u00a0V. Asks before it turns on.");
  assert.equal(hazardNote(resolved(false), NOW), "60\u00a0V on the leads, touch threshold 30\u00a0V. Will not ask: silenced for this profile.");
  assert.equal(hazardNote(resolved(true, false), NOW), null);
  assert.equal(hazardNote(null, NOW), null);
});

test("the backend's word on asking goes before the profile's silence", () => {
  const silenced = { safety_voltage_warn_silenced: true };
  assert.match(hazardNote(resolved(true, true, silenced), NOW)!, /Asks/);
  assert.match(hazardNote(resolved(null, true, silenced), NOW)!, /Will not ask/);
});

test("a rate the settings cannot reach is said with the one they can", () => {
  const asked = (warnings: { keys: string[]; message: string }[]) => rateNote({ derived: { max_rate_hz: 5.237 }, warnings });
  assert.equal(asked([{ keys: ["sampling_rate", "nplc"], message: "" }]), "At most 5.2\u00a0Hz with these settings.");
  assert.equal(asked([]), null);
  assert.equal(asked([{ keys: ["aux_log_enabled"], message: "" }]), null);
});

test("a voltage only a lost sense lead leads to is said as that", () => {
  const until = NOW / 1000 + 86400;
  const lost = (will_prompt: boolean, silenced_until: number | null) => ({
    settings: { measurement: {} },
    hazard: { hazardous: true, voltage_v: 63, asked_v: 1, threshold_v: 30, reason: "Sense lead off", will_prompt, silenced_until },
  });
  assert.equal(hazardNote(lost(true, null), NOW), "Up to 63\u00a0V on the leads if a sense lead comes off, touch threshold 30\u00a0V. Asks before it turns on.");
  assert.match(hazardNote(lost(false, until), NOW)!, /Will not ask until .*28/);
});
