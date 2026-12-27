// Drawing helpers shared by the circuit's pictures: SVG path strings and
// points on them. Pixels, y down. Pure.

import { num, type Point } from "../../lib/map/geometry.ts";

const at = (p: Point): string => `${num(p.x)} ${num(p.y)}`;

const between = (a: Point, b: Point, fraction: number): Point => ({ x: a.x + (b.x - a.x) * fraction, y: a.y + (b.y - a.y) * fraction });

export const distance = (a: Point, b: Point): number => Math.hypot(b.x - a.x, b.y - a.y);

/** Straight runs through `points`, each corner rounded by up to `radius`. */
export function roundedPath(points: Point[], radius: number): string {
  const corners = points.slice(1, -1).map((corner, i) => {
    const before = points[i]!;
    const after = points[i + 2]!;
    const inward = distance(corner, before);
    const outward = distance(corner, after);
    const cut = Math.min(radius, inward / 2, outward / 2);
    if (!(cut > 0)) return `L${at(corner)}`;
    return `L${at(between(corner, before, cut / inward))}Q${at(corner)} ${at(between(corner, after, cut / outward))}`;
  });
  return `M${at(points[0]!)}${corners.join("")}L${at(points[points.length - 1]!)}`;
}

export function polyline(points: Point[]): string {
  return `M${points.map(at).join("L")}`;
}

/** The point a fraction of the way along `points`, and the direction of
 *  travel there in degrees (0 to the right, 90 down). */
export function pointAlong(points: Point[], fraction: number): { at: Point; degrees: number } {
  const lengths = points.slice(1).map((p, i) => distance(points[i]!, p));
  let left = fraction * lengths.reduce((sum, length) => sum + length, 0);
  let leg = 0;
  while (leg < lengths.length - 1 && left > lengths[leg]!) left -= lengths[leg++]!;
  const a = points[leg]!;
  const b = points[leg + 1]!;
  return {
    at: between(a, b, lengths[leg]! > 0 ? left / lengths[leg]! : 0),
    degrees: (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI,
  };
}

/** The middle of the longest straight run, clear of every corner. */
export function middleOfLongest(points: Point[]): { at: Point; degrees: number } {
  const legs = points.slice(1).map((p, i) => [points[i]!, p]);
  return pointAlong(legs.reduce((longest, leg) => (distance(leg[0]!, leg[1]!) > distance(longest[0]!, longest[1]!) ? leg : longest)), 0.5);
}

/** The two lines that touch both circles from outside, as a magnifier's lines
 *  do. null when one circle holds the other. */
export function outerTangents(a: Point, ra: number, b: Point, rb: number): [[Point, Point], [Point, Point]] | null {
  const d = distance(a, b);
  if (!(d > Math.abs(ra - rb))) return null;
  const axis = Math.atan2(b.y - a.y, b.x - a.x);
  const lean = Math.acos((ra - rb) / d);
  const touch = (side: 1 | -1): [Point, Point] => {
    const nx = Math.cos(axis + side * lean);
    const ny = Math.sin(axis + side * lean);
    return [
      { x: a.x + ra * nx, y: a.y + ra * ny },
      { x: b.x + rb * nx, y: b.y + rb * ny },
    ];
  };
  return [touch(1), touch(-1)];
}

/** `text` cut to about `width` pixels at `size`. The typeface is condensed:
 *  0.5 em is a little more than its average glyph. */
export function fitted(text: string, width: number, size: number): string {
  const room = Math.floor(width / (0.5 * size));
  return text.length <= room ? text : `${text.slice(0, Math.max(1, room - 1)).trimEnd()}…`;
}
