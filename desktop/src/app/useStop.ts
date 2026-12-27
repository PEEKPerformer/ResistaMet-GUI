// Stop. It waits for nothing, is never off, and is sent whether or not this
// window knows of a run: the backend takes it at any time, and what this
// window knows may be old.

import { useCallback, useState } from "react";
import { reasonText } from "../lib/apiError";
import { useApi } from "./AppContext";

export interface Stop {
  /** Sent and not yet answered. */
  asked: boolean;
  /** Why the last one did not get through. */
  error: string | null;
  send: () => void;
}

export function useStop(): Stop {
  const api = useApi();
  const [asked, setAsked] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const send = useCallback(() => {
    setAsked(true);
    setError(null);
    api
      .stop()
      .catch((e: unknown) => setError(reasonText(e)))
      .finally(() => setAsked(false));
  }, [api]);
  return { asked, error, send };
}
