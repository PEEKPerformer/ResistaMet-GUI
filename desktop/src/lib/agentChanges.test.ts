import { test } from "node:test";
import assert from "node:assert/strict";
import { changed, NO_CHANGES, readChanges, seen } from "./agentChanges.ts";

const rate = (old: number, now: number) => ({ section: "measurement", key: "sampling_rate", old, new: now });
const nplc = { section: "measurement", key: "nplc", old: 1, new: 2 };
const byAgent = (username: string, ...changes: { section: string; key: string; old: unknown; new: unknown }[]) => ({ username, changed_by: "agent", changes });

test("changes add up from the first one not seen to the last", () => {
  let state = changed(NO_CHANGES, byAgent("ada", rate(10, 4)), 1);
  state = changed(state, byAgent("ada", rate(4, 2), nplc), 2);
  assert.deepEqual(state.unseen.ada?.changes, [
    { section: "measurement", key: "sampling_rate", was: 10, now: 2 },
    { section: "measurement", key: "nplc", was: 1, now: 2 },
  ]);
  // Put back as it was: nothing to tell.
  state = changed(state, byAgent("ada", rate(2, 10)), 3);
  assert.deepEqual(state.unseen.ada?.changes.map((c) => c.key), ["nplc"]);
});

test("each operator's changes wait for that operator", () => {
  let state = changed(NO_CHANGES, byAgent("ada", nplc), 1);
  state = changed(state, byAgent("grace", rate(10, 4)), 2);
  state = seen(state, "ada");
  assert.deepEqual(Object.keys(state.unseen), ["grace"]);
});

test("what was seen does not come back when the stream repeats its history", () => {
  let state = changed(NO_CHANGES, byAgent("ada", nplc), 5);
  state = readChanges(JSON.stringify(seen(state, "ada")));
  assert.deepEqual(changed(state, byAgent("ada", nplc), 5).unseen, {});
  assert.deepEqual(changed(state, byAgent("ada", rate(10, 4)), 6).unseen.ada?.changes.length, 1);
});

test("storage nobody can read is no changes, not a broken window", () => {
  for (const text of [null, "", "{", "7", '{"upTo":"x"}']) assert.deepEqual(readChanges(text), NO_CHANGES);
});
