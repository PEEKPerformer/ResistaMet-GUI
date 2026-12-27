import { test } from "node:test";
import assert from "node:assert/strict";
import { warningText, withWarning } from "./runWarnings.ts";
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
});
