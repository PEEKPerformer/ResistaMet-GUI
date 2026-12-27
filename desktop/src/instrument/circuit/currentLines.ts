// Current lines in a thin sheet, for the drawing. A picture, not a result:
// nothing measured is worked out from it.
//
// The field is the exact one of a uniform thin sheet with insulating edges, a
// point source and a point sink: the same images as calculations_geometry.py,
// one at the inverse point for a disc, a lattice for a rectangle. Every line
// leaves the source at an equal angle from the next, and close to a point
// source the current is the same in every direction, so every line carries the
// same share of the current and the lines crowd where the current does.

import type { Outline, Point } from "../../lib/map/geometry.ts";

/** Current density at a point, for unit current over 2 pi. */
export type Field = (p: Point) => Point;

/** The field of one source without its images: 1 / r, away from it. */
function pointField(p: Point, source: Point): Point {
  const x = p.x - source.x;
  const y = p.y - source.y;
  const r2 = x * x + y * y;
  return r2 > 0 ? { x: x / r2, y: y / r2 } : { x: 0, y: 0 };
}

const difference = (a: Point, b: Point): Point => ({ x: a.x - b.x, y: a.y - b.y });
const sum = (points: Point[]): Point => points.reduce((a, b) => ({ x: a.x + b.x, y: a.y + b.y }), { x: 0, y: 0 });

/** One image at the inverse point. The source at the centre has it at
 *  infinity, where it does nothing; what a single source would pile up at the
 *  rim cancels between the source and the sink. */
function discField(radius: number, p: Point, source: Point): Point {
  const r2 = source.x ** 2 + source.y ** 2;
  const direct = pointField(p, source);
  if (r2 < 1e-18 * radius ** 2) return direct;
  const k = radius ** 2 / r2;
  return sum([direct, pointField(p, { x: source.x * k, y: source.y * k })]);
}

/** Equal sources along x, `period` apart, with one of them at `source`: the
 *  sum of 1 / z over the row is (pi / period) cot(pi z / period). */
function rowField(period: number, p: Point, source: Point): Point {
  const u = (Math.PI / period) * (p.x - source.x);
  const v = (Math.PI / period) * (p.y - source.y);
  if (Math.abs(v) > 20) return { x: 0, y: (Math.PI / period) * Math.sign(v) };
  const below = Math.cosh(2 * v) - Math.cos(2 * u);
  if (!(below > 0)) return { x: 0, y: 0 };
  return { x: ((Math.PI / period) * Math.sin(2 * u)) / below, y: ((Math.PI / period) * Math.sinh(2 * v)) / below };
}

/** Image rows on each side of the sample. Rows run along the shorter side, so
 *  the nth adds less than exp(-2 pi n) of what is there. */
const IMAGE_ROWS = 4;

function rectangleField(across: number, along: number, p: Point, source: Point): Point {
  const rows: Point[] = [];
  for (let n = -IMAGE_ROWS; n <= IMAGE_ROWS; n++) {
    for (const y of [source.y + 2 * n * along, along - source.y + 2 * n * along]) {
      rows.push(rowField(2 * across, p, { x: source.x, y }), rowField(2 * across, p, { x: across - source.x, y }));
    }
  }
  return sum(rows);
}

/** The field of a current that enters the sample at `source` and leaves at
 *  `sink`, both on it. Coordinates as in lib/map/geometry.ts: from the centre
 *  of the sample, a rectangle's length along x. */
export function sheetField(outline: Outline, source: Point, sink: Point): Field {
  if (outline.shape === "circle") {
    const radius = outline.diameterMm / 2;
    return (p) => difference(discField(radius, p, source), discField(radius, p, sink));
  }
  if (outline.shape === "rectangle") {
    const { lengthMm, widthMm } = outline;
    if (lengthMm <= widthMm) return (p) => difference(rectangleField(lengthMm, widthMm, p, source), rectangleField(lengthMm, widthMm, p, sink));
    // The physics does not know which side is called x.
    const swap = (q: Point): Point => ({ x: q.y, y: q.x });
    const [from, to] = [swap(source), swap(sink)];
    return (p) => swap(difference(rectangleField(widthMm, lengthMm, swap(p), from), rectangleField(widthMm, lengthMm, swap(p), to)));
  }
  return (p) => difference(pointField(p, source), pointField(p, sink));
}

const MAX_STEPS = 1500;
/** A step, as a part of the distance to the nearer tip. */
const STEP = 0.05;

/** Follow the field from the source to within `near` of the sink. The line
 *  leaves the source at `angle` (radians, anticlockwise). */
export function streamline(field: Field, source: Point, sink: Point, angle: number, near: number): Point[] {
  const along = (p: Point, length: number): Point => {
    const e = field(p);
    const size = Math.hypot(e.x, e.y) || 1;
    return { x: (e.x / size) * length, y: (e.y / size) * length };
  };
  let p: Point = { x: source.x + near * Math.cos(angle), y: source.y + near * Math.sin(angle) };
  const line = [source, p];
  for (let n = 0; n < MAX_STEPS; n++) {
    const toSink = Math.hypot(p.x - sink.x, p.y - sink.y);
    if (toSink <= near) return [...line, sink];
    const step = STEP * Math.min(toSink, Math.hypot(p.x - source.x, p.y - source.y)) + near / 4;
    const half = along(p, step / 2);
    const whole = along({ x: p.x + half.x, y: p.y + half.y }, step);
    p = { x: p.x + whole.x, y: p.y + whole.y };
    line.push(p);
  }
  return line;
}

/** The lines of a four-point probe: in at its first tip, out at its last. */
export function probeLines(outline: Outline, first: Point, last: Point, count = 24): Point[][] {
  const field = sheetField(outline, first, last);
  const axis = Math.atan2(last.y - first.y, last.x - first.x);
  const near = Math.hypot(last.x - first.x, last.y - first.y) / 60;
  return Array.from({ length: count }, (_, k) => streamline(field, first, last, axis + ((k + 0.5) / count) * 2 * Math.PI, near));
}

const UNIT_SQUARE: Outline = { shape: "rectangle", widthMm: 1, lengthMm: 1 };

/** The lines between two corners of a unit square centred on the origin. */
export function cornerLines(source: Point, sink: Point, count = 9): Point[][] {
  const field = sheetField(UNIT_SQUARE, source, sink);
  // A corner opens over a quarter turn about the diagonal.
  const inward = Math.atan2(-source.y, -source.x);
  return Array.from({ length: count }, (_, k) => streamline(field, source, sink, inward + ((k + 0.5) / count - 0.5) * (Math.PI / 2), 0.012));
}
