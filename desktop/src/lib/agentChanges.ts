// What AI agents have changed in the operators' profiles, kept until the
// operator it concerns has seen it: a run started without knowing would use a
// setting nobody at the bench chose. Kept over a restart of the app, because
// the backend's memory of it is not.

import type { ProfileChangedPayload } from "../generated/events";

export interface AgentChange {
  section: string;
  key: string;
  /** Before the first change not seen, and now. */
  was: unknown;
  now: unknown;
}

interface Unseen {
  created: boolean;
  changes: AgentChange[];
}

export interface AgentChanges {
  /** By operator. */
  unseen: Readonly<Record<string, Unseen>>;
  /** The time of the last event taken in (s). The stream repeats its history
   *  after a reload. */
  upTo: number;
}

export const NO_CHANGES: AgentChanges = { unseen: {}, upTo: 0 };

export function changed(state: AgentChanges, { username, created = false, changes = [] }: ProfileChangedPayload, t: number): AgentChanges {
  if (t <= state.upTo) return state;
  const before = state.unseen[username] ?? { created: false, changes: [] };
  const merged = [...before.changes];
  for (const { section, key, old, new: now } of changes) {
    const at = merged.findIndex((c) => c.section === section && c.key === key);
    if (at === -1) merged.push({ section, key, was: old, now });
    else merged[at] = { ...merged[at]!, now };
  }
  // Changed and changed back is nothing to look at.
  const left = merged.filter(({ was, now }) => JSON.stringify(was ?? null) !== JSON.stringify(now ?? null));
  const next: Unseen = { created: before.created || created, changes: left };
  const { [username]: _, ...others } = state.unseen;
  return { unseen: next.created || left.length > 0 ? { ...others, [username]: next } : others, upTo: t };
}

export function seen(state: AgentChanges, username: string): AgentChanges {
  if (!(username in state.unseen)) return state;
  const { [username]: _, ...others } = state.unseen;
  return { ...state, unseen: others };
}

export function readChanges(text: string | null): AgentChanges {
  try {
    const stored = JSON.parse(text ?? "null") as Partial<AgentChanges> | null;
    if (typeof stored?.upTo !== "number" || typeof stored.unseen !== "object") return NO_CHANGES;
    return { unseen: stored.unseen, upTo: stored.upTo };
  } catch {
    return NO_CHANGES;
  }
}
