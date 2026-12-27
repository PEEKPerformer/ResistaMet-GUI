import { test } from "node:test";
import assert from "node:assert/strict";
import { MAX_MARK_LENGTH, markLabel } from "./markLabel.ts";

test("a label written after the fact says which mark it is for", () => {
  assert.equal(markLabel("tip lifted", 12.3456), "tip lifted (mark at 12.346 s)");
});

test("a label that catches its mark before the row is written needs no reference", () => {
  // Marks waiting for the same row are written into it together.
  assert.equal(markLabel("  tip\tlifted\n", null), "tip lifted");
});

test("nothing typed is nothing to send", () => {
  assert.equal(markLabel(" \n", 1), null);
});

test("a long label is cut, never the time it refers to", () => {
  // The backend refuses more than 80 characters.
  const label = markLabel("x".repeat(200), 86399.1234)!;
  assert.equal(label.length, MAX_MARK_LENGTH);
  assert.ok(label.endsWith("x (mark at 86399.123 s)"));
});
