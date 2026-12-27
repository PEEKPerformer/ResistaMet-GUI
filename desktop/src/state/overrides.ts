// The tab values: what an operator has dialled in per screen, a mode's or a
// named test's, on top of what it starts from (lib/overridesModel.ts). A small
// store, so that going to another screen and back does not lose them, and
// persisted to localStorage so that a restart does not either.
//
// They belong to the operator. The lab PC is shared, and the next person to
// pick their name must get their own currents and compliance limits, not the
// ones left on the tab.

import { useSyncExternalStore } from "react";
import { followingProfile, readTabs, readUntracked, resetToProfile, tabOf, withEdit, withoutEdit, type AllTabs, type Overrides } from "../lib/overridesModel";
import { getUi, useUi } from "./ui";

const STORAGE_KEY = "resistamet.overrides.v3";
/** Values without the record of which were edited. The store before that was
 *  keyed by mode alone; its values are nobody's in particular, so it is not
 *  read. */
const UNTRACKED_KEY = "resistamet.overrides.v2";

function load(): AllTabs {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    return stored !== null ? readTabs(stored) : readUntracked(localStorage.getItem(UNTRACKED_KEY));
  } catch {
    return {};
  }
}

let all: AllTabs = load();
const listeners = new Set<() => void>();

function publish(next: AllTabs): void {
  if (next === all) return;
  all = next;
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  } catch {
    // fine
  }
  for (const listener of listeners) listener();
}

const EMPTY: Overrides = {};

/** The selected operator's values on a tab; follows a change of operator. */
export function useOverrides(tab: string): Overrides {
  const user = useUi().username ?? "";
  const snapshot = () => tabOf(all, user, tab)?.values ?? EMPTY;
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    snapshot,
    snapshot,
  );
}

/** Every operator's values on every tab, for Settings to name them. */
export function useAllTabs(): AllTabs {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => all,
  );
}

/** Let a tab follow the profile again in one setting, which has `value`. */
export function giveBack(tab: string, key: string, value: unknown): void {
  publish(withoutEdit(all, getUi().username ?? "", tab, key, value));
}

/** The selected operator changed a value on a tab. */
export function setOverride(tab: string, key: string, value: unknown): void {
  publish(withEdit(all, getUi().username ?? "", tab, key, value));
}

/** `username`'s profile was read. The name is whose profile it is, not who is
 *  selected: that may have changed while the request was out. */
export function followProfile(tab: string, keys: readonly string[], profile: Overrides, username: string): void {
  publish(followingProfile(all, username, tab, keys, profile));
}

/** Drop what was dialled in on this tab. */
export function resetOverrides(tab: string, keys: readonly string[], profile: Overrides, username: string): void {
  publish(resetToProfile(all, username, tab, keys, profile));
}
