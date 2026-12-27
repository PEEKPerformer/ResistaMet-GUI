// The commands a view has sent and not yet heard back about, each waiting for
// itself: a slow Mark is no reason to refuse a Pause.

export type Command = "start" | "pause" | "resume" | "mark" | "answer";

export interface Commands {
  pending: readonly Command[];
  /** Why the last command was refused. */
  error: string | null;
}

export const NO_COMMANDS: Commands = { pending: [], error: null };

export function sent(state: Commands, command: Command): Commands {
  return { pending: [...state.pending, command], error: null };
}

export function answered(state: Commands, command: Command): Commands {
  const at = state.pending.indexOf(command);
  return { ...state, pending: state.pending.filter((_, i) => i !== at) };
}

export function refused(state: Commands, command: Command, reason: string): Commands {
  return { ...answered(state, command), error: reason };
}
