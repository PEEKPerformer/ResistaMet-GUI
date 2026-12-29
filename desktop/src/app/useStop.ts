// Stop. It waits for nothing, is never off, and is sent whether or not this
// window knows of a run: the backend takes it at any time, and what this
// window knows may be old.
//
// Pressed while nothing runs it asks the instrument, as Connect does: somebody
// who presses Stop wants the output off, and a hand at the front panel may have
// turned it on since it was last read. One that is on is then an alarm with the
// key that turns it off (incidents/OutputLeftOn.tsx).

import { useCallback, useEffect, useState } from "react";
import { reasonText } from "../lib/apiError";
import { usedElsewhere } from "../lib/runState";
import { askInstrumentNow } from "../state/instrumentAsk";
import { getSessionSnapshot } from "../state/session";
import { noteStop } from "../state/startOrStop";
import { useApi } from "./AppContext";

/** How long it is said that there was nothing to stop. */
const SAID_MS = 4000;

export interface Stop {
  /** Sent and not yet answered. */
  asked: boolean;
  /** The last one found nothing to stop, a moment ago: "asking" while the
   *  instrument is asked for it. */
  idle: "asking" | "said" | null;
  /** Why the last one did not get through. */
  error: string | null;
  send: () => void;
  /** The run it was about is over. */
  forget: () => void;
}

/** `address`: where the instrument is; null while the settings are not read. */
export function useStop(address: string | null): Stop {
  const api = useApi();
  const [asked, setAsked] = useState(false);
  const [idle, setIdle] = useState<Stop["idle"]>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (idle !== "said") return;
    const timer = setTimeout(() => setIdle(null), SAID_MS);
    return () => clearTimeout(timer);
  }, [idle]);
  const send = useCallback(() => {
    noteStop();
    const going = getSessionSnapshot().status?.state !== "idle";
    setAsked(true);
    setIdle(null);
    setError(null);
    api
      .stop()
      .then((status) => {
        if (going || status.state !== "idle") return;
        // Another ResistaMet's instrument, and its output, are not ours to ask.
        if (address === null || usedElsewhere(status, address) !== null) return setIdle("said");
        setIdle("asking");
        void askInstrumentNow(api, address).then(() => setIdle("said"));
      })
      .catch((e: unknown) => setError(reasonText(e)))
      .finally(() => setAsked(false));
  }, [api, address]);
  const forget = useCallback(() => setError(null), []);
  return { asked, idle, error, send, forget };
}
