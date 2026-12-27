import { test } from "node:test";
import assert from "node:assert/strict";
import { silenceChoices, silencedUpTo } from "./safetySilence.ts";

test("the question offers to ask every time, first, or not again today up to its voltage", () => {
  assert.deepEqual(silenceChoices({ volts: "40 V", asked: undefined, leadOnly: false }), [
    { value: "ask", label: "Ask every time" },
    { value: "today", label: "Don't ask again today, up to 40 V" },
  ]);
  assert.equal(silenceChoices({ volts: "210 V", asked: "1 V", leadOnly: true })[1]!.label, "Don't ask about lost sense leads today, up to 210 V");
});

test("a voltage that was set is told from what a lost sense lead makes of it", () => {
  assert.equal(silenceChoices({ volts: "1100 V", asked: "40 V", leadOnly: false })[1]!.label, "Don't ask again today, up to 40 V, or 1100 V if a sense lead comes off");
});

const NOW = new Date(2026, 11, 27, 14).getTime();
const MIDNIGHT = new Date(2026, 11, 28).getTime() / 1000;
const stored = (until: unknown, volts: unknown) => ({ safety_voltage_warn_silenced_until: until, safety_voltage_warn_silenced_v: volts });

test("a silence is shown with its voltage until the day is over", () => {
  assert.equal(silencedUpTo(stored(MIDNIGHT, 40), "voltage_warn", NOW), 40);
  assert.equal(silencedUpTo(stored(MIDNIGHT, 40), "voltage_warn", MIDNIGHT * 1000), null);
  assert.equal(silencedUpTo(stored(MIDNIGHT, 40), "sense_lead", NOW), null);
});

test("one from before, for longer or for any voltage, is none", () => {
  assert.equal(silencedUpTo({ safety_voltage_warn_silenced: true }, "voltage_warn", NOW), null);
  assert.equal(silencedUpTo(stored(MIDNIGHT, null), "voltage_warn", NOW), null);
  assert.equal(silencedUpTo(stored(MIDNIGHT + 6 * 86400, 1100), "voltage_warn", NOW), null);
});
