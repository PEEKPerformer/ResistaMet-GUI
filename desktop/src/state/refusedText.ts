// Text the operator typed that a field refused and still shows. The value in
// force is another one, so a run started now, or a Save, would use a number
// that is not the one on screen.

import { useSyncExternalStore } from "react";

/** What the field belongs to: the next run, or the profile being edited. */
export type RefusalScope = "run" | "profile";

export interface RefusedText {
  scope: RefusalScope;
  /** What the screen calls the field. */
  label: string;
  reason: string;
}

let byField: ReadonlyMap<string, RefusedText> = new Map();
let byScope: Record<RefusalScope, RefusedText[]> = { run: [], profile: [] };
const listeners = new Set<() => void>();

/** `field` is any id the field keeps for as long as it is on screen. */
export function setRefused(field: string, refused: RefusedText | null): void {
  if (refused === null && !byField.has(field)) return;
  const next = new Map(byField);
  if (refused === null) next.delete(field);
  else next.set(field, refused);
  byField = next;
  const all = [...next.values()];
  byScope = { run: all.filter((r) => r.scope === "run"), profile: all.filter((r) => r.scope === "profile") };
  for (const listener of listeners) listener();
}

export function getRefused(scope: RefusalScope): RefusedText[] {
  return byScope[scope];
}

export function useRefused(scope: RefusalScope): RefusedText[] {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => getRefused(scope),
  );
}
