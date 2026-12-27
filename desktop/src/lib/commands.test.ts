import { test } from "node:test";
import assert from "node:assert/strict";
import { NO_COMMANDS, answered, refused, sent } from "./commands.ts";

test("a command waiting for its answer holds up no other", () => {
  const marking = sent(NO_COMMANDS, "mark");
  assert.deepEqual([...marking.pending], ["mark"]);
  const both = sent(marking, "pause");
  // The first to answer does not end the other's wait.
  assert.deepEqual([...answered(both, "mark").pending], ["pause"]);
});

test("two of the same command are both waited for", () => {
  const twice = sent(sent(NO_COMMANDS, "mark"), "mark");
  assert.deepEqual([...answered(twice, "mark").pending], ["mark"]);
});

test("a refusal is kept until the next command", () => {
  const after = refused(sent(NO_COMMANDS, "pause"), "pause", "no run in progress");
  assert.equal(after.error, "no run in progress");
  assert.deepEqual([...after.pending], []);
  assert.equal(sent(after, "start").error, null);
});

test("an answer to one command does not hide why another was refused", () => {
  const both = sent(sent(NO_COMMANDS, "mark"), "pause");
  assert.equal(answered(refused(both, "pause", "why"), "mark").error, "why");
});
