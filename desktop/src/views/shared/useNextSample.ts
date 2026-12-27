// The name for the sample after the one just measured, put into the field once
// for each run. Only over the name that run was for: another one was typed.

import { useEffect, useState } from "react";
import { nextSample } from "../../lib/nextSample";
import { originOf } from "../../state/samples";
import { useSession } from "../../state/session";
import { setSampleName, useUi } from "../../state/ui";

/** The file of the last run that was followed by a name. Of the window, not
 *  of the view, so that coming back to it does not count up again. */
let counted: string | null = null;

/** The finished run whose next name is in the field, by its file: what
 *  SampleField takes as `after`. Not before the name is there, or it would
 *  select the old one and typing would add to the new. `taken`: names today's
 *  samples have already. `measured` false: the run took readings but has no
 *  result, and its sample is measured again under its own name. */
export function useNextSample(taken: readonly string[], measured = true): string | null {
  const { status, lastRunEnded } = useSession();
  const { sampleName } = useUi();
  const [named, setNamed] = useState(counted);
  const finished = measured && lastRunEnded?.ok && (lastRunEnded.samples ?? 0) > 0 ? lastRunEnded.path : null;
  const name = finished === null ? null : originOf(status?.run_id ?? null).sample;
  useEffect(() => {
    if (finished === null || counted === finished) return;
    counted = finished;
    if (name !== null && sampleName.trim() === name) setSampleName(nextSample(name, taken));
    setNamed(finished);
  }, [finished, name, sampleName, taken]);
  return finished !== null && named === finished ? finished : null;
}
