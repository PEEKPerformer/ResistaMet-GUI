// How one spot's readings are spread, small, on a scale it shares with the
// other spots: where it stands is how the spot compares.

import { histogramBins } from "../../lib/plot/distribution";
import styles from "./fourPoint.module.css";

const [WIDTH, HEIGHT] = [160, 30];

export interface SharedScale {
  min: number;
  max: number;
}

export function MiniHistogram({ readings, mean, scale, live = false }: { readings: readonly number[]; mean: number | null; scale: SharedScale; live?: boolean }) {
  const bins = histogramBins([...readings]);
  const tallest = Math.max(1, ...bins.map((bin) => bin.count));
  const x = (value: number) => ((value - scale.min) / (scale.max - scale.min)) * WIDTH;
  return (
    <svg className={styles.histogram} data-live={live} viewBox={`0 0 ${WIDTH} ${HEIGHT}`} preserveAspectRatio="none" aria-hidden="true">
      <line x1={0} x2={WIDTH} y1={HEIGHT - 0.5} y2={HEIGHT - 0.5} />
      {bins.map((bin) => {
        const [from, width] = [x(bin.from), Math.max(1.5, x(bin.to) - x(bin.from) - 0.5)];
        const height = (bin.count / tallest) * (HEIGHT - 5);
        return <rect key={bin.from} x={from} y={HEIGHT - 1 - height} width={width} height={height} />;
      })}
      {mean === null ? null : <line className={styles.mean} x1={x(mean)} x2={x(mean)} y1={1} y2={HEIGHT} />}
    </svg>
  );
}

/** From the lowest reading of the spots that count to the highest, with a
 *  little air; null while there is none. */
export function sharedScale(spots: readonly (readonly number[])[]): SharedScale | null {
  let [min, max] = [Infinity, -Infinity];
  for (const readings of spots) {
    for (const value of readings) {
      min = Math.min(min, value);
      max = Math.max(max, value);
    }
  }
  if (!(max >= min)) return null;
  // Readings that agree to the last figure still need a width to stand in.
  const air = Math.max((max - min) * 0.04, Math.abs(max) * 5e-4, 1e-12);
  return { min: min - air, max: max + air };
}
