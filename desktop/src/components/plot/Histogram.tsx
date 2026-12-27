// How one spot's samples are spread (lib/plot/distribution.ts).

import { useCallback, useMemo } from "react";
import type { PlotAbout } from "../../lib/plot/about";
import { histogramBins, histogramPlot, readHistogram, type Quantity } from "../../lib/plot/distribution";
import type { Frame, PlotFigure } from "../../lib/plot/figure";
import { PlotShell } from "./PlotShell";

interface Props {
  values: (number | null)[];
  quantity: Quantity;
  /** The mean the backend gives for them, to mark; null for none. */
  mean: number | null;
  about: PlotAbout;
}

export function Histogram({ values, quantity, mean, about }: Props) {
  const bins = useMemo(() => histogramBins(values), [values]);
  const draw = useCallback((frame: Frame) => histogramPlot(bins, quantity, mean, frame), [bins, quantity, mean]);
  const read = (figure: PlotFigure, x: number) => {
    const text = readHistogram(bins, quantity, figure, x);
    return text === null ? null : { text, dots: [] };
  };
  return <PlotShell draw={draw} read={read} about={about} />;
}
