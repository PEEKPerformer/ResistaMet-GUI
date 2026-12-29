// Stop. It waits for nothing, is never off, and is sent whether or not this
// window knows of a run: the backend takes it at any time, and what this
// window knows may be old.

import { useCallback, useEffect, useState } from "react";
import { reasonText } from "../lib/apiError";
import { getSessionSnapshot } from "../state/session";
import { useApi } from "./AppContext";

/** How long it is said that there was nothing to stop. */
const SAID_MS = 4000;

export interface Stop {
  /** Sent and not yet answered. */
  asked: boolean;
  /** The last one found nothing to stop, a moment ago. */
  idle: boolean;
  /** Why the last one did not get through. */
  error: string | null;
  send: () => void;
  /** The run it was about is over. */
  forget: () => void;
}

export function useStop(): Stop {
  const api = useApi();
  const [asked, setAsked] = useState(false);
  const [idle, setIdle] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!idle) return;
    const timer = setTimeout(() => setIdle(false), SAID_MS);
    return () => clearTimeout(timer);
  }, [idle]);
  const send = useCallback(() => {
    const going = getSessionSnapshot().status?.state !== "idle";
    setAsked(true);
    setIdle(false);
    setError(null);
    api
      .stop()
      .then(({ state }) => setIdle(!going && state === "idle"))
      .catch((e: unknown) => setError(reasonText(e)))
      .finally(() => setAsked(false));
  }, [api]);
  const forget = useCallback(() => setError(null), []);
  return { asked, idle, error, send, forget };
}
