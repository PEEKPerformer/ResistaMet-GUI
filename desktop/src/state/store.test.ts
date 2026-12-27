import { test } from "node:test";
import assert from "node:assert/strict";
import { newKeptStore, newStore } from "./store.ts";

/** What the browser's storage would hold; null: there is no storage. */
function withStorage(held: Map<string, string> | null): void {
  const localStorage = held && { getItem: (key: string) => held.get(key) ?? null, setItem: (key: string, text: string) => void held.set(key, text) };
  Object.defineProperty(globalThis, "localStorage", { value: localStorage, configurable: true });
}

test("who follows a store is told of another value, once, until they stop", () => {
  const store = newStore("a");
  const told: string[] = [];
  const stop = store.follow(() => told.push(store.get()));
  for (const next of ["a", "b", "b", "c"]) store.set(next);
  stop();
  store.set("d");
  assert.deepEqual(told, ["b", "c"]);
});

test("a kept store starts from what was kept, and from nothing when that cannot be read", () => {
  const held = new Map([["good", "[1]"], ["cut off", "[1"]]);
  withStorage(held);
  const read = (text: string | null): number[] => (text === null ? [] : JSON.parse(text));
  assert.deepEqual([newKeptStore("good", read).get(), newKeptStore("cut off", read).get()], [[1], []]);
  newKeptStore("good", read).set([1, 2]);
  assert.equal(held.get("good"), "[1,2]");
});

test("without storage a kept store works for as long as the window is open", () => {
  withStorage(null);
  const store = newKeptStore("any", (text) => text ?? "none");
  assert.equal(store.get(), "none");
  store.set("some");
  assert.equal(store.get(), "some");
});
