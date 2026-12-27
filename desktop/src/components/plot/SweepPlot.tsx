// The I-V curve of a sweep to look into: a cursor that reads the points, a
// zoom that holds, logarithmic axes, and the picture as a file. What is drawn
// is instrument/plane/ivFigure.ts.

import { useCallback, useState, type ReactNode } from "react";
import { ivDescription, ivFigure, readIv, type IvDrawing } from "../../instrument/plane/ivFigure";
import type { PlotAbout } from "../../lib/plot/about";
import type { Frame, PlotFigure } from "../../lib/plot/figure";
import { PlotShell, PlotToggle, type View } from "./PlotShell";
import { useRemembered } from "./useRemembered";

interface Props extends Omit<IvDrawing, "log" | "view"> {
  about: PlotAbout;
  /** Before the plot's own controls. */
  children?: ReactNode;
}

export function SweepPlot({ ask, reported, legs, live, fits, ghosts, about, children }: Props) {
  const [log, setLog] = useRemembered("iv", { v: false, i: false });
  const [held, setHeld] = useState<{ legs: Props["legs"]; view: View } | null>(null);
  // A zoom is into one measurement and ends with it.
  const view = held?.legs === legs ? held.view : null;
  const drawing: IvDrawing = { ask, reported, legs, live, fits, ghosts, log, view };

  // PlotShell draws again when this is a new function.
  const draw = useCallback(
    (frame: Frame) => ivFigure({ ask, reported, legs, live, fits, ghosts, log, view }, frame),
    [ask, reported, legs, live, fits, ghosts, log, view],
  );
  const read = (figure: PlotFigure, x: number, y: number) => {
    const point = readIv(drawing, figure, x, y);
    return point && { text: point.text, dots: [point] };
  };
  const toggle = (axis: "v" | "i") => (on: boolean) => {
    // The zoom is in the numbers of the other axis.
    setHeld(null);
    setLog({ [axis]: on });
  };

  return (
    <PlotShell
      draw={draw}
      read={read}
      zoom={{
        axes: "xy",
        onView: (next) => setHeld({ legs, view: next }),
        release: view ? { label: "Whole curve", run: () => setHeld(null) } : null,
      }}
      about={about}
      description={ivDescription(drawing)}
      tools={
        <>
          {children}
          <PlotToggle on={log.v} onChange={toggle("v")}>
            log V
          </PlotToggle>
          <PlotToggle on={log.i} onChange={toggle("i")}>
            log I
          </PlotToggle>
        </>
      }
    />
  );
}
