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
 *  samples have already. */
export function useNextSample(taken: readonly string[]): string | null {
  const { status, lastRunEnded } = useSession();
  const { sampleName } = useUi();
  const [named, setNamed] = useState(counted);
  const measured = lastRunEnded?.ok && (lastRunEnded.samples ?? 0) > 0 ? lastRunEnded.path : null;
  const name = measured === null ? null : originOf(status?.run_id ?? null).sample;
  useEffect(() => {
    if (measured === null || counted === measured) return;
    counted = measured;
    if (name !== null && sampleName.trim() === name) setSampleName(nextSample(name, taken));
    setNamed(measured);
  }, [measured, name, sampleName, taken]);
  return measured !== null && named === measured ? measured : null;
}
