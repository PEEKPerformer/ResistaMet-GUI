// The tests this operator can choose, and the checks their instruments have
// had: read when the operator is known, and again after a save or a check.

import { useEffect, useSyncExternalStore } from "react";
import type { InstrumentLog, TestList } from "../generated/tests";
import type { ApiClient } from "../lib/api";
import { reasonText } from "../lib/apiError";
import { useSession } from "./session";
import { getUi, useUi } from "./ui";

export interface TestsState {
  /** Whose list it is; null before the first answer. */
  user: string | null;
  list: TestList | null;
  problem: string | null;
  /** The logs of checks, by instrument. */
  checks: InstrumentLog[];
  /** When each saved test was last opened here (ms). */
  opened: Record<string, number>;
}

const OPENED_KEY = "resistamet.testsOpened";

function readOpened(): Record<string, number> {
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(OPENED_KEY) ?? "{}");
    return typeof stored === "object" && stored !== null ? (stored as Record<string, number>) : {};
  } catch {
    return {};
  }
}

const NONE: TestsState = { user: null, list: null, problem: null, checks: [], opened: {} };
let state: TestsState = { ...NONE, opened: readOpened() };
const listeners = new Set<() => void>();

function publish(change: Partial<TestsState>): void {
  state = { ...state, ...change };
  for (const listener of listeners) listener();
}

export function useTests(): TestsState {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => state,
  );
}

/** Read `user`'s tests. An answer for somebody who is no longer selected is
 *  dropped. */
export async function readTests(api: ApiClient, user: string): Promise<void> {
  try {
    const list = await api.tests(user);
    if (getUi().username === user) publish({ user, list, problem: null });
  } catch (reason) {
    if (getUi().username === user) publish({ user, list: state.user === user ? state.list : null, problem: reasonText(reason) });
  }
}

/** Keeps both up to date; used once, at the root. */
export function useFollowTests(api: ApiClient): void {
  const { username } = useUi();
  const { backendReachable, lastRunEnded } = useSession();
  const reachable = backendReachable !== false;
  useEffect(() => {
    if (username !== null && reachable) void readTests(api, username);
  }, [api, username, reachable]);
  useEffect(() => {
    if (username === null || !reachable) return;
    let current = true;
    // Without them the screen says nothing of checks, and nothing else is lost.
    api.instrumentChecks(username).then(({ instruments }) => current && publish({ checks: instruments }), () => undefined);
    return () => {
      current = false;
    };
  }, [api, username, reachable, lastRunEnded]);
}

export function noteOpened(id: string): void {
  const opened = { ...state.opened, [id]: Date.now() };
  try {
    localStorage.setItem(OPENED_KEY, JSON.stringify(opened));
  } catch {
    // the rail then orders them by when they were saved
  }
  publish({ opened });
}
