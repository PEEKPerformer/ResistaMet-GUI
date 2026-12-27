// The spots of a sample beside each other (lib/plot/distribution.ts).

import { useCallback } from "react";
import type { PlotAbout } from "../../lib/plot/about";
import { readSpotPlot, spotPlot, type Quantity, type SpotValue } from "../../lib/plot/distribution";
import type { Frame } from "../../lib/plot/figure";
import { PlotShell } from "./PlotShell";

interface Props {
  spots: SpotValue[];
  quantity: Quantity;
  /** The mean over the spots, drawn as a level; null for none. */
  mean: number | null;
  about: PlotAbout;
}

export function SpotChart({ spots, quantity, mean, about }: Props) {
  const draw = useCallback((frame: Frame) => spotPlot(spots, quantity, mean, frame), [spots, quantity, mean]);
  return <PlotShell draw={draw} read={(figure, x) => readSpotPlot(spots, quantity, figure, x)} about={about} />;
}
