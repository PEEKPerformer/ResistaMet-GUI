// What a view was set to, kept while the window is open: a view is unmounted
// whenever another tab is shown, and an axis set for a sample, or a path typed
// and not used yet, should still be there on the way back.

import { useState } from "react";

const kept = new Map<string, unknown>();

export function useKept<T>(name: string, first: T): [T, (next: T) => void] {
  const [value, setValue] = useState<T>(() => (kept.has(name) ? (kept.get(name) as T) : first));
  const keep = (next: T) => {
    kept.set(name, next);
    setValue(next);
  };
  return [value, keep];
}

/** The same for a few switches, of which one is changed at a time. */
export function useRemembered<T extends object>(name: string, first: T): [T, (change: Partial<T>) => void] {
  const [value, keep] = useKept(name, first);
  return [value, (change) => keep({ ...value, ...change })];
}
