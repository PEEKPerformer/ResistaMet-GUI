// What the run buttons do: send the command, and keep the backend's refusal
// to show beside them. Stop is not among them, because nothing here may hold
// it up (useStop.ts).

import { useCallback, useState } from "react";
import { reasonText } from "../lib/apiError";
import { NO_COMMANDS, answered, refused, sent, type Command } from "../lib/commands";

export interface RunCommands {
  /** This command is out and not yet answered. */
  waiting: (command: Command) => boolean;
  /** Why the last command was refused. */
  error: string | null;
  send: (command: Command, request: () => Promise<unknown>) => Promise<void>;
  /** The run they were about is over. */
  forget: () => void;
}

export function useRunCommands(): RunCommands {
  const [state, setState] = useState(NO_COMMANDS);
  const send = useCallback(async (command: Command, request: () => Promise<unknown>) => {
    setState((s) => sent(s, command));
    try {
      await request();
      setState((s) => answered(s, command));
    } catch (e) {
      setState((s) => refused(s, command, reasonText(e)));
    }
  }, []);
  const forget = useCallback(() => setState((s) => ({ ...s, error: null })), []);
  return { forget, waiting: (command) => state.pending.includes(command), error: state.error, send };
}
