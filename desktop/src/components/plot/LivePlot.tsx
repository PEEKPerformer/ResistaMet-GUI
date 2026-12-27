// The run in progress, or the last one, of a continuous mode.
//
// Samples are appended to plain arrays outside React (state/samples.ts), so
// nothing re-renders when one arrives. This looks at the store on animation
// frames and redraws when it has changed, which also means that a window
// nobody is looking at draws nothing.

import { useEffect, useMemo, useState, type ReactNode } from "react";
import type { Mode } from "../../generated/settings";
import { MODE_LABEL } from "../../lib/fields";
import type { TimeData, TimeTrace } from "../../lib/plot/timePlot";
import type { AuxChannel } from "../../state/runFacts";
import { getSamplesVersion, getSeries, originOf } from "../../state/samples";
import { TimePlot } from "./TimePlot";

type LiveMode = Exclude<Mode, "sweep" | "vdp">;

const R: TimeTrace = { key: "resistance", label: "R", unit: "Ω", color: "r" };
const V: TimeTrace = { key: "voltage", label: "V", unit: "V", color: "v" };
const I: TimeTrace = { key: "current", label: "I", unit: "A", color: "i" };

const CHANGE: TimeTrace = { key: "change", label: "ΔR/R₀", unit: "%", color: "r", weight: 3 };

/** What a mode is run to see comes first and largest; a low window keeps the
 *  first ones. A quantity a run does not send has no strip. */
const TRACES: Record<LiveMode, TimeTrace[]> = {
  resistance: [{ ...R, weight: 3 }, V, I],
  source_v: [{ ...I, weight: 3 }, { ...R, weight: 2 }, V],
  source_i: [{ ...V, weight: 3 }, { ...R, weight: 2 }, I],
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
  /** What is logged beside the readings, in strips of its own. */
  beside?: readonly AuxChannel[];
  /** Show the resistance as its change from this one, in %. */
  relativeTo?: number | null;
  lead?: ReactNode;
  trail?: ReactNode;
}

const NO_CHANNELS: readonly AuxChannel[] = [];

export function LivePlot({ mode, windowS = 0, beside = NO_CHANNELS, relativeTo = null, lead, trail }: Props) {
  const traces = useMemo(
    () => [...(relativeTo === null ? TRACES[mode] : [CHANGE, ...TRACES[mode].map((trace) => ({ ...trace, weight: 1 }))]), ...beside.map(({ column, label, unit }): TimeTrace => ({ key: column, label, unit, color: "aux" }))],
    [mode, beside, relativeTo],
  );
  const version = useSamplesVersion();
  const series = getSeries();
  const own = series.mode === mode;
  const { historyRows, level } = series.thinning;
  // Rebuilt on every render, and cheap: the arrays are the store's own.
  const values = own && relativeTo !== null ? { ...series.values, change: (series.values.resistance ?? []).map((ohms) => 100 * (ohms / relativeTo - 1)) } : series.values;
  const data: TimeData = own ? { ...series, values, historyRows, samplesPerPair: 2 ** (level + 1) } : EMPTY;
  return (
    <TimePlot
      data={data}
      version={version}
      traces={traces}
      windowS={windowS}
      scope={own ? (series.runId ?? "") : ""}
      releaseLabel="Back to live"
      about={{
        ...originOf(own ? series.runId : null),
        mode: MODE_LABEL[mode],
        ...(historyRows > 0 && own ? { note: "older samples as their minimum and maximum" } : {}),
      }}
      optionsKey={`live ${mode}`}
      lead={lead}
      trail={trail}
    />
  );
}
