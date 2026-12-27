import { test } from "node:test";
import assert from "node:assert/strict";
import { followTheme, type DarkQuery } from "./theme.ts";

/** The system's dark setting, and whoever is listening to it. */
function system(dark: boolean) {
  const listeners = new Set<() => void>();
  const query: DarkQuery = {
    matches: dark,
    addEventListener: (_type, listener) => void listeners.add(listener),
    removeEventListener: (_type, listener) => void listeners.delete(listener),
  };
  const change = (next: boolean) => {
    (query as { matches: boolean }).matches = next;
    for (const listener of listeners) listener();
  };
  return { query, change };
}

test("following the system goes on after the window has opened", () => {
  const { query, change } = system(false);
  const shown: string[] = [];
  const stop = followTheme("system", query, (theme) => shown.push(theme));
  change(true);
  change(false);
  stop();
  change(true);
  assert.deepEqual(shown, ["light", "dark", "light"]);
});

test("a chosen theme does not move with the system", () => {
  const { query, change } = system(false);
  const shown: string[] = [];
  followTheme("dark", query, (theme) => shown.push(theme));
  change(true);
  change(false);
  assert.deepEqual(shown, ["dark"]);
});
