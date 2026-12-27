// A run against elapsed time, in stacked strips (lib/plot/timePlot.ts): the
// live run, and a data file read back.

import { useCallback, useState, type ReactNode } from "react";
import type { PlotAbout } from "../../lib/plot/about";
import type { Range } from "../../lib/plot/axis";
import { readTimePlot, timePlot, timeView, type TimeData, type TimeTrace } from "../../lib/plot/timePlot";
import type { Frame, PlotFigure } from "../../lib/plot/figure";
import { PlotShell, PlotToggle } from "./PlotShell";
import { useRemembered } from "./useRemembered";

interface Props {
  data: TimeData;
  /** Changes when `data` does. The live series is filled in place, so the
   *  object itself does not say. */
  version?: number;
  traces: TimeTrace[];
  /** Seconds of history to show; 0 shows the whole run. */
  windowS?: number;
  /** What is being shown. A zoom belongs to it, and ends with it. */
  scope: string;
  /** The button that lets go of a zoom, e.g. "Back to live". */
  releaseLabel: string;
  about: PlotAbout;
  /** Names the plot whose axis switches are remembered. */
  optionsKey: string;
  lead?: ReactNode;
  trail?: ReactNode;
}

export function TimePlot({ data, version = 0, traces, windowS = 0, scope, releaseLabel, about, optionsKey, lead, trail }: Props) {
  const [axis, setAxis] = useRemembered(optionsKey, { log: false, zero: false });
  const [held, setHeld] = useState<{ scope: string; view: Range } | null>(null);
  // Choosing another window is asking to see that window.
  const wanted = `${scope} ${windowS}`;
  const zoom = held?.scope === wanted ? held.view : null;
  const { log, zero } = axis;

  const draw = useCallback(
    (frame: Frame) => timePlot(data, traces, timeView(data.t, windowS, zoom), { log, zero }, frame),
    [data, version, traces, windowS, zoom, log, zero], // eslint-disable-line react-hooks/exhaustive-deps
  );
  const read = (figure: PlotFigure, x: number) => {
    const reading = readTimePlot(data, traces, figure, x);
    return reading && { text: reading.text, line: reading.x, dots: reading.dots };
  };

  return (
    <PlotShell
      draw={draw}
      read={read}
      zoom={{
        axes: "x",
        onView: (view) => setHeld({ scope: wanted, view: view.x }),
        release: zoom ? { label: releaseLabel, run: () => setHeld(null) } : null,
      }}
      about={about}
      lead={lead}
      trail={trail}
      tools={
        <>
          <PlotToggle on={zero} disabled={log} onChange={(on) => setAxis({ zero: on })} title="Keep zero on the axis">
            Zero
          </PlotToggle>
          <PlotToggle on={log} onChange={(on) => setAxis({ log: on })} title="Logarithmic axis, of the magnitude">
            Log
          </PlotToggle>
        </>
      }
    />
  );
}
