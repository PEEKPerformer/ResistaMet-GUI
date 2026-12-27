// The tab values as data: per operator and mode, what is on the tab and which
// of it the operator put there. Everything else on a tab is the profile's and
// follows it. state/overrides.ts holds one of these and persists it.

export type Overrides = Record<string, unknown>;

export interface Tab {
  /** Every value on the tab, as a run started from it would send them. */
  values: Overrides;
  /** The keys the operator changed here. Null when not known: a tab stored
   *  before this was kept, settled by the next profile read. */
  edited: readonly string[] | null;
}

/** Operator, then mode. One operator's test current is not another's. */
export type AllTabs = Record<string, Record<string, Tab>>;

export function tabOf(all: AllTabs, user: string, mode: string): Tab | undefined {
  return all[user]?.[mode];
}

function withTab(all: AllTabs, user: string, mode: string, tab: Tab): AllTabs {
  return { ...all, [user]: { ...(all[user] ?? {}), [mode]: tab } };
}

/** The operator set one value. It is theirs from now on, also when it equals
 *  the profile's: they said this number, and a later edit of the profile
 *  must not change it under them. */
export function withEdit(all: AllTabs, user: string, mode: string, key: string, value: unknown): AllTabs {
  const tab = tabOf(all, user, mode) ?? { values: {}, edited: [] };
  if (tab.values[key] === value && tab.edited?.includes(key)) return all;
  return withTab(all, user, mode, {
    values: { ...tab.values, [key]: value },
    edited: tab.edited === null || tab.edited.includes(key) ? tab.edited : [...tab.edited, key],
  });
}

export const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/** The profile was read: everything the operator did not change takes its
 *  value. `keys` are the settings the tab has; anything else stored for it is
 *  from another version, and the backend would refuse it. The same object
 *  back when nothing changes. */
export function followingProfile(all: AllTabs, user: string, mode: string, keys: readonly string[], profile: Overrides): AllTabs {
  const tab = tabOf(all, user, mode) ?? { values: {}, edited: [] };
  const known = keys.filter((key) => key in profile);
  // Not known which values were typed: any that differ from the profile may
  // have been, and none is changed.
  const edited = tab.edited ?? known.filter((key) => key in tab.values && !same(tab.values[key], profile[key]));
  const values: Overrides = {};
  for (const key of keys) {
    if (key in profile && !edited.includes(key)) values[key] = profile[key];
    else if (key in tab.values) values[key] = tab.values[key];
  }
  if (tab.edited !== null && same(values, tab.values) && tabOf(all, user, mode)) return all;
  return withTab(all, user, mode, { values, edited });
}

/** One value given back to the profile, which has `value`. */
export function withoutEdit(all: AllTabs, user: string, mode: string, key: string, value: unknown): AllTabs {
  const tab = tabOf(all, user, mode);
  if (tab === undefined) return all;
  return withTab(all, user, mode, { values: { ...tab.values, [key]: value }, edited: (tab.edited ?? []).filter((edited) => edited !== key) });
}

/** How many values on the tab are not the profile's. */
export function changedCount(values: Overrides, profile: Overrides): number {
  return Object.keys(values).filter((key) => key in profile && !same(values[key], profile[key])).length;
}

/** The tab put back to the operator's profile. */
export function resetToProfile(all: AllTabs, user: string, mode: string, keys: readonly string[], profile: Overrides): AllTabs {
  return followingProfile(withTab(all, user, mode, { values: {}, edited: [] }), user, mode, keys, profile);
}

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

/** What was read from storage. `readTab` makes a tab of one stored entry, or
 *  drops it with null. */
function readAll(text: string | null, readTab: (entry: Record<string, unknown>) => Tab | null): AllTabs {
  let parsed: unknown = null;
  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    // unreadable: as if nothing was stored
  }
  const all: AllTabs = {};
  if (!isRecord(parsed)) return all;
  for (const [user, modes] of Object.entries(parsed)) {
    if (!isRecord(modes)) continue;
    const kept: Record<string, Tab> = {};
    for (const [mode, entry] of Object.entries(modes)) {
      const tab = isRecord(entry) ? readTab(entry) : null;
      if (tab !== null) kept[mode] = tab;
    }
    all[user] = kept;
  }
  return all;
}

export function readTabs(text: string | null): AllTabs {
  return readAll(text, ({ values, edited }) => {
    if (!isRecord(values)) return null;
    return { values, edited: Array.isArray(edited) ? edited.filter((key) => typeof key === "string") : null };
  });
}

/** The store before edits were tracked: the values alone. */
export function readUntracked(text: string | null): AllTabs {
  return readAll(text, (values) => ({ values, edited: null }));
}
