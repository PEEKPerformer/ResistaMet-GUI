// One quantity against another, in measured order (lib/plot/curvePlot.ts):
// an I-V sweep as it came back, or one read from its file.

import { useCallback, useState } from "react";
import type { PlotAbout } from "../../lib/plot/about";
import { curvePlot, readCurvePlot, type XYAxes, type XYCurve } from "../../lib/plot/curvePlot";
import type { Frame, PlotFigure } from "../../lib/plot/figure";
import { PlotShell, PlotToggle, type View } from "./PlotShell";
import { useRemembered } from "./useRemembered";

interface Props {
  /** A new array is a new measurement: it ends a zoom into the old one. */
  curves: XYCurve[];
  axes: XYAxes;
  about: PlotAbout;
}

export function XYPlot({ curves, axes, about }: Props) {
  const [options, setOptions] = useRemembered("xy", { logX: false, logY: false, zero: false });
  const [held, setHeld] = useState<{ curves: XYCurve[]; view: View } | null>(null);
  const zoom = held?.curves === curves ? held.view : null;

  const draw = useCallback((frame: Frame) => curvePlot(curves, axes, options, zoom, frame), [curves, axes, options, zoom]);
  const read = (figure: PlotFigure, x: number, y: number) => {
    const point = readCurvePlot(curves, axes, figure, x, y);
    return point && { text: point.text, dots: [point] };
  };

  return (
    <PlotShell
      draw={draw}
      read={read}
      zoom={{
        axes: "xy",
        onView: (view) => setHeld({ curves, view }),
        release: zoom ? { label: "Whole curve", run: () => setHeld(null) } : null,
      }}
      about={about}
      tools={
        <>
          <PlotToggle on={options.zero} disabled={options.logX && options.logY} onChange={(on) => setOptions({ zero: on })} title="Keep zero on both axes">
            Zero
          </PlotToggle>
          <PlotToggle on={options.logX} onChange={(on) => setOptions({ logX: on })} title={`Logarithmic axis, of the magnitude of ${axes.x.label}`}>
            Log {axes.x.label}
          </PlotToggle>
          <PlotToggle on={options.logY} onChange={(on) => setOptions({ logY: on })} title={`Logarithmic axis, of the magnitude of ${axes.y.label}`}>
            Log {axes.y.label}
          </PlotToggle>
        </>
      }
    />
  );
}
