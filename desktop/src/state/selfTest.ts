// The self-test of the instrument, and the record of it: read when somebody
// has answered, and followed while a test is going, whatever view is open.

import { useEffect } from "react";
import type { InstrumentRecord, SelfTestState } from "../generated/self_test";
import type { ApiClient } from "../lib/api";
import { resistorFrom, type Resistor } from "../lib/selfTest.ts";
import { askInstrument } from "./instrumentAsk.ts";
import { useProfileRevision } from "./profileRevision.ts";
import { useSession } from "./session.ts";
import { newKeptStore, newStore, useStore } from "./store.ts";
import { useUi } from "./ui.ts";

/** How often a test that is going is asked how far it is. */
const EVERY_MS = 500;

const record = newStore<InstrumentRecord | null>(null);
export const setInstrumentRecord = record.set;
export const useInstrumentRecord = () => useStore(record);

const state = newStore<SelfTestState | null>(null);
export const setSelfTest = state.set;
export const useSelfTest = () => useStore(state);

/** The resistor of last time, on this PC. */
const resistor = newKeptStore<Resistor>("resistamet.resistor", resistorFrom);
export const setResistor = resistor.set;
export const useResistor = () => useStore(resistor);

/** Keeps both up to date; used once, at the root. */
export function useFollowSelfTest(api: ApiClient): void {
  const { username } = useUi();
  const { backendReachable, instrument, status, lastRunEnded } = useSession();
  const reachable = backendReachable !== false;
  const running = useSelfTest()?.running === true;
  const going = running || status?.state === "self_testing";
  const idn = instrument?.idn ?? null;
  // The data folder, with the log in it, is a setting.
  const revision = useProfileRevision();

  useEffect(() => {
    if (!reachable) return;
    let current = true;
    const look = async () => {
      // Without an answer it is asked again, or not at all once nothing is going.
      const now = await api.selfTest().catch(() => null);
      if (current && now !== null) state.set(now);
    };
    void look();
    if (!going) return () => void (current = false);
    const timer = setInterval(() => void look(), EVERY_MS);
    return () => {
      current = false;
      clearInterval(timer);
      // It turned the output on and off: what the lamp says is asked anew.
      if (instrument) void askInstrument(api, instrument.address);
    };
    // The instrument is the one that was there when it began.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, reachable, going, idn]);

  useEffect(() => {
    if (username === null || !reachable || going) return;
    let current = true;
    api.instrumentRecord(username).then((found) => current && record.set(found), () => undefined);
    return () => void (current = false);
  }, [api, username, reachable, going, idn, lastRunEnded, revision]);
}
