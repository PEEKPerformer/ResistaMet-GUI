// Asking who is at an address: by itself once, when the window opens, then from
// the lamp and from Settings. One at a time, and what came of the last one.

import type { ConnectionDiagnosis, InstrumentInfo, SessionStatus } from "../generated/session";
import type { ApiClient } from "../lib/api";
import { setIdentifiedInstrument } from "./session.ts";
import { newStore, useStore } from "./store.ts";

export interface InstrumentAsk {
  asking: boolean;
  /** Why the last one had no answer. */
  failed: { address: string; reason: unknown; at: number } | null;
  /** What the backend has to say of what did answer: it is no SourceMeter. */
  oddity: ConnectionDiagnosis | null;
}

interface Wiring {
  visa_library: string;
  gpib_interface: string;
}

export type AskClient = Pick<ApiClient, "identify" | "status">;

const last = newStore<InstrumentAsk>({ asking: false, failed: null, oddity: null });
export const getInstrumentAsk = last.get;
export const useInstrumentAsk = () => useStore(last);

/** The one that is out, and the one that waits for it to be over. */
let out: Promise<boolean> | null = null;
let after: Promise<boolean> | null = null;

/** Whether something answered. The address is asked the way this PC reaches its
 *  instrument, or as `wiring` has it. */
export async function askInstrument(api: AskClient, address: string, wiring?: Wiring): Promise<boolean> {
  if (out !== null) return false;
  out = ask(api, address, wiring);
  try {
    return await out;
  } finally {
    out = null;
  }
}

/** For somebody who wants to know what is so now: an answer that is on its way
 *  can be from before that. Then it is asked once more, however often this is. */
export function askInstrumentNow(api: AskClient, address: string): Promise<boolean> {
  if (out === null) return askInstrument(api, address);
  after ??= out.then(() => {
    after = null;
    return askInstrument(api, address);
  });
  return after;
}

async function ask(api: AskClient, address: string, wiring?: Wiring): Promise<boolean> {
  last.set({ asking: true, failed: null, oddity: null });
  // What came of it is in the status as well: that nobody is being asked any
  // more, and an output that was found on, or was in doubt and is off.
  const over = async (came: Partial<InstrumentAsk>) => {
    await api.status().catch(() => undefined);
    last.set({ asking: false, failed: null, oddity: null, ...came });
  };
  try {
    const reply = await api.identify(address, wiring?.visa_library, wiring?.gpib_interface);
    setIdentifiedInstrument(reply);
    await over({ oddity: reply.diagnosis });
    return true;
  } catch (reason) {
    await over({ failed: { address, reason, at: Date.now() } });
    return false;
  }
}

/** What was said of the last one has been read. */
export function forgetInstrumentAsk(): void {
  if (!last.get().asking) last.set({ asking: false, failed: null, oddity: null });
}

/** Whether the window may ask unbidden: the instrument is nobody's, nothing has
 *  answered yet, and no output is in doubt, which asking would turn off. */
export function mayAskAtStart(status: Pick<SessionStatus, "state" | "output_may_be_on">, instrument: InstrumentInfo | null): boolean {
  return status.state === "idle" && instrument === null && (status.output_may_be_on ?? []).length === 0;
}
