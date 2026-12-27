import { test } from "node:test";
import assert from "node:assert/strict";
import { hazardNote, rateNote } from "./startNote.ts";

const asks = (will_prompt: boolean, hazard = {}) => ({
  hazard: { hazardous: true, voltage_v: 60, asked_v: 60, threshold_v: 30, will_prompt, silenced_up_to_v: null, ...hazard },
});

test("a dangerous voltage is named before Start, with whether it will be asked about", () => {
  assert.equal(hazardNote(asks(true)), "60\u00a0V on the leads, touch threshold 30\u00a0V. Asks before it turns on.");
  assert.equal(hazardNote(asks(false, { silenced_up_to_v: 63 })), "60\u00a0V on the leads, touch threshold 30\u00a0V. Will not ask: silenced today, up to 63\u00a0V.");
  assert.equal(hazardNote(asks(false, { hazardous: false })), null);
  assert.equal(hazardNote(null), null);
});

test("a rate the settings cannot reach is said with the one they can", () => {
  const asked = (warnings: { keys: string[]; message: string }[]) => rateNote({ derived: { max_rate_hz: 5.237 }, warnings });
  assert.equal(asked([{ keys: ["sampling_rate", "nplc"], message: "" }]), "Reads at about 5.2\u00a0Hz.");
  assert.equal(asked([]), null);
  assert.equal(asked([{ keys: ["aux_log_enabled"], message: "" }]), null);
});

test("a voltage only a lost sense lead leads to is said as that", () => {
  assert.equal(
    hazardNote(asks(true, { voltage_v: 63, asked_v: 1 })),
    "Up to 63\u00a0V on the leads if a sense lead comes off, touch threshold 30\u00a0V. Asks before it turns on.",
  );
});
