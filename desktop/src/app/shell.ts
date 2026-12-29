// The run's commands, held once for the whole window: the run bar sends them
// and says when Stop did not get through; what else came of them is said on
// the display. And the address the lamp names before the first contact.

import { createContext, useContext, useEffect } from "react";
import { runGoing } from "../lib/runState";
import { useSession } from "../state/session";
import { useRunCommands, type RunCommands } from "./useRunCommands";
import { useAddress } from "./useAddress";
import { useAskAtStart } from "./useAskAtStart";
import { useStop, type Stop } from "./useStop";

export interface Shell {
  stop: Stop;
  commands: RunCommands;
  /** Where the next run will look for the instrument; null while the
   *  operator's settings are not read. */
  address: string | null;
}

export const ShellContext = createContext<Shell | null>(null);

export function useShell(): Shell {
  const shell = useContext(ShellContext);
  if (!shell) throw new Error("useShell outside the app's shell");
  return shell;
}

export function useNewShell(): Shell {
  const address = useAddress();
  const stop = useStop(address);
  const commands = useRunCommands();
  const { status } = useSession();
  // What did not get through to a run is no news once that run is over, nor a
  // start that was refused once one is going. A Stop that failed as its run began
  // is. While contact is lost the status is the last one, and the run is not over.
  const run = runGoing(status) ? status!.run_id : null;
  const { forget: forgetStop } = stop;
  const { forget: forgetCommands } = commands;
  useEffect(() => {
    if (run === null) return;
    forgetCommands();
    return () => {
      forgetStop();
      forgetCommands();
    };
  }, [run, forgetStop, forgetCommands]);
  useAskAtStart(address);
  return { stop, commands, address };
}
