import { test } from "node:test";
import assert from "node:assert/strict";
import { settingName, settingPlace, settingValue } from "./settingWords.ts";

test("a setting is called what its field is called, with the mode where only one has it", () => {
  assert.equal(settingName("sampling_rate"), "Rate");
  assert.equal(settingName("fpp_current"), "Four-point probe, current");
  assert.equal(settingName("res_cable_null"), "Resistance, cable null");
  // No field for it anywhere: still words, not a key.
  assert.equal(settingName("display.plot_color_r"), "Plot color r");
});

test("a thickness is said in the unit of its size, and nothing for none", () => {
  assert.deepEqual([settingValue("vdp_thickness_cm", 1.5e-5), settingValue("fpp_thickness_um", 0.15), settingValue("fpp_thickness_um", 525)], ["150 nm", "150 nm", "525 µm"]);
  assert.equal(settingValue("vdp_thickness_cm", 0), "not given");
});

test("a value has its unit and no digits nobody typed", () => {
  assert.equal(settingValue("sampling_rate", 4), "4 Hz");
  assert.equal(settingValue("fpp_current", 0.00025), "250 µA");
  assert.equal(settingValue("isource_voltage_compliance", 0), "0 V");
  assert.equal(settingValue("filter_enabled", false), "off");
  assert.equal(settingValue("filter_type", "moving"), "Moving");
  assert.equal(settingValue("max_current_a", null), "not set");
  assert.equal(settingValue("output.format", "csv+legacy_json"), "CSV + legacy JSON");
  // Empty is a choice of this one.
  assert.equal(settingValue("visa_library", ""), "Automatic");
});

test("where a setting is: its section or its mode, or nowhere", () => {
  assert.deepEqual(settingPlace("file.data_directory"), { place: "Files", label: "Folder" });
  assert.deepEqual(settingPlace("fpp_current"), { place: "Four-point probe", label: "Current" });
  assert.equal(settingPlace("display.plot_color_r"), null);
});
