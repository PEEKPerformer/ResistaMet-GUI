// The last finished run of a mode, of any day: what it asked for and the
// resistance it found, to say where such a sample would sit and when the next
// run asks for far more than it did.

import { useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import type { LastRun } from "../../instrument/plane/planeWords";
import { lastRunOf } from "../../lib/continuous/lastRun";
import type { TimedMode } from "../../lib/continuous/reading";
import { useSession } from "../../state/session";
import { useUi } from "../../state/ui";

export function useLastRun(mode: TimedMode): LastRun | null {
  const api = useApi();
  const { username } = useUi();
  const { lastRunEnded, backendReachable } = useSession();
  const [found, setFound] = useState<{ user: string; last: LastRun | null } | null>(null);
  const reachable = backendReachable !== false;
  useEffect(() => {
    if (username === null || !reachable) return;
    let current = true;
    const look = async () => {
      const { runs } = await api.runs({ user: username, mode, limit: 5 });
      const latest = runs.find((run) => run.state === "finished" && run.figure?.value != null);
      const last = latest ? lastRunOf(mode, latest.sample, await api.runSummary(latest.id)) : null;
      if (current) setFound({ user: username, last });
    };
    // Without it the plane says less, and nothing else is lost.
    look().catch(() => undefined);
    return () => {
      current = false;
    };
  }, [api, username, mode, reachable, lastRunEnded]);
  return found?.user === username ? found.last : null;
}
