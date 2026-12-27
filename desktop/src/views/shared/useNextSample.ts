// The name for the sample after the one just measured, put into the field once
// for each run that this window started and that has a result, as the record of
// runs says. Where it goes, and where not, is lib/uiState.ts's.

import { useEffect } from "react";
import { nextSample } from "../../lib/nextSample";
import { useSession } from "../../state/session";
import { countUpSample, useUi } from "../../state/ui";
import { useListedTest } from "./runTest";
import type { TodaysFeed } from "./useTodaysSamples";

/** The finished run whose next name is in the field, by its file: what
 *  SampleField takes as `after`. Not before the name is there, or it would
 *  select the old one and typing would add to the new. `today`: the runs of
 *  this screen, whose names are passed over. */
export function useNextSample({ samples, current }: Pick<TodaysFeed, "samples" | "current">): string | null {
  const { lastRunEnded, lastStart } = useSession();
  const { view, sampleName, startedOn, counted } = useUi();
  // What an instrument is checked with is the same the next time.
  const again = useListedTest()?.definition.instrument_log ?? false;
  const ended = lastRunEnded?.ok && lastRunEnded.runId === lastStart?.runId ? lastRunEnded.path : null;
  const measured = ended !== null && samples.some(({ id, value }) => id === current && value !== null);
  useEffect(() => {
    if (measured && startedOn === view) countUpSample(again ? sampleName : nextSample(sampleName, samples.map(({ name }) => name)));
  }, [measured, startedOn, view, again, sampleName, samples]);
  return measured && counted?.on === view ? ended : null;
}
