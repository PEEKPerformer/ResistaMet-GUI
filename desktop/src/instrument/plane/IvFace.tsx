// The I-V curve of a sweep: the same plane with plain axes, the limit as its
// walls, and every point where the instrument measured it, in that order.

import { memo, useMemo } from "react";
import { axisLabels } from "../../lib/format.ts";
import { linearTicks } from "./axis.ts";
import {
  fitEnds,
  headingAt,
  legPaths,
  linearFrame,
  pointsOf,
  windowOf,
  type CurvePoint,
  type Leg,
  type Linear,
  type Window,
} from "./ivGeometry.ts";
import type { Ask } from "./operating.ts";
import { at, hatching, LABEL_SIZE, px } from "./planeGeometry.ts";
import { limitText, setting, sourceText, typeset } from "./planeWords.ts";
import styles from "./plane.module.css";

export interface IvProps {
  width: number;
  height: number;
  /** The sweep that was asked for. */
  ask: Ask | null;
  /** The limit was read back from the instrument. */
  reported: { limit: boolean };
  /** The legs as they come, in measured order. */
  legs: readonly Leg[];
  /** The sweep is running: its newest point is the output now. */
  live: boolean;
  /** The backend's straight line, v = offset + ohms x i, and what to call it. */
  fit: { ohms: number; offsetV: number; label: string } | null;
}

export function IvFace({ width, height, ask, reported, legs, live, fit }: IvProps) {
  const curves = useMemo(() => legs.map(pointsOf), [legs]);
  const points = useMemo(() => curves.flat().filter((p): p is CurvePoint => p !== null), [curves]);
  const { window, frame } = useMemo(() => {
    const window = windowOf(ask, points);
    return { window, frame: linearFrame({ left: 30, top: 24, right: width - 30, bottom: height - 24 }, window) };
  }, [ask, points, width, height]);
  const within = (x: number, [lo, hi]: [number, number]): number => Math.min(hi, Math.max(lo, x));
  // The axes cross at zero, or at the paper's edge when zero is off it.
  const zero = { x: px(frame.x(within(0, window.v))), y: px(frame.y(within(0, window.i))) };
  const vTicks = linearTicks(...window.v, (frame.right - frame.left) / 105);
  const iTicks = linearTicks(...window.i, (frame.bottom - frame.top) / 58);
  const grid =
    vTicks.map((v) => `M${at(frame.x(v), frame.top)}V${frame.bottom}`).join("") +
    iTicks.map((i) => `M${at(frame.left, frame.y(i))}H${frame.right}`).join("");
  const stopped = points.filter((p) => p.atLimit);
  const newest = live ? points[points.length - 1] : undefined;
  const line = fit === null ? null : fitEnds(window, fit.ohms, fit.offsetV);
  // Left of the current axis there is room, unless the axis is the left edge.
  const ampsRight = zero.x - frame.left > 60;

  return (
    <div className={styles.plane} style={{ width, height }}>
      <svg
        className={styles.sheet}
        width={width}
        height={height}
        role="img"
        aria-label={curveDescription(ask, points, stopped.length, fit)}
      >
        <rect
          className={styles.outline}
          x={frame.left}
          y={frame.top}
          width={frame.right - frame.left}
          height={frame.bottom - frame.top}
        />
        <path className={styles.grid} d={grid} />
        <path
          className={styles.axis}
          d={`M${frame.left} ${zero.y}H${frame.right}M${zero.x} ${frame.top}V${frame.bottom}`}
        />
        <Walls ask={ask} window={window} frame={frame} reported={reported.limit} stopped={stopped} />
        {line !== null && (
          <path
            className={styles.fit}
            d={line.map((p, k) => `${k === 0 ? "M" : "L"}${at(frame.x(p.v), frame.y(p.i))}`).join("")}
          />
        )}
        {curves.map((curve, k) => (
          <Curve key={k} curve={curve} frame={frame} />
        ))}
        {newest !== undefined && (
          <circle className={styles.point} cx={px(frame.x(newest.v))} cy={px(frame.y(newest.i))} r="7" />
        )}
        {tickLabels(vTicks, "V", window.v).map(({ value, text }) => (
          <text
            key={text}
            className={styles.volts}
            x={px(frame.x(value))}
            y={px(zero.y + LABEL_SIZE * 1.2)}
            textAnchor="middle"
          >
            {text}
          </text>
        ))}
        {tickLabels(iTicks, "A", window.i).map(({ value, text }) => (
          <text
            key={text}
            className={styles.amps}
            x={zero.x + (ampsRight ? -9 : 9)}
            y={px(frame.y(value) + LABEL_SIZE * 0.3)}
            textAnchor={ampsRight ? "end" : "start"}
          >
            {text}
          </text>
        ))}
        {line !== null && fit !== null && <FitLabel text={fit.label} from={line[0]} to={line[1]} frame={frame} />}
      </svg>
    </div>
  );
}

