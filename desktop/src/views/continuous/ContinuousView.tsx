// Resistance, voltage source and current source: one sample read on a timer.
// Before a run the display is the plane with what is asked, during one it is
// the number, and after one the result with the next sample's name ready.

import { useKept } from "../../components/plot/useRemembered";
import type { TimedMode } from "../../lib/continuous/reading";
import { useSession } from "../../state/session";
import { useRun } from "../shared/useRun";
import { useTodaysSamples } from "../shared/useTodaysSamples";
import { Idle } from "./Idle";
import { Running } from "./Running";

export function ContinuousView({ mode }: { mode: TimedMode }) {
  const run = useRun(mode);
  const today = useTodaysSamples(mode);
  const { lastRunEnded } = useSession();
  /** The file of a result that was put away: its settings were changed. */
  const [putAway, setPutAway] = useKept<string | null>(`put away ${mode}`, null);

  if (run.running) return <Running mode={mode} run={run} />;
  const ended = run.own && lastRunEnded !== null && lastRunEnded.path !== putAway ? lastRunEnded : null;
  return <Idle mode={mode} run={run} today={today} ended={ended} onPutAway={() => setPutAway(ended?.path ?? putAway)} />;
}
