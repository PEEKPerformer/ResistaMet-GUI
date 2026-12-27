// The V-I plane in pixels: values in, SVG path data out.

import { atDecades, decadeExponents, decades, LINEAR_I, LINEAR_V } from "./axis.ts";
import { currentAt, exitPoint, outline, voltageAt, type Corner, type Envelope } from "./envelope.ts";
import { sourceSpan, type Ask, type Point } from "./operating.ts";

export interface XY {
  x: number;
  y: number;
}

export interface Rect {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

export interface Frame extends Rect {
  /** Zero volts and zero amps. */
  cx: number;
  cy: number;
  x: (volts: number) => number;
  y: (amps: number) => number;
}

/** One decimal: finer than a screen shows, and short in the DOM. */
export const px = (n: number): number => Math.round(n * 10) / 10;
export const at = (x: number, y: number): string => `${px(x)} ${px(y)}`;

/** Fits the model's range into `area`, with zero amps `originY` of the way
 *  down. Beyond one half, what is under zero runs off the bottom, and a run
 *  that stays in the first quadrant gets the room. A value outside the range
 *  is drawn outside it, by `overhang` pixels at the most. */
export function frameOf(area: Rect, range: { maxV: number; maxI: number }, originY = 0.5, overhang = 0): Frame {
  const cx = (area.left + area.right) / 2;
  const cy = area.top + (area.bottom - area.top) * originY;
  const [across, up] = [area.right - cx, cy - area.top];
  const perVolt = across / decades(range.maxV, LINEAR_V);
  const perAmp = up / decades(range.maxI, LINEAR_I);
  const within = (d: number, reach: number): number => Math.max(-reach, Math.min(reach, d));
  return {
    ...area,
    cx,
    cy,
    x: (volts) => cx + within(perVolt * decades(volts, LINEAR_V), across + overhang),
    y: (amps) => cy - within(perAmp * decades(amps, LINEAR_I), up + overhang),
  };
}

/** The model's outline in all four quadrants, closed. */
export function outlinePath(frame: Frame, envelope: Envelope): string {
  const quarter = outline(envelope);
  const back = [...quarter].reverse();
  // Clockwise from the top; every second quarter runs the other way round.
  const turns: [number, number, Corner[]][] = [
    [1, 1, quarter],
    [1, -1, back],
    [-1, -1, quarter],
    [-1, 1, back],
  ];
  const points = turns.flatMap(([sv, si, corners]) => corners.map((c) => at(frame.x(sv * c.v), frame.y(si * c.i))));
  // Neighbouring quarters share their end, and so do the last and the first.
  return `M${points.filter((p, k) => p !== points.at(k - 1)).join("L")}Z`;
}

/** A dot at every whole decade the model reaches, for round line caps. */
export function graticule(frame: Frame, envelope: Envelope): string {
  let d = "";
  for (const ev of decadeExponents(LINEAR_V, envelope.maxV)) {
    for (const ei of decadeExponents(LINEAR_I, currentAt(envelope, 10 ** ev))) {
      for (const sv of [1, -1]) {
        for (const si of [1, -1]) d += `M${at(frame.x(sv * 10 ** ev), frame.y(si * 10 ** ei))}h0`;
      }
    }
  }
  return d;
}

/** The load line V = I x R from zero to `toV`. It is straight where both axes
 *  are linear and where both are logarithmic, and curved between the two. */
export function loadLine(frame: Frame, ohms: number, toV: number): string {
  const sign = toV < 0 ? -1 : 1;
  const end = Math.abs(toV);
  const first = Math.min(LINEAR_V, LINEAR_I * ohms, end);
  const second = Math.min(Math.max(LINEAR_V, LINEAR_I * ohms), end);
  const [from, to] = [decades(first, LINEAR_V), decades(second, LINEAR_V)];
  const pieces = Math.ceil((to - from) * 10);
  const stops = [first];
  for (let k = 1; k <= pieces; k++) stops.push(atDecades(from + ((to - from) * k) / pieces, LINEAR_V));
  if (second < end) stops.push(end);
  return `M${at(frame.cx, frame.cy)}L${stops.map((v) => at(frame.x(sign * v), frame.y((sign * v) / ohms))).join("L")}`;
}

/** The resistance scale along the outline, from `from` to `to` ohms. */
export function scalePath(frame: Frame, envelope: Envelope, from: number, to: number): string {
  const between = outline(envelope).filter((c) => c.v / c.i > from && c.v / c.i < to);
  const points = [exitPoint(envelope, from), ...between, exitPoint(envelope, to)];
  return `M${points.map((p) => at(frame.x(p.v), frame.y(p.i))).join("L")}`;
}

/** The decades of the resistance scale worth naming, thousands first. */
export function scaleExponents(envelope: Envelope): number[] {
  const last = Math.round(Math.log10(envelope.maxV / LINEAR_I));
  const all = Array.from({ length: last + 4 }, (_, k) => k - 3);
  return [...all.filter((e) => e % 3 === 0), ...all.filter((e) => e % 3 !== 0)];
}

export interface Label {
  text: string;
  x: number;
  y: number;
  anchor: "start" | "middle" | "end";
}

/** The type size labels are given room for: the largest --type-axis. */
export const LABEL_SIZE = 15;

/** The width of a character over the type size, in the app's typeface. */
export const CHARACTER = 0.48;

/** The room a label takes. */
export function labelBox(label: Label): Rect {
  const width = label.text.length * LABEL_SIZE * CHARACTER;
  const left = label.x - { start: 0, middle: width / 2, end: width }[label.anchor];
  return { left, right: left + width, top: label.y - LABEL_SIZE * 0.8, bottom: label.y + LABEL_SIZE * 0.25 };
}

export function overlap(a: Rect, b: Rect, gap = 0): boolean {
  return a.left < b.right + gap && b.left < a.right + gap && a.top < b.bottom + gap && b.top < a.bottom + gap;
}

/** A label outside the scale at a resistance: above its top edges, to the
 *  right of its sides, `off` pixels from the line. */
export function scaleLabel(frame: Frame, envelope: Envelope, ohms: number, text: string, off: number): Label {
  const p = exitPoint(envelope, ohms);
  const [x, y] = [frame.x(p.v), frame.y(p.i)];
  return p.edge === "top"
    ? { text, x: px(x), y: px(y - off), anchor: "middle" }
    : { text, x: px(x + off), y: px(y + LABEL_SIZE * 0.3), anchor: "start" };
}

/** Of labels in order of importance, those that fit beside the ones before. */
export function placed(labels: Label[], bounds: Rect): Label[] {
  const taken: Rect[] = [];
  return labels.filter((label) => {
    const box = labelBox(label);
    const inside =
      box.left >= bounds.left && box.right <= bounds.right && box.top >= bounds.top && box.bottom <= bounds.bottom;
    if (!inside || taken.some((other) => overlap(box, other, 5))) return false;
    taken.push(box);
    return true;
  });
}

/** One box of the ask by its corners: `start` and `level` on the axis of the
 *  sourced quantity, `corner` where the level meets the limit, `foot` where
 *  the limit begins. */
export interface Box {
  start: Point;
  level: Point;
  corner: Point;
  foot: Point;
  sign: 1 | -1;
}

/** The ask as a box in each quadrant a passive sample would answer in. With no
 *  limit known it runs to the model's own. None while the level is not known. */
export function boxesOf(ask: Ask, envelope: Envelope): Box[] {
  const span = sourceSpan(ask);
  if (span === null) return [];
  const [lo, hi] = span;
  const swept = ask.drive.kind === "sweep";
  const sides: [1 | -1, number, number][] = [];
  if (hi > 0 || (lo === hi && hi === 0)) sides.push([1, swept ? Math.max(lo, 0) : 0, hi]);
  if (lo < 0) sides.push([-1, swept ? Math.min(hi, 0) : 0, lo]);
  return sides.map(([sign, from, to]) => {
    const most = ask.source === "current" ? voltageAt(envelope, to) : currentAt(envelope, to);
    const limit = sign * Math.abs(ask.limit ?? most);
    const point = (sourced: number, limited: number): Point =>
      ask.source === "current" ? { v: limited, i: sourced } : { v: sourced, i: limited };
    return { start: point(from, 0), level: point(to, 0), corner: point(to, limit), foot: point(from, limit), sign };
  });
}

interface BoxPaths {
  /** The sourced level, and the way to it. */
  source: string;
  /** The limit, from where the level meets it. */
  limit: string;
  /** Closes the box. */
  base: string;
  hatch: string;
  area: string;
}

export function boxPaths(frame: Frame, box: Box, tick: number): BoxPaths {
  const pixel = (p: Point): XY => ({ x: frame.x(p.v), y: frame.y(p.i) });
  const [s, l, c, f] = [pixel(box.start), pixel(box.level), pixel(box.corner), pixel(box.foot)];
  return {
    source: `M${at(s.x, s.y)}L${at(l.x, l.y)}L${at(c.x, c.y)}`,
    limit: `M${at(c.x, c.y)}L${at(f.x, f.y)}`,
    base: `M${at(f.x, f.y)}L${at(s.x, s.y)}`,
    hatch: hatching(c, f, box.sign, tick),
    area: `M${at(s.x, s.y)}L${at(l.x, l.y)}L${at(c.x, c.y)}L${at(f.x, f.y)}Z`,
  };
}

/** Slanted ticks behind a wall, the way a drawing marks a stop. The wall is
 *  vertical or horizontal; `sign` is 1 when it is right of or above zero. */
export function hatching(a: XY, b: XY, sign: 1 | -1, tick: number): string {
  const slant = `l${px(sign * tick * 0.8)} ${px(-sign * tick * 0.8)}`;
  const vertical = Math.abs(a.x - b.x) < Math.abs(a.y - b.y);
  const [from, to] = vertical ? [Math.min(a.y, b.y), Math.max(a.y, b.y)] : [Math.min(a.x, b.x), Math.max(a.x, b.x)];
  // A tick starts on the wall and leans off it; the ones at the ends must not
  // lean past the wall's own length.
  const lead = vertical === sign > 0 ? tick : 0;
  let d = "";
  for (let k = from + lead; k <= to - (tick - lead); k += tick) d += `M${vertical ? at(a.x, k) : at(k, a.y)}${slant}`;
  return d;
}

/** The parts of the plane at or above the voltage that is dangerous to touch,
 *  on the sides where what is asked for can get there: on a 1 V screen there
 *  is nothing to warn of. None when the model does not reach it, or for a
 *  threshold of 0, which switches the warning off. */
export function hazardBands(frame: Frame, envelope: Envelope, thresholdV: number, boxes: readonly Box[]): Rect[] {
  if (!(thresholdV > 0) || thresholdV >= envelope.maxV) return [];
  const [top, bottom] = [frame.y(envelope.maxI), frame.y(-envelope.maxI)];
  return boxes
    .filter(({ corner }) => Math.abs(corner.v) >= thresholdV)
    .map(({ sign }) =>
      sign > 0
        ? { left: frame.x(thresholdV), right: frame.x(envelope.maxV), top, bottom }
        : { left: frame.x(-envelope.maxV), right: frame.x(-thresholdV), top, bottom },
    );
}
