// The run in progress, or the last one, of a continuous mode.
//
// Samples are appended to plain arrays outside React (state/samples.ts), so
// nothing re-renders when one arrives. This looks at the store on animation
// frames and redraws when it has changed, which also means that a window
// nobody is looking at draws nothing.

import { useEffect, useState } from "react";
import type { Mode } from "../../generated/settings";
import { MODE_LABEL } from "../../lib/fields";
import type { TimeData, TimeTrace } from "../../lib/plot/timePlot";
import { getSamplesVersion, getSeries, originOf } from "../../state/samples";
import { TimePlot } from "./TimePlot";

type LiveMode = Exclude<Mode, "sweep" | "vdp">;

const V: TimeTrace = { key: "voltage", label: "V", unit: "V", color: "v" };
const I: TimeTrace = { key: "current", label: "I", unit: "A", color: "i" };
/** The backend sends no resistance in the source modes; this one is V/I of
 *  each sample, and its label says so. */
const V_OVER_I: TimeTrace = { key: "v_over_i", label: "R = V/I", unit: "Ω", color: "r" };

/** What each mode is run to see comes first and largest; a level the
 *  instrument was told to hold gets the least room. Weight 0 is read by the
 *  cursor and not drawn. */
const TRACES: Record<LiveMode, TimeTrace[]> = {
  resistance: [{ key: "resistance", label: "R", unit: "Ω", color: "r" }, { ...V, weight: 0 }, { ...I, weight: 0 }],
  source_v: [{ ...V_OVER_I, weight: 2 }, { ...I, weight: 2 }, V],
  source_i: [{ ...V_OVER_I, weight: 2 }, { ...V, weight: 2 }, I],
  four_point: [{ key: "derived_rs", label: "Rs", unit: "Ω/sq", color: "derived", weight: 2 }, { ...V, weight: 2 }, I],
};

const EMPTY: TimeData = { t: [], flags: [], values: {}, marks: [], historyRows: 0 };

const FPS = 30;

/** The store's version, looked at on animation frames, at most FPS times a
 *  second. */
function useSamplesVersion(): number {
  const [version, setVersion] = useState(getSamplesVersion);
  useEffect(() => {
    let frame = 0;
    let last = 0;
    const tick = (now: number) => {
      frame = requestAnimationFrame(tick);
      // A frame that comes a little early is still this one's.
      if (now - last < 1000 / FPS - 4) return;
      last = now;
      setVersion(getSamplesVersion());
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, []);
  return version;
}

interface Props {
  /** Only samples from a run of this mode are drawn. */
  mode: LiveMode;
  /** Seconds of history to show; 0 shows the whole run. */
  windowS?: number;
}

export function LivePlot({ mode, windowS = 0 }: Props) {
  const version = useSamplesVersion();
  const series = getSeries();
  const own = series.mode === mode;
  const { historyRows, level } = series.thinning;
  // Rebuilt on every render, and cheap: the arrays are the store's own.
  const data: TimeData = own ? { ...series, historyRows, samplesPerPair: 2 ** (level + 1) } : EMPTY;
  return (
    <TimePlot
      data={data}
      version={version}
      traces={TRACES[mode]}
      windowS={windowS}
      scope={own ? (series.runId ?? "") : ""}
      releaseLabel="Back to live"
      about={{
        ...originOf(own ? series.runId : null),
        mode: MODE_LABEL[mode],
        ...(historyRows > 0 && own ? { note: "older samples as their minimum and maximum" } : {}),
      }}
      optionsKey={`live ${mode}`}
    />
  );
}
