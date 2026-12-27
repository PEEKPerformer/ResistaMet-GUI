import { test } from "node:test";
import assert from "node:assert/strict";
import { MAX_LOG_LINES, withLine, type LogEntry } from "./logLines.ts";

const entry = (seq: number, message: string, level: LogEntry["level"] = "warning"): LogEntry => ({ seq, t: 1000 + seq, level, code: "compliance", message });

const logOf = (...entries: LogEntry[]) => entries.reduce(withLine, []);

test("a warning repeated at every sample is one line that counts", () => {
  const log = logOf(...Array.from({ length: 35 }, (_, i) => entry(i, "Current Compliance Hit!")));
  assert.equal(log.length, 1);
  assert.deepEqual([log[0]?.count, log[0]?.t, log[0]?.lastT], [35, 1000, 1034]);
});

test("a line that says something else starts a new count", () => {
  const log = logOf(entry(1, "A"), entry(2, "A"), entry(3, "B"), entry(4, "A"));
  assert.deepEqual(log.map((l) => [l.message, l.count]), [["A", 2], ["B", 1], ["A", 1]]);
  assert.equal(logOf(entry(1, "A", "info"), entry(2, "A", "error")).length, 2);
});

test("a flood cannot push out what was said before it", () => {
  const flood = Array.from({ length: MAX_LOG_LINES * 2 }, (_, i) => entry(i + 1, "again"));
  assert.equal(logOf(entry(0, "Data file: a.csv"), ...flood)[0]?.message, "Data file: a.csv");
});

test("the log is bounded, oldest first to go", () => {
  const log = logOf(...Array.from({ length: MAX_LOG_LINES + 3 }, (_, i) => entry(i, `line ${i}`)));
  assert.equal(log.length, MAX_LOG_LINES);
  assert.equal(log[0]?.message, "line 3");
});
