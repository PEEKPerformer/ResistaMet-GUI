import { test } from "node:test";
import assert from "node:assert/strict";
import { warningParts, warningText, withoutTheEnd, withWarning } from "./runWarnings.ts";
import type { LogEntry } from "./logLines.ts";

const entry = (code: string, message: string, level: LogEntry["level"] = "warning"): LogEntry => ({ seq: 1, t: 0, level, code, message });
const NONE: ReadonlySet<string> = new Set();

test("each warning is news once, however often the run repeats it", () => {
  const failed = entry("autosave_failed", "Warning: Auto-save failed - No space left on device");
  let warnings = withWarning([], failed, NONE);
  warnings = withWarning(warnings, { ...failed, seq: 9 }, NONE);
  warnings = withWarning(warnings, entry("model_unknown", "The model could not be read."), NONE);
  assert.deepEqual(warnings.map(warningText), ["Auto-save failed - No space left on device", "The model could not be read."]);
});

test("what has been read is not said again by the next run, a new failure is", () => {
  const seen = new Set(["Could not query line frequency. Assuming 50Hz."]);
  assert.deepEqual(withWarning([], entry("lfr_assumed", "Warning: Could not query line frequency. Assuming 50Hz."), seen), []);
  assert.equal(withWarning([], entry("write_failed", "Warning: Error writing data (2/3): I/O error"), seen).length, 1);
});

test("the ordinary course of a run is no warning, and compliance has its own place", () => {
  assert.deepEqual(withWarning([], entry("starting", "Starting measurement...", "info"), NONE), []);
  assert.deepEqual(withWarning([], entry("compliance", "Warning: Voltage Compliance Hit!"), NONE), []);
  // The van der Pauw run asks for such a wiring again, and says why there.
  assert.deepEqual(withWarning([], entry("vdp_negative", "Geometry 2 of 4: The resistance is negative."), NONE), []);
  // It has the alarm with the key that turns it off, and is no longer true after that.
  assert.deepEqual(withWarning([], entry("output_found_on", "The instrument's output is on, and nothing here turned it on. It was left as it is."), NONE), []);
});

test("a long warning has its first sentence for a title", () => {
  const long = entry("state_mismatch", "Warning: Not confirmed: the instrument reports 2-wire. This run asked for 4-wire. The run goes on.");
  assert.deepEqual(warningParts(long), { title: "Not confirmed: the instrument reports 2-wire.", rest: "This run asked for 4-wire. The run goes on." });
  assert.deepEqual(warningParts(entry("model_unknown", "The model could not be read.")), { title: "The model could not be read.", rest: "" });
});

test("what a run warned of and then ended on is said once, with the end", () => {
  const warned = [entry("state_mismatch", "a"), entry("autosave_failed", "b")];
  assert.deepEqual(withoutTheEnd(warned, "state_mismatch").map((w) => w.message), ["b"]);
  assert.deepEqual(withoutTheEnd(warned, "user_stop"), warned);
});
