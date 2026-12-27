// A value outside React, and the hook with which a component follows it.

import { useSyncExternalStore } from "react";

interface Store<T> {
  get: () => T;
  /** Tells whoever follows it, unless it is the value it has. */
  set: (next: T) => void;
  /** Returns how to stop. */
  follow: (told: () => void) => () => void;
}

/** `keep` puts each new value where it outlives the window. */
export function newStore<T>(first: T, keep?: (value: T) => void): Store<T> {
  let value = first;
  const followers = new Set<() => void>();
  return {
    get: () => value,
    set: (next) => {
      if (Object.is(next, value)) return;
      value = next;
      keep?.(next);
      for (const told of followers) told();
    },
    follow: (told) => {
      followers.add(told);
      return () => followers.delete(told);
    },
  };
}

/** One that this PC's browser storage keeps under `key`. `read` gets null when
 *  there is nothing in there, or nothing it could read. */
export function newKeptStore<T>(key: string, read: (text: string | null) => T, write: (value: T) => string = JSON.stringify): Store<T> {
  let first: T;
  try {
    first = read(stored(key));
  } catch {
    first = read(null);
  }
  return newStore(first, (value) => keepStored(key, write(value)));
}

export const useStore = <T>(store: Store<T>): T => useSyncExternalStore(store.follow, store.get);

/** A part of it, which must be the same one for as long as the value is. */
export const useStorePart = <T, Part>(store: Store<T>, part: (value: T) => Part): Part => useSyncExternalStore(store.follow, () => part(store.get()));

// "session" storage lasts over a reload, "local" over a restart. Either can be
// full or switched off: what it should have kept then goes with the window.

const storage = (lasts: "local" | "session"): Storage => (lasts === "local" ? localStorage : sessionStorage);

export function stored(key: string, lasts: "local" | "session" = "local"): string | null {
  try {
    return storage(lasts).getItem(key);
  } catch {
    return null;
  }
}

/** Null takes it out. */
export function keepStored(key: string, text: string | null, lasts: "local" | "session" = "local"): void {
  try {
    if (text === null) storage(lasts).removeItem(key);
    else storage(lasts).setItem(key, text);
  } catch {
    // see above
  }
}
