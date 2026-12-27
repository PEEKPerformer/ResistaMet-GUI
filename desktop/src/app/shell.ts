// The run's commands, held once for the whole window: the run bar sends them,
// and what came of them is said on the display.

import { createContext, useContext } from "react";
import { useRunCommands, type RunCommands } from "./useRunCommands";
import { useStop, type Stop } from "./useStop";

export interface Shell {
  stop: Stop;
  commands: RunCommands;
}

export const ShellContext = createContext<Shell | null>(null);

export function useShell(): Shell {
  const shell = useContext(ShellContext);
  if (!shell) throw new Error("useShell outside the app's shell");
  return shell;
}

export function useNewShell(): Shell {
  return { stop: useStop(), commands: useRunCommands() };
}
