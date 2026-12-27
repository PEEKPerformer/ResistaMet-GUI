// What does not move: the model's range, the axes and the resistance lines.

import { memo, useId } from "react";
import { LINEAR_I, LINEAR_V } from "./axis.ts";
import { exitPoint, type Envelope } from "./envelope.ts";
import { graticule, hazardBands, loadLine, outlinePath, px, scaleExponents, type Frame } from "./planeGeometry.ts";
import styles from "./plane.module.css";

interface Props {
  width: number;
  height: number;
  frame: Frame;
  envelope: Envelope;
  /** False: the model is not known and the outline is a stand-in. */
  known: boolean;
  hazardV: number;
  compact: boolean;
}

export const Ground = memo(function Ground({ width, height, frame, envelope, known, hazardV, compact }: Props) {
  const id = useId();
  const path = outlinePath(frame, envelope);
  const bands = hazardBands(frame, envelope, hazardV);
  const rays = scaleExponents(envelope)
    .filter((e) => !compact || e % 3 === 0)
    .map((e) => {
      const { v } = exitPoint(envelope, 10 ** e);
      return loadLine(frame, 10 ** e, v) + loadLine(frame, 10 ** e, -v);
    });
  const [left, right] = [frame.x(-envelope.maxV), frame.x(envelope.maxV)];
  const [top, bottom] = [frame.y(envelope.maxI), frame.y(-envelope.maxI)];
  const axes = `M${px(left)} ${px(frame.cy)}H${px(right)}M${px(frame.cx)} ${px(top)}V${px(bottom)}`;
  const linear = `M${px(frame.x(-LINEAR_V))} ${px(frame.cy)}H${px(frame.x(LINEAR_V))}M${px(frame.cx)} ${px(frame.y(LINEAR_I))}V${px(frame.y(-LINEAR_I))}`;

  return (
    <svg className={styles.sheet} width={width} height={height} aria-hidden="true">
      <defs>
        <clipPath id={`${id}range`}>
          <path d={path} />
        </clipPath>
        <pattern id={`${id}stripes`} width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
          <rect className={styles.hazardStripe} width="3" height="8" />
        </pattern>
      </defs>
      <path className={known ? styles.outline : `${styles.outline} ${styles.unknown}`} d={path} />
      <path className={styles.dots} d={graticule(frame, envelope)} />
      <path className={styles.rays} d={rays.join("")} />
      <g clipPath={`url(#${id}range)`}>
        {bands.map((band) => (
          <rect
            key={band.left}
            className={styles.hazard}
            fill={`url(#${id}stripes)`}
            x={px(band.left)}
            y={px(band.top)}
            width={px(band.right - band.left)}
            height={px(band.bottom - band.top)}
          />
        ))}
      </g>
      <path className={styles.axis} d={axes} />
      <path className={styles.linear} d={linear} />
    </svg>
  );
});
