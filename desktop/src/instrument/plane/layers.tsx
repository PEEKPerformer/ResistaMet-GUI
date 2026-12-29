// What is drawn over the ground, layer by layer, for the logarithmic faces.

import { memo, useMemo } from "react";
import { LINEAR_I, LINEAR_V } from "./axis.ts";
import { exitPoint, type Envelope } from "./envelope.ts";
import type { Flag, Landing } from "./landing.ts";
import { readableRange, type Ask, type Point, type Reading } from "./operating.ts";
import {
  boxPaths,
  LABEL_SIZE,
  labelBox,
  loadLine,
  overlap,
  px,
  scalePath,
  type Box,
  type Frame,
  type Label,
  type Rect,
} from "./planeGeometry.ts";
import { classes } from "../circuit/Conductor.tsx";
import { axisLabels, boxLabels, resistanceLabels } from "./planeLabels.ts";
import { setting, withheld, type Output } from "./planeWords.ts";
import styles from "./plane.module.css";

/** The boxes, their walls, and the part of the resistance scale in reach. */
export const Asked = memo(function Asked(props: {
  frame: Frame;
  envelope: Envelope;
  ask: Ask;
  boxes: Box[];
  sourceSure: boolean;
  limitSure: boolean;
  live: boolean;
  hit: boolean;
  compact: boolean;
}) {
  const { frame, envelope, ask, boxes, sourceSure, limitSure, live, hit, compact } = props;
  const wall = ask.limit !== null;
  const range = readableRange(ask);
  return (
    <>
      {boxes.map((box) => {
        const d = boxPaths(frame, box, compact ? 6 : 9);
        return (
          <g key={box.sign}>
            {live && <path className={styles.area} d={d.area} />}
            <path className={classes(styles.base, !limitSure && styles.asked)} d={d.base} />
            <path className={classes(styles.edge, !sourceSure && styles.asked)} d={d.source} />
            {wall && <path className={classes(styles.hatch, hit && styles.hit)} d={d.hatch} />}
            <path className={classes(styles.edge, !limitSure && styles.asked, hit && styles.hit)} d={d.limit} />
          </g>
        );
      })}
      {range !== null && (
        <path
          className={classes(styles.readable, !(sourceSure && limitSure) && styles.asked)}
          d={
            range.side === "up to"
              ? scalePath(frame, envelope, 0, range.ohms)
              : scalePath(frame, envelope, range.ohms, Infinity)
          }
        />
      )}
    </>
  );
});

export function LastBox({ frame, now, then }: { frame: Frame; now: Box; then: Box | undefined }) {
  if (then === undefined || now.sign !== then.sign) return null;
  const [x, y] = [frame.x(then.corner.v), frame.y(then.corner.i)];
  // Nearly the same box would only double the lines.
  if (Math.hypot(x - frame.x(now.corner.v), y - frame.y(now.corner.i)) < 16) return null;
  return (
    <>
      <path className={styles.lastBox} d={boxPaths(frame, then, 9).area} />
      <text x={px(x - then.sign * 8)} y={px(y + then.sign * 17)} textAnchor={then.sign > 0 ? "end" : "start"}>
        last run
      </text>
    </>
  );
}

/** Thin to the resistance scale, thick for the volts across the sample now. */
export function Needle({ frame, envelope, landing }: { frame: Frame; envelope: Envelope; landing: Landing }) {
  const { ohms, sure, volts, driven, mirrored } = landing;
  const line = classes(styles.needle, !sure && styles.asked);
  return (
    <>
      <path className={line} d={loadLine(frame, ohms, exitPoint(envelope, ohms).v)} />
      {(volts < 0 || mirrored) && <path className={line} d={loadLine(frame, ohms, -Math.abs(volts))} />}
      {driven && (
        <path
          className={classes(styles.needle, styles.driven)}
          d={loadLine(frame, ohms, volts) + (mirrored ? loadLine(frame, ohms, -volts) : "")}
        />
      )}
    </>
  );
}

/** The names of the decades. Memoised without `avoid`, which moves with the
 *  flag: a label it covers is left out, and no other one shifts. */
