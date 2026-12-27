import { test } from "node:test";
import assert from "node:assert/strict";
import { isLetterKey, type KeyPress } from "./letterKey.ts";

const press = (over: Partial<KeyPress> = {}): KeyPress => ({
  key: "m", metaKey: false, ctrlKey: false, altKey: false, repeat: false, targetTag: "BODY", ...over,
});

test("the letter alone counts, in either case, and no other letter", () => {
  assert.equal(isLetterKey(press(), "m"), true);
  assert.equal(isLetterKey(press({ key: "M" }), "m"), true);
  assert.equal(isLetterKey(press({ key: "l" }), "l"), true);
  assert.equal(isLetterKey(press({ key: "n" }), "m"), false);
});

test("a shortcut, a held key and typing in a field do not", () => {
  assert.equal(isLetterKey(press({ metaKey: true }), "m"), false);
  assert.equal(isLetterKey(press({ ctrlKey: true }), "m"), false);
  assert.equal(isLetterKey(press({ altKey: true }), "m"), false);
  assert.equal(isLetterKey(press({ repeat: true }), "m"), false);
  assert.equal(isLetterKey(press({ targetTag: "INPUT" }), "m"), false);
});
