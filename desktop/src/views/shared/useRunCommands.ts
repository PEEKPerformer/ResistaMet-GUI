// What a view's run buttons do: send the command, and keep the backend's
// refusal for the view to show.

import { useState } from "react";
import { reasonText } from "../../lib/apiError";

export interface RunCommands {
  /** A command is out and not yet answered. */
  busy: boolean;
  /** Why the last command was refused. */
  error: string | null;
  send: (command: () => Promise<unknown>) => Promise<void>;
}

export function useRunCommands(): RunCommands {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const send = async (command: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await command();
    } catch (e) {
      setError(reasonText(e));
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, send };
}
