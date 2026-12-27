// Text the operator typed that a field refused and still shows. The value in
// force is another one, so a run started now, or a Save, would use a number
// that is not the one on screen.

import { newStore, useStorePart } from "./store.ts";

/** What the field belongs to: the next run, or the profile being edited. */
export type RefusalScope = "run" | "profile";

interface RefusedText {
  scope: RefusalScope;
  /** What the screen calls the field. */
  label: string;
  reason: string;
}

const refusals = newStore<{ byField: ReadonlyMap<string, RefusedText>; byScope: Record<RefusalScope, RefusedText[]> }>({ byField: new Map(), byScope: { run: [], profile: [] } });

/** `field` is any id the field keeps for as long as it is on screen. */
export function setRefused(field: string, refused: RefusedText | null): void {
  const { byField } = refusals.get();
  if (refused === null && !byField.has(field)) return;
  const next = new Map(byField);
  if (refused === null) next.delete(field);
  else next.set(field, refused);
  const all = [...next.values()];
  refusals.set({ byField: next, byScope: { run: all.filter((r) => r.scope === "run"), profile: all.filter((r) => r.scope === "profile") } });
}

export const getRefused = (scope: RefusalScope): RefusedText[] => refusals.get().byScope[scope];
export const useRefused = (scope: RefusalScope) => useStorePart(refusals, ({ byScope }) => byScope[scope]);
