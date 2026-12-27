// The tab values: what an operator has dialled in per mode, on top of their
// profile (lib/overridesModel.ts). The PySide6 app keeps these in the widgets;
// here they are a small store so switching modes and back does not lose them,
// persisted to localStorage so a restart does not either.
//
// They belong to the operator. The lab PC is shared, and the next person to
// pick their name must get their own currents and compliance limits, not the
// ones left on the tab.

import { useSyncExternalStore } from "react";
import type { Mode } from "../generated/settings";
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

/** The selected operator's values for a mode; follows a change of operator. */
export function useOverrides(mode: Mode): Overrides {
  const user = useUi().username ?? "";
  const snapshot = () => tabOf(all, user, mode)?.values ?? EMPTY;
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
export function giveBack(mode: Mode, key: string, value: unknown): void {
  publish(withoutEdit(all, getUi().username ?? "", mode, key, value));
}

/** The selected operator changed a value on a tab. */
export function setOverride(mode: Mode, key: string, value: unknown): void {
  publish(withEdit(all, getUi().username ?? "", mode, key, value));
}

/** `username`'s profile was read. The name is whose profile it is, not who is
 *  selected: that may have changed while the request was out. */
export function followProfile(mode: Mode, keys: readonly string[], profile: Overrides, username: string): void {
  publish(followingProfile(all, username, mode, keys, profile));
}

/** Drop what was dialled in for this mode. */
export function resetOverrides(mode: Mode, keys: readonly string[], profile: Overrides, username: string): void {
  publish(resetToProfile(all, username, mode, keys, profile));
}
