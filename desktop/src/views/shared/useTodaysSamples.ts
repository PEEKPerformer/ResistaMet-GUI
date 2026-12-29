// The operator's runs of today in one mode, for the list beside the display:
//
//   <TodaysSamples title="Resistance" {...useTodaysSamples("resistance")} />
//
// On a named test's screen, that test's runs. Asked again when a run ends, when
// `changed` does (a spot left out of a film changes its value), and after
// midnight, for a window that stays open for days.

import type { TodaysSamplesProps } from "../../frame";
import type { Mode } from "../../generated/settings";
import { startOfDay, todaysList } from "../../lib/resultsToday";
import { openInResults } from "../../state/openedRun";
import { useSession } from "../../state/session";
import { useUi } from "../../state/ui";
import { useListedTest } from "./runTest";
import { useRuns } from "./useRuns";

export type TodaysFeed = Omit<TodaysSamplesProps, "title">;

export function useTodaysSamples(mode: Mode, changed: unknown = null): TodaysFeed {
  const test = useListedTest()?.definition.id ?? null;
  const { username } = useUi();
  const { lastRunEnded } = useSession();
  const since = startOfDay(new Date());
  const { list, problem } = useRuns(
    username === null ? null : JSON.stringify([username, mode, test, since]),
    () => ({ user: username, mode, test, since, limit: 1000 }),
    [changed],
  );
  return {
    ...todaysList(list?.runs ?? [], mode, lastRunEnded?.path ?? null, test),
    problem: problem ?? undefined,
    reading: list === null || list.unread > 0,
    onOpen: openInResults,
  };
}