const Curve = memo(function Curve({ curve, frame }: { curve: (CurvePoint | null)[]; frame: Linear }) {
  const d = legPaths(frame, curve);
  const heading = headingAt(frame, curve, 0.72);
  return (
    <>
      <path className={styles.trace} d={d.line} />
      <path className={styles.sample} d={d.dots} />
      {d.stopped !== "" && <path className={styles.stopped} d={d.stopped} />}
      {heading !== null && (
        <path
          className={styles.heading}
          transform={`translate(${heading.x} ${heading.y}) rotate(${heading.degrees})`}
          d="M9 0L-6 -6.5V6.5Z"
        />
      )}
    </>
  );
});

/** The limit as a wall at each end of the paper it is on, and in words. */
function Walls({
  ask,
  window,
  frame,
  reported,
  stopped,
}: {
  ask: Ask | null;
  window: Window;
  frame: Linear;
  reported: boolean;
  stopped: CurvePoint[];
}) {
  const limit = ask === null ? null : limitText(ask);
  if (ask === null || limit === null) return null;
  const flat = ask.source === "voltage";
  const { left, right, top, bottom } = frame;
  const wall = (upper: boolean) => {
    const [a, b] = flat
      ? [
          { x: left, y: upper ? top : bottom },
          { x: right, y: upper ? top : bottom },
        ]
      : [
          { x: upper ? right : left, y: top },
          { x: upper ? right : left, y: bottom },
        ];
    const hit = stopped.some((p) => (flat ? p.i : p.v) > 0 === upper);
    return (
      <g key={String(upper)}>
        <path className={`${styles.hatch} ${hit ? styles.hit : ""}`} d={hatching(a, b, upper ? 1 : -1, 10)} />
        <path
          className={`${styles.edge} ${hit ? styles.hit : ""} ${reported ? "" : styles.asked}`}
          d={`M${at(a.x, a.y)}L${at(b.x, b.y)}`}
        />
      </g>
    );
  };
  const drawn = window.walls.upper || window.walls.lower;
  const count = stopped.length === 0 ? "" : `, ${stopped.length} ${stopped.length === 1 ? "point" : "points"} at it`;
  return (
    <>
      {window.walls.upper && wall(true)}
      {window.walls.lower && wall(false)}
      <text className={styles.strong} x={left + 11} y={top + LABEL_SIZE * 1.4}>
        {drawn ? `limit ${limit}${count}` : `limit ${limit}, off the scale`}
      </text>
    </>
  );
}

/** Names for the ticks, all under one prefix. Zero is where the axes cross, and
 *  the ends of the paper belong to the walls. */
function tickLabels(ticks: number[], unit: string, [lo, hi]: [number, number]): { value: number; text: string }[] {
  const texts = axisLabels(ticks, unit).map(typeset);
  return ticks
    .map((value, k) => ({ value, text: texts[k]! }))
    .filter(({ value }) => value !== 0 && Math.min(value - lo, hi - value) > (hi - lo) * 0.02);
}

function FitLabel({
  text,
  from,
  to,
  frame,
}: {
  text: string;
  from: { v: number; i: number };
  to: { v: number; i: number };
  frame: Linear;
}) {
  // Beside the line's lower part, on the side the curve is not on.
  const [x, y] = [frame.x(from.v + (to.v - from.v) * 0.2), frame.y(from.i + (to.i - from.i) * 0.2)];
  return (
    <text x={px(x - 12)} y={px(y - 12)} textAnchor="end">
      {text}
    </text>
  );
}

function curveDescription(ask: Ask | null, points: CurvePoint[], stopped: number, fit: IvProps["fit"]): string {
  const said: string[] = [];
  if (ask !== null)
    said.push(
      `${ask.source === "voltage" ? "Voltage" : "Current"} sweep ${sourceText(ask)}, limit ${limitText(ask) ?? "not known"}.`,
    );
  if (points.length === 0) return [...said, "No points yet."].join(" ");
  const reach = (key: "v" | "i", unit: string): string => {
    const values = points.map((p) => p[key]);
    return `${setting(Math.min(...values), unit)} to ${setting(Math.max(...values), unit)}`;
  };
  said.push(`${points.length} points, ${reach("v", "V")}, ${reach("i", "A")}.`);
  if (stopped > 0) said.push(`${stopped} at the limit.`);
  if (fit !== null) said.push(`${fit.label}.`);
  return said.join(" ");
}
