// What a view's run buttons do: send the command, and keep the backend's
// refusal for the view to show. Stop is not among them: it is the run bar's,
// on every view (components/shell/RunBar.tsx).

import { useCallback, useState } from "react";
import { reasonText } from "../../lib/apiError";
import { NO_COMMANDS, answered, refused, sent, type Command } from "../../lib/commands";

export interface RunCommands {
  /** This command is out and not yet answered. */
  waiting: (command: Command) => boolean;
  /** Why the last command was refused. */
  error: string | null;
  send: (command: Command, request: () => Promise<unknown>) => Promise<void>;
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
  return { waiting: (command) => state.pending.includes(command), error: state.error, send };
}
