// The noise lens: the last readings magnified until their scatter shows,
// against the instrument's own uncertainty.

import { isReading } from "./operating.ts";
import { px } from "./planeGeometry.ts";

export const LENS_READINGS = 150;

/** Readings in the order they came; the lens takes the last of them. */
export interface Readings {
  v: readonly number[];
  i: readonly number[];
}

export interface Cloud {
  /** Dots from old to new in three ages, so that a drift shows as a trail. */
  ages: [string, string, string];
  /** Readings at the reversed current, turned over onto the others. */
  turned: string;
  /** Half the width of the square of +/- one uncertainty; null without one. */
  square: number | null;
  /** Without one, what the lens's rim stands for. Infinity: that quantity is
   *  held and does not scatter. */
  rim: Dot | null;
  /** Readings drawn, both directions together. */
  count: number;
}

/** Radii the lens may have, in uncertainties. Steps, so that its scale holds
 *  still while readings come in. */
const STEPS = [1.5, 3, 6, 12, 25, 50, 100, 200, 500, 1000];

export interface Dot {
  v: number;
  i: number;
}

function lastOf(readings: Readings, sign: 1 | -1): Dot[] {
  const dots: Dot[] = [];
  for (let k = Math.max(0, readings.v.length - LENS_READINGS); k < readings.v.length; k++) {
    const [v, i] = [readings.v[k], readings.i[k]];
    if (isReading(v) && isReading(i)) dots.push({ v: sign * v, i: sign * i });
  }
  return dots;
}

/** The newest pair of numbers, or null before there is one. */
export function lastReading(readings: Readings | null): Dot | null {
  if (readings === null) return null;
  const [v, i] = [readings.v[readings.v.length - 1], readings.i[readings.i.length - 1]];
  return isReading(v) && isReading(i) ? { v, i } : null;
}

/** The middle reading. Unlike the mean, one wild reading does not move it. */
function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  const half = sorted.length / 2;
  return (sorted[Math.ceil(half) - 1]! + sorted[Math.floor(half)]!) / 2;
}

/** A round number no smaller than `x`: the scale without an uncertainty. */
function roundUp(x: number): number {
  if (x === Infinity) return x;
  const power = 10 ** Math.floor(Math.log10(x));
  // The difference of two readings is off in its last digits: 5.0000000001.
  const digit = (x / power) * (1 - 1e-9);
  return (digit <= 2 ? 2 : digit <= 5 ? 5 : 10) * power;
}

/** The cloud about its middle, in pixels from the middle of a lens of `radius`.
 *  Both axes are in uncertainties when `u` is known. A reading beyond the lens
 *  is drawn on its rim. */
export function cloudOf(recent: Readings, reversed: Readings | null, u: Dot | null, radius: number): Cloud | null {
  const dots = lastOf(recent, 1);
  const turned = reversed === null ? [] : lastOf(reversed, -1);
  const all = [...dots, ...turned];
  if (all.length === 0) return null;
  const middle = { v: median(all.map((d) => d.v)), i: median(all.map((d) => d.i)) };

  // A quantity that is held, not measured, does not scatter: any scale will do.
  const spread = (key: "v" | "i"): number =>
    all.reduce((far, d) => Math.max(far, Math.abs(d[key] - middle[key])), 0) || Infinity;
  const usable = u !== null && isReading(u.v) && isReading(u.i) && u.v > 0 && u.i > 0;
  let unit = { v: 1, i: 1 };
  let reach = 1;
  if (usable) {
    unit = u;
    const far = all.map((d) => Math.hypot((d.v - middle.v) / u.v, (d.i - middle.i) / u.i)).sort((a, b) => a - b);
    // One wild reading must not shrink all the others to a point.
    const most = far[Math.ceil((far.length - 1) * 0.95)]!;
    reach = STEPS.find((step) => step >= most * 1.1) ?? STEPS[STEPS.length - 1]!;
  } else {
    unit = { v: roundUp(spread("v")), i: roundUp(spread("i")) };
  }

  const scale = radius / reach;
  const edge = radius - 3;
  const place = (d: Dot): [number, number] => {
    const [x, y] = [((d.v - middle.v) / unit.v) * scale, (-(d.i - middle.i) / unit.i) * scale];
    const out = Math.hypot(x, y) / edge;
    return out > 1 ? [px(x / out), px(y / out)] : [px(x), px(y)];
  };
  const drawn = (part: Dot[]): string => part.map((d) => `M${place(d).join(" ")}h0`).join("");
  const n = dots.length;
  return {
    ages: [
      drawn(dots.slice(0, -50)),
      drawn(dots.slice(Math.max(0, n - 50), Math.max(0, n - 10))),
      drawn(dots.slice(-10)),
    ],
    turned: drawn(turned),
    square: usable ? px(scale) : null,
    rim: usable ? null : unit,
    count: all.length,
  };
}

/** Where the two lines from a point just touch a circle, or null from inside. */
export function tangents(
  from: { x: number; y: number },
  circle: { x: number; y: number; r: number },
): [string, string] | null {
  const [dx, dy] = [from.x - circle.x, from.y - circle.y];
  const distance = Math.hypot(dx, dy);
  if (distance <= circle.r) return null;
  const along = Math.atan2(dy, dx);
  const open = Math.acos(circle.r / distance);
  const touch = (angle: number): string =>
    `${px(circle.x + circle.r * Math.cos(angle))} ${px(circle.y + circle.r * Math.sin(angle))}`;
  return [touch(along + open), touch(along - open)];
}
