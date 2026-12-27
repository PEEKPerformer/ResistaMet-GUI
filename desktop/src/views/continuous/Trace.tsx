// The run's trace, with the stretch of time shown and what is to be known of
// the picture.

import type { ReactNode } from "react";
import { LivePlot } from "../../components/plot/LivePlot";
import { useRemembered } from "../../components/plot/useRemembered";
import type { TimedMode } from "../../lib/continuous/reading";
import type { AuxChannel } from "../../state/runFacts";
import { useRunFacts } from "../../state/runFacts";
import { useReadableSample } from "../../state/samples";
import { useSession } from "../../state/session";
import { Segmented } from "../../ui";
import styles from "./continuous.module.css";

const WINDOWS = [
  { value: 30, label: "30 s" },
  { value: 300, label: "5 min" },
  { value: 3600, label: "1 h" },
  { value: 0, label: "All" },
];

interface Props {
  mode: TimedMode;
  aux: readonly AuxChannel[];
  /** The run is one to be seen whole. */
  long: boolean;
  /** A key at the end of the line over the trace. */
  trail: ReactNode;
}

export function Trace({ mode, aux, long, trail }: Props) {
  const [{ seconds }, setChosen] = useRemembered<{ seconds: number | null }>(`window ${mode}`, { seconds: null });
  // A test that found a baseline is followed against it.
  const { status } = useSession();
  const baseline = useRunFacts(status?.run_id ?? null).testResult?.values?.baseline_ohm;
  return (
    <LivePlot
      mode={mode}
      relativeTo={typeof baseline === "number" && baseline > 0 ? baseline : null}
      windowS={seconds ?? (long ? 0 : 300)}
      beside={aux}
      lead={
        <>
          <Segmented look="quiet" label="Time shown" options={WINDOWS} value={seconds ?? (long ? 0 : 300)} onChange={(value) => setChosen({ seconds: value })} />
          <PictureNote mode={mode} />
        </>
      }
      trail={trail}
    />
  );
}

/** Where the picture is not every reading; the file is. */
function PictureNote({ mode }: { mode: TimedMode }) {
  const { gap, status } = useSession();
  const sample = useReadableSample();
  if (gap && status?.mode === mode) return <span className={styles.note}>Part of the run is missing here, not in the file</span>;
  if (sample?.mode === mode && sample.thinned) return <span className={styles.note}>Older readings as min and max</span>;
  return null;
}
