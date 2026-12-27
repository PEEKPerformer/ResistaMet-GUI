// A measurement view's hold on its mode: the settings on the tab, whether a
// run is going, and Start with the reasons it is off. What only one mode has
// (a spot, a wiring) the view adds.

import { useApi } from "../../app/AppContext";
import type { Mode } from "../../generated/settings";
import type { Issue, StartRequest } from "../../lib/api";
import { runGoing } from "../../lib/runState";
import { startBlockers, type Blocker } from "../../lib/startBlockers";
import { runPanelSettings, useSession } from "../../state/session";
import { useRefused } from "../../state/refusedText";
import { useUi } from "../../state/ui";
import { useModeSettings, type ModeSettings } from "./useModeSettings";
import { useRunCommands, type RunCommands } from "./useRunCommands";

export interface Run extends ModeSettings {
  /** A run of this mode is going. */
  running: boolean;
  /** Any run is going: the settings are locked. */
  locked: boolean;
  commands: RunCommands;
  /** Why Start is off, or empty. */
  blockers: (own?: Blocker[]) => Blocker[];
  /** Start with the tab's settings and whatever the mode adds to a request. */
  start: (extra?: () => Promise<Partial<StartRequest>>) => Promise<void>;
  /** What the settings panel shows. */
  panel: { values: Record<string, unknown>; issues: Issue[]; isRun: boolean };
}

export function useRun(mode: Mode): Run {
  const api = useApi();
  const session = useSession();
  const ui = useUi();
  const settings = useModeSettings(mode);
  const commands = useRunCommands();
  const { overrides, resolved, check, retry } = settings;
  const refused = useRefused("run");

  const { status } = session;
  const locked = status !== null && status.state !== "idle";
  const running = runGoing(status) && status?.mode === mode;

  const blockers = (own: Blocker[] = []) => [
    ...startBlockers({
      mode,
      reachable: session.backendReachable,
      session: status,
      username: ui.username,
      sampleName: ui.sampleName,
      check,
      retryCheck: retry,
      refused,
    }),
    ...own,
  ];

  const start = (extra?: () => Promise<Partial<StartRequest>>) =>
    commands.send("start", async () => {
      const { username, sampleName } = ui;
      if (username === null) return;
      await api.start({ mode, sample_name: sampleName.trim(), username, overrides, ...(await extra?.()) });
    });

  // A run an agent started shows its own values, read-only; the tab's wait
  // underneath, untouched, for when it ends.
  const runValues = runPanelSettings(session, mode);
  const panel = { values: runValues ?? overrides, issues: runValues ? [] : (resolved?.issues ?? []), isRun: runValues !== null };

  return { ...settings, running, locked, commands, blockers, start, panel };
}