export function Labels(props: {
  frame: Frame;
  envelope: Envelope;
  width: number;
  height: number;
  large: boolean;
  hazardV: number;
  avoid: Rect | null;
}) {
  const { frame, envelope, width, height, large, hazardV, avoid } = props;
  const { volts, amps, ohms } = useMemo(() => {
    const bounds = { left: 0, top: 0, right: width, bottom: height };
    return {
      ...axisLabels(frame, envelope, large, hazardV, bounds),
      ohms: resistanceLabels(frame, envelope, large, bounds),
    };
  }, [frame, envelope, width, height, large, hazardV]);
  return (
    <>
      <Texts labels={volts} className={styles.volts} />
      {/* On a narrow plane the words need the room left of the axis. */}
      {!(large && width < 640) && <Texts labels={amps} className={styles.amps} />}
      <Texts
        labels={avoid === null ? ohms : ohms.filter((label) => !overlap(labelBox(label), avoid, 2))}
        className={styles.outside}
      />
    </>
  );
}

function Text({ label, className }: { label: Label; className: string | undefined }) {
  return (
    <text className={className} x={label.x} y={label.y} textAnchor={label.anchor}>
      {label.text}
    </text>
  );
}

const Texts = ({ labels, className }: { labels: Label[]; className: string | undefined }) =>
  labels.map((label) => <Text key={label.text} label={label} className={className} />);

export const Named = memo(function Named({ frame, ask, box }: { frame: Frame; ask: Ask; box: Box }) {
  const { amps, volts } = boxLabels(frame, ask, box);
  return <Texts labels={[amps, volts]} className={styles.strong} />;
});

export function FlagMark({ flag, compact }: { flag: Flag; compact: boolean }) {
  const size = compact ? 5 : 7;
  const turn = flag.edge === "top" ? 0 : 90;
  return (
    <>
      <path
        className={styles.pin}
        transform={`translate(${px(flag.x)} ${px(flag.y)}) rotate(${turn})`}
        d={`M0 -3L${-size} ${-2 * size}H${size}Z`}
      />
      <Text label={flag.text} className={classes(styles.strong, styles.outside)} />
      {flag.sub !== null && <Text label={flag.sub} className={styles.outside} />}
    </>
  );
}

/** Where the output is: filled while it is on, an open ring at rest when it
 *  is off, and dashed where it is only expected or was last seen. */
export function Dots(props: {
  frame: Frame;
  output: Output;
  reading: Reading | null;
  expected: Point | null;
  opposite: Point | null;
  r: number;
}) {
  const { frame, output, reading, expected, opposite, r } = props;
  const dot = (p: Point | null, style: string | undefined, size = r) =>
    p !== null && <circle className={style} cx={px(frame.x(p.v))} cy={px(frame.y(p.i))} r={size} />;
  const seen = reading !== null && withheld(reading) !== "No reading" ? reading : null;
  const met = output === "off" ? null : seen;
  // Where only a bound is known, the point is no more than expected.
  const style = output === "on" && !met?.below ? styles.point : styles.expected;
  return (
    <>
      {dot(expected, styles.expected)}
      {(expected !== null || met !== null) && dot(opposite, expected !== null ? styles.expected : style, r * 0.8)}
      {output === "off" && dot({ v: 0, i: 0 }, styles.rest)}
      {dot(met, style)}
    </>
  );
}

/** What the drawing itself cannot say, under the voltage scale: of the two
 *  lines the model's where there is room for one, and none on the scale. */
export function Notes({ frame, height, envelope }: { frame: Frame; height: number; envelope: Envelope | null }) {
  return (
    <>
      {height - 32 - frame.cy > 2.2 * LABEL_SIZE && (
        <text x={px(frame.cx + 14)} y={height - 32}>
          {`axes linear below ${setting(LINEAR_V, "V")}, ${setting(LINEAR_I, "A")}`}
        </text>
      )}
      {height - 14 - frame.cy > 2.2 * LABEL_SIZE && (
        <text x={px(frame.cx + 14)} y={height - 14}>
          {modelText(envelope)}
        </text>
      )}
    </>
  );
}

function modelText(envelope: Envelope | null): string {
  if (envelope === null) return "Model limits not known";
  if (envelope.powerBound === null)
    return `${envelope.model}: ${envelope.corners.map((c) => `${setting(c.v, "V")} at ${setting(c.i, "A")}`).join(", ")}`;
  return `${envelope.model}: ${setting(envelope.maxV, "V")}, ${setting(envelope.maxI, "A")}, ${setting(envelope.powerBound, "W")}`;
}
