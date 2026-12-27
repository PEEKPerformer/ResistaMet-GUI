// The operator's runs of today in one mode, for the list beside the display:
//
//   <TodaysSamples title="Resistance" {...useTodaysSamples("resistance")} />
//
// `test` narrows it to one named test, by its id. Asked again when a run ends,
// and when `changed` does: a spot left out of a film changes its value.

import { useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import type { TodaysSamplesProps } from "../../frame";
import type { RunList } from "../../generated/results";
import type { Mode } from "../../generated/settings";
import { reasonText } from "../../lib/apiError";
import { startOfDay, todaysList } from "../../lib/resultsToday";
import { openInResults } from "../../state/openedRun";
import { useSession } from "../../state/session";
import { useUi } from "../../state/ui";

export type TodaysFeed = Omit<TodaysSamplesProps, "title">;

/** While the backend is still reading files: it has waited a second itself. */
const AGAIN_MS = 500;

export function useTodaysSamples(mode: Mode, test: string | null = null, changed: unknown = null): TodaysFeed {
  const api = useApi();
  const { username } = useUi();
  const { lastRunEnded, backendReachable } = useSession();
  const [answer, setAnswer] = useState<{ of: string; list: RunList | null; problem?: string } | null>(null);
  const reachable = backendReachable !== false;
  // Whose list it is: another operator's or another test's is not shown
  // while this one's is on its way.
  const of = JSON.stringify([username, mode, test]);

  useEffect(() => {
    if (username === null || !reachable) return;
    let current = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const ask = () => {
      api.runs({ user: username, mode, test, since: startOfDay(new Date()), limit: 1000 }).then(
        (list) => {
          if (!current) return;
          setAnswer({ of, list });
          if (list.unread > 0) timer = setTimeout(ask, AGAIN_MS);
        },
        (reason: unknown) => {
          if (current) setAnswer((was) => ({ of, list: was?.of === of ? was.list : null, problem: reasonText(reason) }));
        },
      );
    };
    ask();
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [api, username, mode, test, of, reachable, lastRunEnded, changed]);

  const own = answer?.of === of ? answer : null;
  return {
    ...todaysList(own?.list?.runs ?? [], mode, lastRunEnded?.path ?? null, test),
    problem: own?.problem,
    onOpen: openInResults,
  };
}
