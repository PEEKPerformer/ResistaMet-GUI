import { test } from "node:test";
import assert from "node:assert/strict";
import { sendText } from "./sendText.ts";

/** A field with `text` in it, and an answer that the test gives. */
function field(text: string) {
  let now = text;
  const set = (next: (was: string) => string) => void (now = next(now));
  let answer = (_: Error | null): void => undefined;
  const sent = sendText(text, set, () => new Promise<void>((resolve, reject) => (answer = (refusal) => (refusal ? reject(refusal) : resolve()))));
  return { text: () => now, type: (more: string) => set((was) => was + more), answer: (refusal: Error | null) => (answer(refusal), sent) };
}

test("the next entry can be typed before the last one is answered", async () => {
  const strain = field("1");
  strain.type("2");
  await strain.answer(null);
  assert.equal(strain.text(), "2");
});

test("a refused entry is in the field again, unless the next has been begun", async () => {
  const strain = field("1");
  assert.equal(strain.text(), "");
  await assert.rejects(strain.answer(new Error("no run in progress")), /no run/);
  assert.equal(strain.text(), "1");
  const next = field("1");
  next.type("2");
  await assert.rejects(next.answer(new Error("no run in progress")));
  assert.equal(next.text(), "2");
});
