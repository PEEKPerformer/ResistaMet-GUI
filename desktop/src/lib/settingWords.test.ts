import { test } from "node:test";
import assert from "node:assert/strict";
import { settingName, settingValue } from "./settingWords.ts";

test("a setting is called what its field is called, with the mode where only one has it", () => {
  assert.equal(settingName("sampling_rate"), "Sampling rate");
  assert.equal(settingName("fpp_current"), "Four-point probe, source current");
  assert.equal(settingName("res_cable_null"), "Resistance, cable null");
  // No field for it anywhere: still words, not a key.
  assert.equal(settingName("a_later_setting"), "A later setting");
});

test("a value has its unit and no digits nobody typed", () => {
  assert.equal(settingValue("sampling_rate", 4), "4 Hz");
  assert.equal(settingValue("fpp_current", 0.00025), "250 µA");
  assert.equal(settingValue("isource_voltage_compliance", 0), "0 V");
  assert.equal(settingValue("filter_enabled", false), "off");
  assert.equal(settingValue("filter_type", "moving"), "Moving");
  assert.equal(settingValue("max_current_a", null), "not set");
});
