// The I-V face: the same plane with plain axes, for a curve.

import { isReading, sourceSpan, type Ask } from "./operating.ts";
import { at, px, type Rect, type XY } from "./planeGeometry.ts";

/** One leg of a sweep as the backend sends it, in the order it was measured. */
export interface Leg {
  direction: "forward" | "reverse";
  voltages: readonly number[];
  currents: readonly number[];
  /** Per point: "OK", or anything else when the source was at its limit. */
  compliance: readonly string[];
}

export interface CurvePoint {
  v: number;
  i: number;
  atLimit: boolean;
}

/** A leg's points in measured order. Null where there is no reading, so that a
 *  line drawn through them breaks instead of bridging the hole. */
export function pointsOf(leg: Leg): (CurvePoint | null)[] {
  return leg.voltages.map((v, k) => {
    const i = leg.currents[k];
    return isReading(v) && isReading(i) ? { v, i, atLimit: (leg.compliance[k] ?? "OK") !== "OK" } : null;
  });
}

export interface Window {
  v: [number, number];
  i: [number, number];
  /** The limit is on the paper, at the upper and at the lower end. */
  walls: { upper: boolean; lower: boolean };
}

const DIGITS = [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];

/** The next round number away from zero, so that the scale holds still while
 *  points come in. */
export function roundOut(x: number): number {
  if (x === 0) return 0;
  const power = 10 ** Math.floor(Math.log10(Math.abs(x)));
  const digit = Math.abs(x) / power;
  return Math.sign(x) * DIGITS.find((d) => d >= digit * (1 - 1e-9))! * power;
}

const NOTHING: [number, number] = [-1, 1];

/** The part of the plane to show: every point, the whole sourced range, and
 *  the limit when the curve comes within reach of it or is still to come. */
export function windowOf(ask: Ask | null, points: CurvePoint[]): Window {
  const span = ask === null ? null : sourceSpan(ask);
  const limit = ask?.limit ? Math.abs(ask.limit) : null;
  const bySource = ask?.source ?? "voltage";
  const across = (p: CurvePoint): number => (bySource === "voltage" ? p.v : p.i);
  const along = (p: CurvePoint): number => (bySource === "voltage" ? p.i : p.v);

  const [lo, hi] = bounds([...points.map(across), ...(span ?? [])]);
  const [low, high] = bounds(points.map(along));
  const tallest = Math.max(Math.abs(low), Math.abs(high));
  const showLimit = limit !== null && (points.length === 0 || tallest >= 0.4 * limit);
  const walls = {
    upper: showLimit && (points.length === 0 ? hi > 0 : high >= 0.4 * limit),
    lower: showLimit && (points.length === 0 ? lo < 0 : low <= -0.4 * limit),
  };
  const measured: [number, number] = [
    Math.min(walls.lower ? -limit! : roundOut(low), low),
    Math.max(walls.upper ? limit! : roundOut(high), high),
  ];
  const source = paper([lo, hi]);
  const answer = paper(measured);
  return bySource === "voltage" ? { v: source, i: answer, walls } : { v: answer, i: source, walls };
}

function bounds(values: number[]): [number, number] {
  let [lo, hi] = [Infinity, -Infinity];
  for (const x of values) {
    if (x < lo) lo = x;
    if (x > hi) hi = x;
  }
  return lo > hi ? [0, 0] : [lo, hi];
}

/** Zero belongs on the paper unless the whole range is far from it. */
function paper([lo, hi]: [number, number]): [number, number] {
  if (lo === 0 && hi === 0) return NOTHING;
  if (lo > 0 && lo <= hi - lo) lo = 0;
  if (hi < 0 && -hi <= hi - lo) hi = 0;
  if (lo === hi) return lo > 0 ? [0, hi] : [lo, 0];
  return [lo, hi];
}

export interface Linear extends Rect {
  x: (volts: number) => number;
  y: (amps: number) => number;
}

/** Fits the window into the area, with `inset` pixels between the outermost
 *  points and the edge where no wall stands. */
export function linearFrame(area: Rect, window: Window): Linear {
  const across = (area.right - area.left) / (window.v[1] - window.v[0]);
  const up = (area.bottom - area.top) / (window.i[1] - window.i[0]);
  return {
    ...area,
    x: (volts) => area.left + (volts - window.v[0]) * across,
    y: (amps) => area.bottom - (amps - window.i[0]) * up,
  };
}

/** A leg as drawing instructions, in measured order. */
export function legPaths(
  frame: Linear,
  points: (CurvePoint | null)[],
): { line: string; dots: string; stopped: string } {
  let line = "";
  let dots = "";
  let stopped = "";
  let pen = "M";
  for (const p of points) {
    if (p === null) {
      pen = "M";
      continue;
    }
    const [x, y] = [frame.x(p.v), frame.y(p.i)];
    line += pen + at(x, y);
    pen = "L";
    if (p.atLimit) stopped += ring(x, y, 4);
    else dots += `M${at(x, y)}h0`;
  }
  return { line, dots, stopped };
}

export const ring = (x: number, y: number, r: number): string =>
  `M${at(x - r, y)}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0`;

/** Where along a drawn leg an arrowhead goes, and which way it points: `share`
 *  of the way along the line, by its length on the screen. Null for a leg too
 *  short to have a direction. */
export function headingAt(
  frame: Linear,
  points: (CurvePoint | null)[],
  share: number,
): (XY & { degrees: number }) | null {
  const strokes = points.slice(1).flatMap((to, k) => {
    const from = points[k];
    if (!from || !to) return [];
    const [x, y] = [frame.x(from.v), frame.y(from.i)];
    const [dx, dy] = [frame.x(to.v) - x, frame.y(to.i) - y];
    return [{ x, y, dx, dy, length: Math.hypot(dx, dy) }];
  });
  const total = strokes.reduce((sum, stroke) => sum + stroke.length, 0);
  if (total < 40) return null;
  let left = total * share;
  for (const { x, y, dx, dy, length } of strokes) {
    if (left <= length) {
      const part = left / length;
      return { x: px(x + dx * part), y: px(y + dy * part), degrees: Math.round((Math.atan2(dy, dx) * 180) / Math.PI) };
    }
    left -= length;
  }
  return null;
}

/** The line v = offset + ohms x i, cut to the window; null when it misses it. */
export function fitEnds(
  window: Window,
  ohms: number,
  offsetV: number,
): [{ v: number; i: number }, { v: number; i: number }] | null {
  if (!Number.isFinite(ohms) || ohms === 0 || !Number.isFinite(offsetV)) return null;
  // Both ends as currents, so that the cut is one comparison.
  const [a, b] = window.v.map((v) => (v - offsetV) / ohms).sort((m, n) => m - n) as [number, number];
  const [from, to] = [Math.max(a, window.i[0]), Math.min(b, window.i[1])];
  return from < to
    ? [
        { v: offsetV + from * ohms, i: from },
        { v: offsetV + to * ohms, i: to },
      ]
    : null;
}
