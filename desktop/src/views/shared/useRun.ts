// A measurement view's hold on its mode: the settings on the tab, whether a
// run is going, and Start with the reasons it is off. What only one mode has
// (a spot, a wiring) the view adds.

import { createContext, useContext, useState } from "react";
import { useApi } from "../../app/AppContext";
import { useShell } from "../../app/shell";
import type { Mode } from "../../generated/settings";
import type { StartRequest } from "../../lib/api";
import type { Overrides } from "../../lib/overridesModel";
import { runGoing } from "../../lib/runState";
import { startBlockers, type Blocker } from "../../lib/startBlockers";
import { runPanelSettings, useSession } from "../../state/session";
import { useMeasuringLeads } from "../../state/cableNull";
import { useInstrumentAsk } from "../../state/instrumentAsk";
import { useRefused } from "../../state/refusedText";
import { sampleStarted } from "../../state/shownRun";
import { startUnlessStopped } from "../../state/startOrStop";
import { useUi } from "../../state/ui";
import { useModeSettings, type ModeSettings } from "./useModeSettings";
import { useRunCommands, type RunCommands } from "../../app/useRunCommands";

export interface Run extends ModeSettings {
  mode: Mode;
  /** The run the session is on, or was last on, is this screen's: of its mode,
   *  and of its test or of none. One that is over is only its operator's. */
  own: boolean;
  /** Such a run is going. */
  running: boolean;
  /** The last one is over as it was meant to be, and this window started it:
   *  Enter goes on with the next. */
  again: boolean;
  /** Any run is going: the settings are locked. */
  locked: boolean;
  commands: RunCommands;
  /** Why Start is off, or empty. */
  blockers: (own?: Blocker[]) => Blocker[];
  /** Start with the tab's settings and whatever the mode adds to a request. */
  start: (extra?: () => Promise<Partial<StartRequest>>) => Promise<void>;
  /** What the screen shows as set: the run's settings while one is going, and
   *  null for one whose are not known. */
  panel: { values: Overrides | null };
}

/** The run of the screen that is open. Held over the view (ModeScreen), so that
 *  Stage has it too and draws a test's parts on a view that knows of none. */
export const RunContext = createContext<Run | null>(null);

/** `mode` is the view's own, which the screen it is on must be for. */
export function useRun(mode: Mode): Run {
  const run = useContext(RunContext);
  if (run?.mode !== mode) throw new Error(`The ${mode} view is not on a screen of its mode`);
  return run;
}

export function useNewRun(mode: Mode): Run {
  const api = useApi();
  const session = useSession();
  const ui = useUi();
  const settings = useModeSettings(mode);
  const commands = useRunCommands();
  const { overrides, check, checking, retry, test } = settings;
  const refused = useRefused("run");
  const { asking } = useInstrumentAsk();
  const { address } = useShell();
  const measuringLeads = useMeasuringLeads();
  const [ownRun, setOwnRun] = useState<string | null>(null);

  const { status } = session;
  // Not while it is asked who it is, which may be under the operator's hands.
  const locked = status !== null && status.state !== "idle" && status.state !== "identifying";
  const here = status?.mode === mode && (status.test?.id ?? null) === (test?.definition.id ?? null);
  const running = here && runGoing(status);
  // Null for a run this window did not see start.
  const { runSettings } = session;
  const user = runSettings !== null && runSettings.runId === status?.run_id ? runSettings.user : null;
  const own = here && (running || user === null || user === ui.username);
  const { lastRunEnded, lastStart } = session;
  const again = own && !running && lastRunEnded?.ok === true && lastRunEnded.runId === lastStart?.runId;

  const blockers = (own: Blocker[] = []) => [
    ...startBlockers({
      mode,
      asking,
      measuringLeads,
      reachable: session.backendReachable,
      session: status,
      address,
      username: ui.username,
      sampleName: ui.sampleName,
      check,
      changed: checking,
      retryCheck: retry,
      refused,
    }),
    ...own,
  ];

  const start = (extra?: () => Promise<Partial<StartRequest>>) =>
    commands.send("start", async () => {
      const { username, sampleName } = ui;
      if (username === null) return;
      const started = await startUnlessStopped(api, async () => ({ mode, sample_name: sampleName.trim(), username, overrides, test: test?.request ?? null, ...(await extra?.()) }));
      if (started === null) return;
      const { run_id } = started;
      setOwnRun(run_id);
      // A film has one name for its spots, and an instrument is checked with
      // the same resistor the next time: these do not count up.
      if (mode !== "four_point" && !test?.definition.instrument_log) sampleStarted(run_id, settings.tab, sampleName);
    });

  // During a run the panel is the run's, read-only; the tab's values wait
  // underneath, untouched, for when it ends. A run whose start this window
  // did not see has settings nobody can show, and the tab's are not them --
  // unless this view has just started it with them.
  const runValues = running ? (runPanelSettings(session, mode) ?? (status?.run_id === ownRun ? overrides : null)) : overrides;
  const panel = { values: runValues };

  return { ...settings, mode, own, running, again, locked, commands, blockers, start, panel };
}
