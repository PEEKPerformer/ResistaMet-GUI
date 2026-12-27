import { test } from "node:test";
import assert from "node:assert/strict";
import { contactOf } from "./contact.ts";

test("readings are live only while both the backend and its stream are there", () => {
  assert.equal(contactOf({ backendReachable: true, connected: true }), "live");
  // Status still answers, but no reading arrives.
  assert.equal(contactOf({ backendReachable: true, connected: false }), "stream-down");
  assert.equal(contactOf({ backendReachable: false, connected: false }), "lost");
  // A socket can be dead for seconds before it notices.
  assert.equal(contactOf({ backendReachable: false, connected: true }), "lost");
  // Before the first answer nothing has been lost.
  assert.equal(contactOf({ backendReachable: null, connected: false }), "stream-down");
});
