// The I-V curve of a sweep, still: ivFigure.ts on the screen. With a cursor,
// a zoom and a way to save it, it is components/plot/SweepPlot.tsx.

import { useId, useMemo } from "react";
import { SceneSvg } from "../../components/plot/SceneSvg.tsx";
import { SCREEN } from "../../lib/plot/figure.ts";
import { ivDescription, ivFigure, type IvDrawing } from "./ivFigure.ts";
import styles from "./plane.module.css";

export interface IvProps extends IvDrawing {
  width: number;
  height: number;
}

export function IvFace({ width, height, ...drawing }: IvProps) {
  const id = useId().replace(/\W/g, "");
  const { ask, reported, legs, live, fits, ghosts, log, view } = drawing;
  const { scene } = useMemo(
    () => ivFigure({ ask, reported, legs, live, fits, ghosts, log, view }, { id, width, height, palette: SCREEN }),
    [ask, reported, legs, live, fits, ghosts, log, view, id, width, height],
  );
  return <SceneSvg scene={scene} className={styles.plane} style={{ width, height }} role="img" aria-label={ivDescription(drawing)} />;
}
