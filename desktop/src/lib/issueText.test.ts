import { test } from "node:test";
import assert from "node:assert/strict";
import { describeIssue, offTheTab, plainMessage } from "./issueText.ts";

const issue = (key: string, message = "is wrong", severity: "error" | "warning" = "error") => ({ key, message, severity });

test("a field on the tab is called what the tab calls it", () => {
  assert.equal(describeIssue("source_v", issue("vsource_voltage")), "Voltage: is wrong");
  assert.equal(describeIssue("sweep", issue("nplc")), "NPLC: is wrong");
});

test("a setting that lives in the profile says where to find it", () => {
  // Co-logging on in the profile refuses every sweep, and no field of the
  // sweep tab says so.
  assert.equal(
    describeIssue("sweep", issue("aux_log_enabled", "auxiliary co-logging is not available for mode 'sweep'")),
    "Settings ▸ Aux sensor ▸ Log the aux sensor: auxiliary co-logging is not available for mode 'sweep'",
  );
  // The backend names these with their section.
  assert.equal(describeIssue("vdp", issue("output.format")), "Settings ▸ Files ▸ Format: is wrong");
  assert.equal(describeIssue("vdp", issue("file.data_directory")), "Settings ▸ Files ▸ Folder: is wrong");
  // On the tab of a resistance run, not of a sweep.
  assert.equal(describeIssue("resistance", issue("sampling_rate")), "Rate: is wrong");
  assert.equal(describeIssue("sweep", issue("sampling_rate")), "Settings ▸ Timing ▸ Rate: is wrong");
});

test("a setting no screen has is still said, in words", () => {
  assert.equal(describeIssue("sweep", issue("some_new_key")), "some new key: is wrong");
});

test("off the tab are the issues no field there can show", () => {
  const issues = [issue("sweep_step"), issue("aux_log_enabled"), issue("nplc", "", "warning"), issue("display.plot_width", "", "warning")];
  assert.deepEqual(offTheTab("sweep", issues).map((i) => i.key), ["aux_log_enabled", "display.plot_width"]);
});

test("a bound is said as a person says it", () => {
  assert.equal(describeIssue("sweep", issue("sweep_stop", "Input should be less than or equal to 200")), "To: must be at most 200");
  assert.deepEqual(["less than 5", "greater than 0", "greater than or equal to 1"].map((bound) => plainMessage(`Input should be ${bound}`)), ["must be less than 5", "must be more than 0", "must be at least 1"]);
  assert.equal(plainMessage("One point: start and stop are the same."), "One point: start and stop are the same.");
});
