// The plane at the size of the output lamp: the model's range, the box and the
// point, in the one colour of the text beside them.

import { useMemo } from "react";
import { envelopeOf, type InstrumentLimits } from "./envelope.ts";
import { loadLineVerdict, type Ask, type Reading } from "./operating.ts";
import { boxesOf, boxPaths, frameOf, hazardBands, loadLine, outlinePath, px } from "./planeGeometry.ts";
import { planeDescription, type Output } from "./planeWords.ts";
import styles from "./plane.module.css";

export interface LampProps {
  width: number;
  height: number;
  limits: InstrumentLimits | null;
  /** The run's ask; null when none is running. */
  ask: Ask | null;
  reported: { source: boolean; limit: boolean };
  output: Output;
  reading: Reading | null;
  hazardV: number;
}

export function LampFace({ width, height, limits, ask, reported, output, reading, hazardV }: LampProps) {
  const known = useMemo(() => envelopeOf(limits), [limits]);
  // The lamp keeps one shape until the model is known; 2400 V-I ranges will do.
  const envelope = known ?? { model: "", maxV: 210, maxI: 1.05, corners: [{ v: 210, i: 1.05 }], powerBound: null };
  const frame = frameOf({ left: 1, top: 1, right: width - 1, bottom: height - 1 }, envelope);
  const lit = output === "on";
  const asked = output === "unknown" ? styles.lampAsked : undefined;
  const boxes = ask === null || output === "off" ? [] : boxesOf(ask, envelope);
  const edge = (sure: boolean): string => `${styles.lampBox} ${sure ? "" : styles.lampAsked}`;
  const seen = output !== "off" && reading !== null && loadLineVerdict(reading) !== "no reading" ? reading : null;
  const r = height > 40 ? 4.4 : 3;
  const there = lit && !seen?.below;

  return (
    <svg
      className={styles.lamp}
      width={width}
      height={height}
      role="img"
      aria-label={planeDescription({ ask, reported, output, reading, envelope: known, hazardV })}
    >
      <path
        className={`${styles.lampOutline} ${known === null ? styles.lampAsked : ""}`}
        d={outlinePath(frame, envelope)}
      />
      <path className={styles.lampAxis} d={`M1 ${px(frame.cy)}H${width - 1}M${px(frame.cx)} 1V${height - 1}`} />
      {hazardBands(frame, { ...envelope, maxI: envelope.corners[envelope.corners.length - 1]!.i }, hazardV, boxes).map(
        (band) => (
          <rect
            key={band.left}
            className={output === "on" ? styles.lampHazardLive : styles.lampHazard}
            x={px(band.left)}
            y={px(band.top)}
            width={px(band.right - band.left)}
            height={px(band.bottom - band.top)}
          />
        ),
      )}
      {boxes.map((box) => {
        const d = boxPaths(frame, box, 5);
        return (
          <g key={box.sign}>
            {lit && <path className={styles.lampLit} d={d.area} />}
            <path className={edge(output === "on" && reported.source)} d={d.source} />
            <path className={edge(output === "on" && reported.limit)} d={d.limit + d.base} />
          </g>
        );
      })}
      {seen !== null && loadLineVerdict(seen) === "drawn" && (
        <path className={`${styles.lampNeedle} ${asked ?? ""}`} d={loadLine(frame, seen.v / seen.i, seen.v)} />
      )}
      {seen !== null && there && (
        <circle className={styles.lampPoint} cx={px(frame.x(seen.v))} cy={px(frame.y(seen.i))} r={r} />
      )}
      {/* Four dashes, however small the ring. */}
      {seen !== null && !there && (
        <circle
          className={styles.lampRest}
          pathLength="8"
          strokeDasharray="1 1"
          cx={px(frame.x(seen.v))}
          cy={px(frame.y(seen.i))}
          r={r + 0.8}
        />
      )}
      {output === "off" && <circle className={styles.lampRest} cx={px(frame.cx)} cy={px(frame.cy)} r={r - 0.6} />}
    </svg>
  );
}
