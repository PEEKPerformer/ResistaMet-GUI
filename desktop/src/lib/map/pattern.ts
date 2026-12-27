// Where to put the probe next, for somebody who measures every film at the
// same places: five points, or nine. A suggestion: any other place will do.

import { edgeClearanceS, outlineHalfExtents, roundMm, type Outline, type Point } from "./geometry.ts";

export type Pattern = "free" | "five" | "nine";

/** On a circle, as fractions of the radius: the centre, then rings from +x
 *  anticlockwise. On a rectangle, of half the length and half the width.
 *  Nine reach two thirds of the way out, where the edge still costs less than
 *  1 % on a 50 mm wafer with a 40 mil probe. */
const D = Math.SQRT1_2;
const third = 1 / 3;
const POINTS: Record<"circle" | "rectangle", Record<Exclude<Pattern, "free">, readonly (readonly [number, number])[]>> = {
  circle: {
    five: [[0, 0], [0.5, 0], [0, 0.5], [-0.5, 0], [0, -0.5]],
    nine: [[0, 0], [third, 0], [0, third], [-third, 0], [0, -third], [2 * third * D, 2 * third * D], [-2 * third * D, 2 * third * D], [-2 * third * D, -2 * third * D], [2 * third * D, -2 * third * D]],
  },
  rectangle: {
    five: [[0, 0], [0.5, 0.5], [-0.5, 0.5], [-0.5, -0.5], [0.5, -0.5]],
    nine: [[0, 0], [2 * third, 0], [2 * third, 2 * third], [0, 2 * third], [-2 * third, 2 * third], [-2 * third, 0], [-2 * third, -2 * third], [0, -2 * third], [2 * third, -2 * third]],
  },
};

/** The nearest a tip comes to an edge, in tip spacings. */
const CLEAR_S = 1;

/** The places in the order they are measured, mm. Drawn in towards the centre
 *  on a film so small that a tip would come off it; none without an outline. */
export function patternPoints(pattern: Pattern, outline: Outline | null, angleDeg: number, spacingMm: number): Point[] {
  const half = outline && outlineHalfExtents(outline);
  if (pattern === "free" || !outline || outline.shape === "unbounded" || !half) return [];
  for (let reach = 1; reach > 0.3; reach -= 0.05) {
    const points = POINTS[outline.shape][pattern].map(([x, y]) => ({ x: roundMm(x * reach * half.x, 0.1), y: roundMm(y * reach * half.y, 0.1) }));
    if (points.every((p) => (edgeClearanceS(outline, p, angleDeg, spacingMm) ?? 0) >= CLEAR_S)) return points;
  }
  return [];
}

export interface NextPoint {
  at: Point;
  /** "3 of 5". */
  number: number;
  of: number;
}

/** The first place no spot is at yet. A spot somebody moved a little, off a
 *  scratch, was still for the place it is nearest. */
export function nextPoint(points: readonly Point[], measured: readonly Point[]): NextPoint | null {
  const apart = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y);
  const closest = Math.min(...points.flatMap((a, i) => points.slice(i + 1).map((b) => apart(a, b))));
  const at = points.findIndex((point) => !measured.some((spot) => apart(spot, point) < closest / 3));
  return at === -1 ? null : { at: points[at]!, number: at + 1, of: points.length };
}
