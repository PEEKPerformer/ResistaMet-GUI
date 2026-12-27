import { test } from "node:test";
import assert from "node:assert/strict";
import { viewIndexForKey } from "./viewKeys.ts";

const press = (code: string, over = {}) => ({ code, ctrlKey: true, metaKey: false, altKey: false, shiftKey: false, ...over });

test("Ctrl or Cmd and a digit is a place in the rail", () => {
  assert.equal(viewIndexForKey(press("Digit1"), 7), 0);
  assert.equal(viewIndexForKey(press("Digit7"), 7), 6);
  assert.equal(viewIndexForKey(press("Digit3", { ctrlKey: false, metaKey: true }), 7), 2);
  // By the key's place: on a French keyboard the digits need Shift.
  assert.equal(viewIndexForKey(press("Numpad2"), 7), 1);
});

test("a digit alone, a digit past the last view and other shortcuts are not", () => {
  assert.equal(viewIndexForKey(press("Digit1", { ctrlKey: false }), 7), null);
  assert.equal(viewIndexForKey(press("Digit8"), 7), null);
  assert.equal(viewIndexForKey(press("Digit0"), 7), null);
  assert.equal(viewIndexForKey(press("KeyA"), 7), null);
  // Alt with Ctrl is AltGr, which types a character.
  assert.equal(viewIndexForKey(press("Digit2", { altKey: true }), 7), null);
  assert.equal(viewIndexForKey(press("Digit2", { shiftKey: true }), 7), null);
});
