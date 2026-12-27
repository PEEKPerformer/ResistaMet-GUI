import { test } from "node:test";
import assert from "node:assert/strict";
import { endLabel } from "./runEnd.ts";

test("a run that did all it was asked is done; any other end gives its reason", () => {
  assert.equal(endLabel({ reason: "completed", ok: true }), "Done");
  assert.equal(endLabel({ reason: "user_stop", ok: true }), "ended: user stop");
  assert.equal(endLabel({ reason: "configure_failed", ok: false }), "ended: configure failed");
  // Whatever it is called, a run that is not ok is not done.
  assert.equal(endLabel({ reason: "completed", ok: false }), "ended: completed, with errors");
});
