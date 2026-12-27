// A sweep's curve on the plane: its points, its paper and its paths.

import { project, type Scale } from "../../lib/plot/axis.ts";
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
  /** What the backend says about it: "OK", or why it is in no result. */
  flag: string;
}

/** A leg's points in measured order. Null where there is no reading, so that a
 *  line drawn through them breaks instead of bridging the hole. */
export function pointsOf(leg: Leg): (CurvePoint | null)[] {
  return leg.voltages.map((v, k) => {
    const i = leg.currents[k];
    return isReading(v) && isReading(i) ? { v, i, flag: leg.compliance[k] ?? "OK" } : null;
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

export interface CurveFrame extends Rect {
  scales: { v: Scale; i: Scale };
  /** NaN for a value the axis has no place for: zero, on a logarithmic one. */
  x: (volts: number) => number;
  y: (amps: number) => number;
}

export function curveFrame(area: Rect, v: Scale, i: Scale): CurveFrame {
  return {
    ...area,
    scales: { v, i },
    x: (volts) => project(volts, v, area.left, area.right),
    y: (amps) => project(amps, i, area.bottom, area.top),
  };
}

/** A leg as drawing instructions, in measured order. */
export function legPaths(
  frame: CurveFrame,
  points: (CurvePoint | null)[],
): { line: string; dots: string; stopped: string } {
  let line = "";
  let dots = "";
  let stopped = "";
  let pen = "M";
  for (const p of points) {
    const [x, y] = p === null ? [NaN, NaN] : [frame.x(p.v), frame.y(p.i)];
    if (p === null || Number.isNaN(x + y)) {
      pen = "M";
      continue;
    }
    line += pen + at(x, y);
    pen = "L";
    if (p.flag !== "OK") stopped += ring(x, y, 4);
    else dots += `M${at(x, y)}h0`;
  }
  return { line, dots, stopped };
}

export const ring = (x: number, y: number, r: number): string =>
  `M${at(x - r, y)}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0`;

/** Where along a drawn leg an arrowhead goes, and which way it points: `share`
 *  of the way along what is on the paper, by its length on the screen. Null
 *  for a leg too short to have a direction. */
export function headingAt(
  frame: CurveFrame,
  points: (CurvePoint | null)[],
  share: number,
): (XY & { degrees: number }) | null {
  const spots = points.map((p) => {
    const [x, y] = p === null ? [NaN, NaN] : [frame.x(p.v), frame.y(p.i)];
    return x >= frame.left && x <= frame.right && y >= frame.top && y <= frame.bottom ? { x, y } : null;
  });
  const strokes = spots.slice(1).flatMap((to, k) => {
    const from = spots[k];
    if (!from || !to) return [];
    const [dx, dy] = [to.x - from.x, to.y - from.y];
    return [{ ...from, dx, dy, length: Math.hypot(dx, dy) }];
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

/** The line v = offset + ohms x i across the paper. Straight on plain axes; on
 *  a logarithmic one it is not, and may leave the paper and come back. `signs`
 *  are the directions the sweep went in: on a logarithmic voltage axis both
 *  lie on the same side. */
export function fitPath(frame: CurveFrame, ohms: number, offsetV: number, signs: readonly (1 | -1)[]): string {
  if (!Number.isFinite(ohms) || ohms === 0 || !Number.isFinite(offsetV)) return "";
  const { v, i } = frame.scales;
  if (!v.log && !i.log) {
    const ends = fitEnds({ v: [v.min, v.max], i: [i.min, i.max] }, ohms, offsetV);
    return ends === null ? "" : `M${ends.map((p) => at(frame.x(p.v), frame.y(p.i))).join("L")}`;
  }
  // Even steps along the voltage axis.
  const STEPS = 160;
  let d = "";
  for (const sign of v.log ? signs : [1]) {
    let pen = "M";
    for (let k = 0; k <= STEPS; k++) {
      const volts = sign * (v.log ? v.min * (v.max / v.min) ** (k / STEPS) : v.min + ((v.max - v.min) * k) / STEPS);
      const [x, y] = [frame.x(volts), frame.y((volts - offsetV) / ohms)];
      if (Number.isNaN(x + y)) pen = "M";
      else {
        d += pen + at(x, y);
        pen = "L";
      }
    }
  }
  return d;
}

/** What a leg is called: by the way it went, and "Back" for the second. */
export function legName({ direction, voltages, currents }: Leg): string {
  if (direction === "reverse") return "Back";
  const rise = (values: readonly number[]): number => values[values.length - 1]! - values[0]!;
  // Either quantity tells; an open circuit has no current to go by.
  return (rise(voltages) || rise(currents)) < 0 ? "Down" : "Up";
}

/** The line v = offset + ohms x i, cut to the window; null when it misses it. */
export function fitEnds(
  window: Pick<Window, "v" | "i">,
  ohms: number,
  offsetV: number,
): [{ v: number; i: number }, { v: number; i: number }] | null {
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
