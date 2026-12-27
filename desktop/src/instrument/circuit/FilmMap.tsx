// A film that has been measured: the sample to scale with its spots, each in
// the colour of its value. The probe is not in the picture any more.

import { figureHalfExtents } from "../../lib/map/figure";
import type { Outline } from "../../lib/map/geometry";
import { layoutProbe } from "./probeLayout";
import { outlineWords, type ProbeSpot } from "./probeSpots";
import { SampleGround, SampleSize, ScaleLegend, SpotCells, Spots, spotScale } from "./SampleMap";
import styles from "./circuit.module.css";

export interface FilmMapProps {
  width: number;
  height: number;
  /** null: the sample's dimensions are not known. */
  outline: Outline | null;
  spacingMm: number;
  spots: ProbeSpot[];
  onSelect?: (index: number | null) => void;
}

export function FilmMap({ width, height, outline, spacingMm, spots, onSelect }: FilmMapProps) {
  const placed = spots.flatMap(({ at }) => (at === null ? [] : [{ x_mm: at.x, y_mm: at.y }]));
  const half = figureHalfExtents(outline ?? { shape: "unbounded" }, null, placed);
  const layout = layoutProbe(width, height, half, outline?.shape === "rectangle", false);
  const scale = spotScale(spots);
  const known = outline !== null && (outline.shape !== "unbounded" || placed.length > 0);
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="group" aria-label={`${outlineWords(outline)}, ${placed.length} spots.`} className={styles.drawing}>
      <SampleGround layout={layout} outline={outline} photo={null} lines={[]} />
      <SpotCells layout={layout} outline={outline} spots={spots} scale={scale} />
      <Spots layout={layout} spots={spots} scale={scale} quantity="rs" labels="value" spacingMm={spacingMm} angleDeg={0} selected={null} onSelect={onSelect} />
      <SampleSize layout={layout} outline={outline} photo={null} scaleKnown={known} />
      <ScaleLegend layout={layout} scale={scale} quantity="rs" />
    </svg>
  );
}
