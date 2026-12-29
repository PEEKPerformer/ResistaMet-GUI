// The tab values: what an operator has dialled in per screen, a mode's or a
// named test's, on top of what it starts from (lib/overridesModel.ts). A small
// store, so that going to another screen and back does not lose them, and
// persisted to localStorage so that a restart does not either.
//
// They belong to the operator. The lab PC is shared, and the next person to
// pick their name must get their own currents and compliance limits, not the
// ones left on the tab.

import { followingProfile, readTabs, readUntracked, resetToProfile, same, tabOf, withEdit, withoutEdit, type AllTabs, type Overrides } from "../lib/overridesModel.ts";
import { newKeptStore, stored, useStore, useStorePart } from "./store.ts";
import { getUi, useUi } from "./ui.ts";

const STORAGE_KEY = "resistamet.overrides.v3";
/** Values without the record of which were edited. The store before that was
 *  keyed by mode alone; its values are nobody's in particular, so it is not
 *  read. */
const UNTRACKED_KEY = "resistamet.overrides.v2";

const tabs = newKeptStore<AllTabs>(STORAGE_KEY, (text) => (text !== null ? readTabs(text) : readUntracked(stored(UNTRACKED_KEY))));

const EMPTY: Overrides = {};

/** The selected operator's values on a tab; follows a change of operator. */
export function useOverrides(tab: string): Overrides {
  const user = useUi().username ?? "";
  return useStorePart(tabs, () => overridesOf(user, tab));
}

/** Every operator's values on every tab, for Settings to name them. */
export const useAllTabs = () => useStore(tabs);

/** Let a tab follow the profile again in one setting, which has `value`. */
export function giveBack(tab: string, key: string, value: unknown): void {
  tabs.set(withoutEdit(tabs.get(), getUi().username ?? "", tab, key, value));
}

/** The selected operator changed a value on a tab; or `username` did, who may
 *  not be selected any more. */
export function setOverride(tab: string, key: string, value: unknown, username = getUi().username ?? ""): void {
  tabs.set(withEdit(tabs.get(), username, tab, key, value));
}

/** An operator's values on a tab. */
export const overridesOf = (username: string, tab: string): Overrides => tabOf(tabs.get(), username, tab)?.values ?? EMPTY;

/** `username`'s profile was read. The name is whose profile it is, not who is
 *  selected: that may have changed while the request was out. */
export function followProfile(tab: string, keys: readonly string[], profile: Overrides, username: string): void {
  tabs.set(followingProfile(tabs.get(), username, tab, keys, profile));
}

/** Drop what was dialled in on this tab. */
export function resetOverrides(tab: string, keys: readonly string[], profile: Overrides, username: string): void {
  tabs.set(resetToProfile(tabs.get(), username, tab, keys, profile));
}

/** A tab's values are in a saved test now. What has been changed on it since
 *  they were sent, `saved`, is not. */
export function savedOverrides(tab: string, saved: Overrides, profile: Overrides, username: string): void {
  const since = Object.entries(overridesOf(username, tab)).filter(([key, value]) => !same(value, saved[key]));
  resetOverrides(tab, Object.keys(saved), profile, username);
  for (const [key, value] of since) setOverride(tab, key, value, username);
}
