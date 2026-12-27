// The name for the sample after the one just measured. Which it is, and on which
// screen, is lib/uiState.ts's.

import { useEffect } from "react";
import { passOver, useUi } from "../../state/ui";
import type { TodaysFeed } from "./useTodaysSamples";

/** The sample that the name in the field follows, or null: what SampleField
 *  takes as `after`. `today`: the runs of this screen. */
export function useNextSample({ samples }: Pick<TodaysFeed, "samples">): string | null {
  const { sample, sampleName } = useUi();
  useEffect(() => passOver(samples.filter(({ value }) => value !== null).map(({ name }) => name)), [samples, sampleName]);
  return sampleName === sample ? null : sample;
}
