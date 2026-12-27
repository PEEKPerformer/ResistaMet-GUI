// The plan of a sweep that is going, from the settings it announced. It may
// have been started by someone else, or before this window was opened, so the
// answer about the strip's settings says nothing about it.

import { useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import { sweepPlan, type SweepPlan } from "../../lib/sweep/plan";

type Settings = Readonly<Record<string, unknown>>;

/** `operator` or `settings` null: nothing is going, or it is not known what. */
export function useRunPlan(operator: string | null, settings: Settings | null): SweepPlan | null {
  const api = useApi();
  const [answer, setAnswer] = useState<{ of: Settings; plan: SweepPlan | null } | null>(null);
  useEffect(() => {
    if (operator === null || settings === null) return;
    let current = true;
    // Without an answer the wait is shown as time gone by.
    api.resolve("sweep", operator, { ...settings }, false).then(
      (resolved) => {
        if (current) setAnswer({ of: settings, plan: sweepPlan(resolved) });
      },
      () => undefined,
    );
    return () => {
      current = false;
    };
  }, [api, operator, settings]);
  return answer?.of === settings ? answer.plan : null;
}
