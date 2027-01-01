// The tests this operator can choose, and the checks their instruments have
// had: read when the operator is known, and again after a save or a check.

import { useEffect } from "react";
import type { InstrumentLog, TestList } from "../generated/tests";
import type { ApiClient } from "../lib/api";
import { reasonText } from "../lib/apiError.ts";
import { ReplyOrder } from "../lib/replyOrder.ts";
import { useInstrumentRecord } from "./selfTest.ts";
import { useSession } from "./session.ts";
import { keepStored, newStore, stored, useStore } from "./store.ts";
import { getUi, useUi } from "./ui.ts";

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
    const opened: unknown = JSON.parse(stored(OPENED_KEY) ?? "{}");
    return typeof opened === "object" && opened !== null ? (opened as Record<string, number>) : {};
  } catch {
    return {};
  }
}

const NONE: TestsState = { user: null, list: null, problem: null, checks: [], opened: {} };
const tests = newStore<TestsState>({ ...NONE, opened: readOpened() });
const change = (part: Partial<TestsState>): void => tests.set({ ...tests.get(), ...part });
export const getTests = tests.get;
export const useTests = () => useStore(tests);

const order = new ReplyOrder();

/** Read `user`'s tests. An answer for somebody who is no longer selected is
 *  dropped, and one from before a test was saved or taken off. */
export async function readTests(api: Pick<ApiClient, "tests">, user: string): Promise<void> {
  const ticket = order.sent();
  const wanted = () => getUi().username === user && order.accepts(ticket);
  try {
    const list = await api.tests(user);
    if (wanted()) change({ user, list, problem: null });
  } catch (reason) {
    if (wanted()) change({ user, list: tests.get().user === user ? tests.get().list : null, problem: reasonText(reason) });
  }
}

/** Keeps both up to date; used once, at the root. */
export function useFollowTests(api: ApiClient): void {
  const { username } = useUi();
  const { backendReachable, lastRunEnded } = useSession();
  // A self-test and a note are lines of the same logs.
  const record = useInstrumentRecord();
  const reachable = backendReachable !== false;
  useEffect(() => {
    if (username !== null && reachable) void readTests(api, username);
  }, [api, username, reachable]);
  useEffect(() => {
    if (username === null || !reachable) return;
    let current = true;
    // Without them the screen says nothing of checks, and nothing else is lost.
    api.instrumentChecks(username).then(({ instruments }) => current && change({ checks: instruments }), () => undefined);
    return () => {
      current = false;
    };
  }, [api, username, reachable, lastRunEnded, record]);
}

export function noteOpened(id: string): void {
  const opened = { ...tests.get().opened, [id]: Date.now() };
  keepStored(OPENED_KEY, JSON.stringify(opened));
  change({ opened });
}
