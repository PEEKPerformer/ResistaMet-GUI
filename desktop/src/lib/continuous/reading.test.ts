import { test } from "node:test";
import assert from "node:assert/strict";
import { readout } from "../readout.ts";
import { readingOf, readsOpen, type Sampled } from "./reading.ts";

const sample = (values: Record<string, unknown>, compliance = "OK"): Sampled => ({ values, compliance });

test("a reading comes with the instrument's uncertainty", () => {
  const taken = sample({ resistance: 102.4081, resistance_unc: 0.0614, voltage: 0.1, current: 1e-3 });
  assert.equal(readout(readingOf("r", "resistance", taken), "Ω").text, "102.408 ± 0.061 Ω");
  assert.equal(readout(readingOf("v", "resistance", taken), "V").uncertainty, null);
});

// Ohm's law on a source at its limit. 1 mA asked, held at 5 V: the sample
// would need more than 5 V, so it has more than 5 kΩ and takes less than 1 mA.
test("at the voltage limit only bounds are known", () => {
  const held = sample({ voltage: 5, current: 1e-3, resistance: 5000, resistance_unc: 3 }, "V_COMP");
  assert.equal(readout(readingOf("r", "resistance", held), "Ω").text, "≥ 5.00 kΩ");
  assert.equal(readout(readingOf("v", "source_i", held), "V").text, "≥ 5.00 V");
  assert.equal(readout(readingOf("i", "source_i", held), "A").text, "≤ 1.00 mA");
});

// 60 V asked, held at 1 mA: the sample would draw more, so it has under
// 60 kΩ and there is less than 60 V on it.
test("at the current limit the bounds turn round", () => {
  const held = sample({ voltage: 60, current: 1e-3, resistance: 60_000 }, "I_COMP");
  assert.equal(readout(readingOf("i", "source_v", held), "A").text, "≥ 1.00 mA");
  assert.equal(readout(readingOf("r", "source_v", held), "Ω").text, "≤ 60.0 kΩ");
  assert.equal(readout(readingOf("v", "source_v", held), "V").text, "≤ 60.0 V");
});

test("the bound on a negative level points the other way", () => {
  const held = sample({ voltage: -5, current: -1e-3, resistance: 5000 }, "V_COMP");
  assert.equal(readingOf("v", "source_i", held).bound, "≤");
  assert.equal(readingOf("i", "source_i", held).bound, "≥");
  assert.equal(readingOf("r", "source_i", held).bound, "≥");
});

test("the overvoltage protection limits the voltage whatever is sourced", () => {
  const held = sample({ voltage: 20, current: 1e-6, resistance: 2e7 }, "OVP");
  assert.equal(readingOf("r", "source_v", held).bound, "≥");
});

test("no number is over range when a limit was met, and a gap when none was", () => {
  assert.equal(readout(readingOf("r", "resistance", sample({ resistance: NaN }, "V_COMP")), "Ω").text, "over range");
  assert.equal(readout(readingOf("r", "resistance", sample({ resistance: NaN })), "Ω").text, "no reading");
  assert.equal(readout(readingOf("r", "resistance", null), "Ω").text, "no reading");
});

test("a quantity the backend does not send is not called over range", () => {
  const held = sample({ voltage: 5, current: 0.01 }, "I_COMP");
  assert.equal(readout(readingOf("r", "source_v", held), "Ω").text, "no reading");
});

test("a reading of an instrument that was not doing what was asked is no bound and no number", () => {
  const strange = sample({ voltage: 0.1, current: 1e-3, resistance: 100, resistance_unc: 0.06 }, "STATE_MISMATCH");
  assert.equal(readout(readingOf("r", "resistance", strange), "Ω").text, "no reading");
  // Its status could not be read: the number is as good as ever, and said to be unverified elsewhere.
  assert.equal(readout(readingOf("r", "resistance", { ...strange, compliance: "NO_STATUS" }), "Ω").text, "100.000 ± 0.060 Ω");
});

test("a voltage source reads open when its current is lost in its uncertainty", () => {
  assert.equal(readsOpen("source_v", sample({ current: 2e-10, current_unc: 3e-10 })), true);
  assert.equal(readsOpen("source_v", sample({ current: -4e-10, current_unc: 3e-10 })), false);
  assert.equal(readsOpen("source_v", sample({ current: 2e-10 })), false);
  assert.equal(readsOpen("source_i", sample({ current: 0, current_unc: 1e-9 })), false);
});
