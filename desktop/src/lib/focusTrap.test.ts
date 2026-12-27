import { test } from "node:test";
import assert from "node:assert/strict";
import { CONTAINER, trappedTabStop } from "./focusTrap.ts";

test("Tab goes round the dialog's stops, either way, and never out", () => {
  const round = (backwards: boolean) => {
    const visited = [0];
    for (let i = 0; i < 3; i += 1) visited.push(trappedTabStop(3, visited.at(-1)!, backwards));
    return visited;
  };
  assert.deepEqual(round(false), [0, 1, 2, 0]);
  assert.deepEqual(round(true), [0, 2, 1, 0]);
});

test("from the dialog itself or from behind it, Tab enters at an end", () => {
  assert.equal(trappedTabStop(3, -1, false), 0);
  assert.equal(trappedTabStop(3, -1, true), 2);
});

test("a single tab stop keeps focus", () => {
  assert.equal(trappedTabStop(1, 0, false), 0);
  assert.equal(trappedTabStop(1, 0, true), 0);
});

test("a dialog with no tab stop holds focus itself", () => {
  assert.equal(trappedTabStop(0, -1, false), CONTAINER);
  assert.equal(trappedTabStop(0, -1, true), CONTAINER);
});
