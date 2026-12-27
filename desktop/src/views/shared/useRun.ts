// A measurement view's hold on its mode: the settings on the tab, whether a
// run is going, and Start with the reasons it is off. What only one mode has
// (a spot, a wiring) the view adds.

import { useState } from "react";
import { useApi } from "../../app/AppContext";
import type { Mode } from "../../generated/settings";
import type { Issue, StartRequest } from "../../lib/api";
import type { Overrides } from "../../lib/overridesModel";
import { runGoing } from "../../lib/runState";
import { startBlockers, type Blocker } from "../../lib/startBlockers";
import { runPanelSettings, useSession } from "../../state/session";
import { useRefused } from "../../state/refusedText";
import { useUi } from "../../state/ui";
import { useModeSettings, type ModeSettings } from "./useModeSettings";
import { useRunCommands, type RunCommands } from "../../app/useRunCommands";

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
  /** What the settings panel shows: the run's settings while one is going.
   *  `values` is null when they are not known. */
  panel: { values: Overrides | null; issues: Issue[] };
}

export function useRun(mode: Mode): Run {
  const api = useApi();
  const session = useSession();
  const ui = useUi();
  const settings = useModeSettings(mode);
  const commands = useRunCommands();
  const { overrides, resolved, check, retry } = settings;
  const refused = useRefused("run");
  const [ownRun, setOwnRun] = useState<string | null>(null);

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
      const { run_id } = await api.start({ mode, sample_name: sampleName.trim(), username, overrides, ...(await extra?.()) });
      setOwnRun(run_id);
    });

  // During a run the panel is the run's, read-only; the tab's values wait
  // underneath, untouched, for when it ends. A run whose start this window
  // did not see has settings nobody can show, and the tab's are not them --
  // unless this view has just started it with them.
  const runValues = running ? (runPanelSettings(session, mode) ?? (status?.run_id === ownRun ? overrides : null)) : overrides;
  const panel = { values: runValues, issues: running ? [] : (resolved?.issues ?? []) };

  return { ...settings, running, locked, commands, blockers, start, panel };
}
