// A plot's log and zero switches, kept while the window is open: a view is
// unmounted whenever another tab is shown, and an axis set for a sample
// should still be set on the way back.

import { useState } from "react";

const remembered = new Map<string, unknown>();

export function useRemembered<T extends object>(key: string, initial: T): [T, (change: Partial<T>) => void] {
  const [value, setValue] = useState<T>(() => (remembered.get(key) as T | undefined) ?? initial);
  const change = (part: Partial<T>) => {
    const next = { ...value, ...part };
    remembered.set(key, next);
    setValue(next);
  };
  return [value, change];
}
