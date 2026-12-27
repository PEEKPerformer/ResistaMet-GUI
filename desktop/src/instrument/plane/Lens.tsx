// The noise lens drawn at the operating point.

import type { Point } from "./operating.ts";
import { cloudOf, tangents, type Dot, type Readings } from "./noiseLens.ts";
import { at, LABEL_SIZE, type XY } from "./planeGeometry.ts";
import { setting } from "./planeWords.ts";
import styles from "./plane.module.css";

const AGE_OPACITY = [0.32, 0.6, 1];

interface Props {
  recent: Readings;
  /** Readings at the opposite current, turned over onto the others. */
  reversed: Readings | null;
  u: Point | null;
  /** The operating point the lens looks at; null when the last reading failed. */
  from: XY | null;
  place: XY & { r: number };
  captioned: boolean;
}

export function Lens({ recent, reversed, u, from, place, captioned }: Props) {
  const cloud = cloudOf(recent, reversed, u, place.r);
  if (cloud === null) return null;
  const leads = from === null ? null : tangents(from, place);
  const caption = [
    reversed === null ? `last ${cloud.count} readings` : "+I solid, \u2212I turned over",
    cloud.rim === null ? "square: \u00b1 instrument u" : rimText(cloud.rim),
  ];
  return (
    <>
      {from !== null && leads !== null && (
        <path className={styles.lead} d={`M${at(from.x, from.y)}L${leads[0]}M${at(from.x, from.y)}L${leads[1]}`} />
      )}
      <g transform={`translate(${at(place.x, place.y)})`}>
        <circle className={styles.lens} r={place.r} />
        {cloud.ages.map(
          (d, age) => d !== "" && <path key={age} className={styles.cloud} opacity={AGE_OPACITY[age]} d={d} />,
        )}
        {cloud.turned !== "" && (
          <>
            <path className={styles.turned} d={cloud.turned} />
            <path className={styles.turnedCore} d={cloud.turned} />
          </>
        )}
        {cloud.square !== null && (
          <rect
            className={styles.square}
            x={-cloud.square}
            y={-cloud.square}
            width={2 * cloud.square}
            height={2 * cloud.square}
          />
        )}
        {captioned &&
          caption.map((line, k) => (
            <text key={k} y={place.r + LABEL_SIZE * (1.25 + 1.2 * k)} textAnchor="middle">
              {line}
            </text>
          ))}
      </g>
    </>
  );
}

function rimText(rim: Dot): string {
  const sides = [Number.isFinite(rim.v) && setting(rim.v, "V"), Number.isFinite(rim.i) && setting(rim.i, "A")];
  const said = sides.filter(Boolean);
  return said.length === 0 ? "no scatter" : `rim: \u00b1 ${said.join(", ")}`;
}
