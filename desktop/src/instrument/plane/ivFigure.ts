// The I-V curve of a sweep, laid out: the plane with plain or logarithmic
// axes, the limit as its walls, every point where the instrument measured it,
// in that order, and earlier curves behind. A description in, a Scene out, so
// that the picture saved to a file is the one on the screen.

import type { Prim } from "../../lib/map/scene.ts";
import { axisLabels, formatEngineering } from "../../lib/format.ts";
import { flagText, isOwnLimit } from "../../lib/reading.ts";
import { autoRange, quantityTicks, type Range, type Scale } from "../../lib/plot/axis.ts";
import { magnitudeLabel, type Frame, type PlotFigure } from "../../lib/plot/figure.ts";
import { linearTicks } from "./axis.ts";
import {
  curveFrame,
  fitPath,
  headingAt,
  legName,
  legPaths,
  pointsOf,
  windowOf,
  type CurveFrame,
  type CurvePoint,
  type Leg,
} from "./ivGeometry.ts";
import type { Ask } from "./operating.ts";
import { at, CHARACTER, hatching, LABEL_SIZE, overlap, px, type Rect } from "./planeGeometry.ts";
import { limitText, setting, sourceText, typeset } from "./planeWords.ts";

/** The backend's straight line, v = offset + ohms x i, and what to call it. */
export interface Fit {
  ohms: number;
  offsetV: number;
  label: string;
}

/** An earlier sweep, to compare with. */
export interface Ghost {
  name: string;
  legs: readonly Leg[];
}

export interface IvDrawing {
  /** The sweep that was asked for. */
  ask: Ask | null;
  /** The limit was read back from the instrument. */
  reported: { limit: boolean };
  /** The legs as they come, in measured order. */
  legs: readonly Leg[];
  /** The sweep is running: its newest point is the output now. */
  live: boolean;
  fits: readonly Fit[];
  ghosts?: readonly Ghost[] | undefined;
  /** Axes that are logarithmic, of the magnitude. */
  log?: { v: boolean; i: boolean } | undefined;
  /** The part of the paper to show; all of it without one. */
  view?: { x: Range; y: Range } | null | undefined;
}

/** Dots on more points than this would run into a band. */
const DOTTED = 400;
const HEADING = 52;

export function ivFigure(drawing: IvDrawing, frame: Frame): PlotFigure {
  const { ask, reported, legs, live, fits, ghosts = [], log = { v: false, i: false } } = drawing;
  const { plot: paper, text: ink, muted, grid, flag, data } = frame.palette;
  const size = frame.text ?? 13;
  const curves = legs.map(pointsOf);
  const { v, i } = scalesOf(drawing, curves.flat());
  const area: Rect = {
    left: 30,
    top: 24 + (frame.heading ? HEADING : 0),
    right: frame.width - 30,
    bottom: frame.height - 24,
  };
  const place = curveFrame(area, v, i);
  const clip = `${frame.id}-paper`;
  const prims: Prim[] = [];
  const text = (x: number, y: number, said: string, more: Partial<Extract<Prim, { kind: "text" }>> = {}): void => {
    prims.push({ kind: "text", x: px(x), y: px(y), text: said, size, weight: 500, fill: muted, halo: paper, ...more });
  };
  /** Room that is written on. */
  const taken: Rect[] = [];
  const drawn = [...legs, ...ghosts.flatMap((ghost) => ghost.legs)].flatMap((leg) => alongLeg(place, pointsOf(leg)));
  const claim = (box: Rect): boolean => {
    if (taken.some((other) => overlap(box, other, 4))) return false;
    if (drawn.some(({ x, y }) => x > box.left - 2 && x < box.right + 2 && y > box.top - 2 && y < box.bottom + 2)) return false;
    taken.push(box);
    return true;
  };

  if (frame.heading) {
    text(area.left, 22, frame.heading.title, { size: 16, weight: 700, fill: ink });
    text(area.left, 42, frame.heading.detail);
  }

  // --- the paper, its grid and axes
  const sheet = { x: area.left, y: area.top, width: area.right - area.left, height: area.bottom - area.top };
  prims.push({ kind: "rect", ...sheet, fill: paper, stroke: muted, strokeWidth: 1.25 });
  const across = ticksOf(v, "V", (area.right - area.left) / 105);
  const up = ticksOf(i, "A", (area.bottom - area.top) / 58);
  prims.push({
    kind: "path",
    d:
      across.map(({ value }) => `M${at(place.x(value), area.top)}V${area.bottom}`).join("") +
      up.map(({ value }) => `M${at(area.left, place.y(value))}H${area.right}`).join(""),
    stroke: grid,
  });
  // The axes cross at zero, or at the paper's edge when zero is off it.
  const zero = { x: px(place.x(origin(v))), y: px(place.y(origin(i))) };
  prims.push({ kind: "path", d: `M${area.left} ${zero.y}H${area.right}M${zero.x} ${area.top}V${area.bottom}`, stroke: muted });

  // --- the limit
  const limit = ask === null ? null : limitText(ask);
  const points = curves.flat().filter((p): p is CurvePoint => p !== null);
  const stopped = points.filter((p) => isOwnLimit(p.flag));
  let walls = 0;
  if (ask?.limit) {
    const flat = ask.source === "voltage";
    const scale = flat ? i : v;
    for (const sign of [1, -1] as const) {
      const where = sign * Math.abs(ask.limit);
      if (!wallShown(scale, where, points.length === 0 ? sweptSide(ask, sign) : true)) continue;
      walls += 1;
      const hit = stopped.some((p) => (flat ? p.i : p.v) * sign > 0 || scale.log);
      const [a, b] = flat
        ? [{ x: area.left, y: place.y(where) }, { x: area.right, y: place.y(where) }]
        : [{ x: place.x(where), y: area.top }, { x: place.x(where), y: area.bottom }];
      const stroke = hit ? flag : ink;
      prims.push({ kind: "path", d: hatching(a, b, sign, 10), stroke, strokeWidth: 1.8 });
      prims.push({ kind: "path", d: `M${at(a.x, a.y)}L${at(b.x, b.y)}`, stroke, strokeWidth: hit ? 4 : 2.2, ...(reported.limit ? {} : { dash: "7 5" }) });
    }
  }

  // --- earlier curves, then this one
  const behind = ghosts.map((ghost) => ({ name: ghost.name, curves: ghost.legs.map(pointsOf) }));
  for (const ghost of behind) {
    const d = ghost.curves.map((curve) => legPaths(place, curve).line).join("");
    if (d) prims.push({ kind: "path", d, stroke: muted, strokeWidth: 1.3, opacity: 0.7, clip });
  }
  for (const fit of fits) {
    const d = fitPath(place, fit.ohms, fit.offsetV, ([1, -1] as const).filter((sign) => points.some((p) => p.v * sign > 0)));
    if (d) prims.push({ kind: "path", d, stroke: muted, strokeWidth: 1.4, dash: "2 5", clip });
  }
  for (const curve of curves) {
    const d = legPaths(place, curve);
    const dotted = curve.length <= DOTTED;
    if (d.line) prims.push({ kind: "path", d: d.line, stroke: data.r, strokeWidth: 2, clip });
    if (d.dots && dotted) prims.push({ kind: "path", d: d.dots, stroke: data.r, strokeWidth: 6, clip });
    if (d.stopped) prims.push({ kind: "path", d: d.stopped, fill: paper, stroke: flag, strokeWidth: 2, clip });
  }

  // --- the words, over everything
  for (const { value, label } of across) text(place.x(value), zero.y + size * 1.2, label, { anchor: "middle", fill: data.v });
  // Left of the current axis there is room, unless the axis is the left edge.
  const left = zero.x - area.left > 60;
  for (const { value, label } of up) text(zero.x + (left ? -9 : 9), place.y(value) + size * 0.3, label, { anchor: left ? "end" : "start", fill: data.i });

  if (limit !== null) {
    const count = stopped.length === 0 ? "" : `, ${stopped.length} ${stopped.length === 1 ? "point" : "points"} at it`;
    const said = walls > 0 ? `limit ${limit}${count}` : `limit ${limit}${count}, off the scale`;
    const x = area.left + (left || walls === 0 || ask?.source !== "voltage" ? 11 : 78);
    text(x, area.top + size * 1.4, said, { weight: 700, fill: ink });
    taken.push(boxOf(said, x, area.top + size * 1.4, "start", size));
  }
  if (log.v) text(area.right - 10, area.bottom - 9, `${magnitudeLabel("V", true)}, log`, { anchor: "end", fill: data.v });
  if (log.i) text(area.left + 11, area.top + size * 2.9, `${magnitudeLabel("I", true)}, log`, { fill: data.i });

  curves.forEach((curve, k) => {
    // Two legs carry their arrowheads apart, or one would lie on the other.
    const heading = headingAt(place, curve, k === 0 ? 0.72 : 0.42);
    if (heading === null) return;
    prims.push({ kind: "polygon", points: arrowhead(heading), fill: data.r, stroke: paper, strokeWidth: 1.5 });
  });
  for (const fit of fits) {
    const spot = roomAlong(place, linePoints(place, fit), fit.label, size, claim);
    if (spot) text(spot.x, spot.y, fit.label, { anchor: spot.anchor });
  }
  for (const ghost of behind) {
    const spot = roomAlong(place, ghost.curves[0] ?? [], ghost.name, size, claim);
    if (spot) text(spot.x, spot.y, ghost.name, { anchor: spot.anchor, fill: muted });
  }
  const newest = live ? points[points.length - 1] : undefined;
  if (newest !== undefined) prims.push({ kind: "circle", cx: px(place.x(newest.v)), cy: px(place.y(newest.i)), r: 7, fill: data.r, stroke: paper, strokeWidth: 2 });

  return {
    scene: {
      width: frame.width,
      height: frame.height,
      fontFamily: frame.palette.fontFamily,
      background: frame.palette.background,
      clips: [{ id: clip, kind: "rect", ...sheet }],
      prims,
    },
    x: { scale: v, from: area.left, to: area.right },
    panels: [{ key: "i", scale: i, top: area.top, bottom: area.bottom }],
  };
}

/** The two axes: the view that was asked for, or all the curve and its box. */
function scalesOf({ ask, log = { v: false, i: false }, view }: IvDrawing, points: (CurvePoint | null)[]): { v: Scale; i: Scale } {
  if (view) return { v: { ...view.x, log: log.v }, i: { ...view.y, log: log.i } };
  const met = points.filter((p): p is CurvePoint => p !== null);
  const window = windowOf(ask, met);
  const scale = (key: "v" | "i"): Scale => {
    if (!log[key]) return { min: window[key][0], max: window[key][1], log: false };
    const sizes = met.map((p) => Math.abs(p[key])).filter((size) => size > 0);
    const limited = ask !== null && (ask.source === "voltage" ? "i" : "v") === key;
    const wall = limited && (window.walls.upper || window.walls.lower) ? Math.abs(ask.limit ?? 0) : 0;
    // Before the first point there is only the box to go by.
    const asked = met.length === 0 ? Math.max(Math.abs(window[key][0]), Math.abs(window[key][1])) : 0;
    const most = sizes.reduce((a, b) => Math.max(a, b), Math.max(wall, asked));
    if (!(most > 0)) return autoRange(null, { log: true });
    if (sizes.length === 0) return { min: most / 1e4, max: most, log: true };
    const range = autoRange({ min: sizes.reduce((a, b) => Math.min(a, b), most), max: most }, { log: true });
    // The wall is the edge of the paper, as it is on a plain axis.
    return wall >= most ? { ...range, max: wall } : range;
  };
  return { v: scale("v"), i: scale("i") };
}

/** Where an axis crosses the other: at zero where the paper has it. */
const origin = ({ min, max, log }: Scale): number => (log ? min : Math.min(max, Math.max(min, 0)));

const sweptSide = (ask: Ask, sign: 1 | -1): boolean => {
  const { drive } = ask;
  return drive.kind !== "sweep" || Math.max(drive.start * sign, drive.stop * sign) > 0;
};

function wallShown(scale: Scale, where: number, swept: boolean): boolean {
  const at = scale.log ? Math.abs(where) : where;
  const slack = (scale.max - scale.min) * 1e-9;
  // On a logarithmic axis both walls are one.
  return swept && !(scale.log && where < 0) && at >= scale.min - slack && at <= scale.max + slack;
}

/** Tick values with their labels, unit and all. Zero is where the axes cross,
 *  and the ends of the paper belong to the walls. */
function ticksOf(scale: Scale, unit: string, count: number): { value: number; label: string }[] {
  const { min, max } = scale;
  if (scale.log) {
    const { at: values, labels } = quantityTicks(scale, unit, Math.max(2, Math.round(count)));
    return values
      .map((value, k) => ({ value, label: typeset(labels[k]!.includes(" ") ? labels[k]! + unit : `${labels[k]} ${unit}`) }))
      .filter(({ value }) => value > min * 1.05 && value < max / 1.05);
  }
  const values = linearTicks(min, max, count);
  const labels = axisLabels(values, unit).map(typeset);
  return values.map((value, k) => ({ value, label: labels[k]! })).filter(({ value }) => value !== 0 && Math.min(value - min, max - value) > (max - min) * 0.02);
}

function boxOf(text: string, x: number, y: number, anchor: "start" | "end", size: number): Rect {
  const width = text.length * Math.min(size, LABEL_SIZE) * CHARACTER;
  const left = anchor === "start" ? x : x - width;
  return { left, right: left + width, top: y - size * 0.8, bottom: y + size * 0.25 };
}

/** Places on a leg's line, a letter's width apart at the most. */
function alongLeg(place: CurveFrame, points: (CurvePoint | null)[]): { x: number; y: number }[] {
  const spots = points.map((p) => (p === null ? null : { x: place.x(p.v), y: place.y(p.i) }));
  return spots.flatMap((to, k) => {
    const from = spots[k - 1];
    if (to === null || !Number.isFinite(to.x + to.y)) return [];
    if (!from || !Number.isFinite(from.x + from.y)) return [to];
    const pieces = Math.min(200, Math.ceil(Math.hypot(to.x - from.x, to.y - from.y) / 8));
    return Array.from({ length: pieces }, (_, n) => ({ x: from.x + ((to.x - from.x) * (n + 1)) / pieces, y: from.y + ((to.y - from.y) * (n + 1)) / pieces }));
  });
}

/** Room for a name beside a curve: the first place along it, from the end
 *  that is furthest right, where it is on the paper and on nothing written. */
function roomAlong(
  place: CurveFrame,
  points: readonly (CurvePoint | null)[],
  name: string,
  size: number,
  claim: (box: Rect) => boolean,
): { x: number; y: number; anchor: "start" | "end" } | null {
  const spots = points
    .filter((p): p is CurvePoint => p !== null)
    .map((p) => ({ x: place.x(p.v), y: place.y(p.i) }))
    .filter(({ x, y }) => x >= place.left && x <= place.right && y >= place.top && y <= place.bottom)
    .sort((a, b) => b.x - a.x);
  for (let k = 0; k < 12; k++) {
    const spot = spots[Math.floor((k / 12) * spots.length)];
    if (spot === undefined) return null;
    for (const [dx, dy, anchor] of [[10, 14, "start"], [-10, -8, "end"]] as const) {
      const [x, y] = [spot.x + dx, spot.y + dy];
      const box = boxOf(name, x, y, anchor, size);
      const inside = box.left > place.left + 4 && box.right < place.right - 4 && box.top > place.top + 4 && box.bottom < place.bottom - 4;
      if (inside && claim(box)) return { x, y, anchor };
    }
  }
  return null;
}

/** Points along the straight line, for its name to stand at. */
function linePoints(place: CurveFrame, { ohms, offsetV }: Fit): CurvePoint[] {
  const { min, max, log } = place.scales.i;
  return Array.from({ length: 25 }, (_, k) => {
    const share = k / 24;
    const i = log ? min * (max / min) ** share : min + (max - min) * share;
    return { v: offsetV + ohms * i, i, flag: "OK" };
  });
}

function arrowhead({ x, y, degrees }: { x: number; y: number; degrees: number }): [number, number][] {
  const [c, s] = [Math.cos((degrees * Math.PI) / 180), Math.sin((degrees * Math.PI) / 180)];
  return ([[11, 0], [-7, -7.5], [-7, 7.5]] as const).map(([a, b]) => [px(x + a * c - b * s), px(y + a * s + b * c)]);
}

/** How far from the pointer, in pixels, a point may be and still be read. */
const REACH = 40;

/** The measured point nearest a place on the figure, in words. */
export function readIv({ legs, ghosts = [] }: IvDrawing, figure: PlotFigure, x: number, y: number): { text: string; x: number; y: number } | null {
  const panel = figure.panels[0]!;
  const place = curveFrame({ left: figure.x.from, right: figure.x.to, top: panel.top, bottom: panel.bottom }, figure.x.scale, panel.scale);
  let nearest: { text: () => string; x: number; y: number } | null = null;
  let distance = REACH;
  const look = (leg: Leg, name: string): void =>
    pointsOf(leg).forEach((p, k) => {
      if (p === null) return;
      const [px, py] = [place.x(p.v), place.y(p.i)];
      const away = Math.hypot(px - x, py - y);
      if (!(away < distance)) return;
      distance = away;
      nearest = { x: px, y: py, text: () => [`${name}, point ${k + 1}`, formatEngineering(p.v, "V", 5), formatEngineering(p.i, "A", 5), ...(p.flag === "OK" ? [] : [isOwnLimit(p.flag) ? "at the limit" : flagText(p.flag)])].join("   ") };
    });
  for (const leg of legs) look(leg, legName(leg));
  for (const ghost of ghosts) for (const leg of ghost.legs) look(leg, `${ghost.name}, ${legName(leg).toLowerCase()}`);
  const found = nearest as { text: () => string; x: number; y: number } | null;
  return found && { text: typeset(found.text()), x: found.x, y: found.y };
}

/** The drawing in words, for who cannot see it. */
export function ivDescription({ ask, legs, fits, ghosts = [] }: IvDrawing): string {
  const points = legs.flatMap(pointsOf).filter((p): p is CurvePoint => p !== null);
  const said: string[] = [];
  if (ask !== null) said.push(`${ask.source === "voltage" ? "Voltage" : "Current"} sweep ${sourceText(ask)}, limit ${limitText(ask) ?? "not known"}.`);
  if (points.length === 0) said.push("No points yet.");
  else {
    const reach = (key: "v" | "i", unit: string): string => {
      const values = points.map((p) => p[key]);
      return `${setting(Math.min(...values), unit)} to ${setting(Math.max(...values), unit)}`;
    };
    said.push(`${points.length} points, ${reach("v", "V")}, ${reach("i", "A")}.`);
    const stopped = points.filter((p) => isOwnLimit(p.flag)).length;
    if (stopped > 0) said.push(`${stopped} at the limit.`);
    for (const fit of fits) said.push(`${fit.label}.`);
  }
  if (ghosts.length > 0) said.push(`Behind it: ${ghosts.map((ghost) => ghost.name).join(", ")}.`);
  return said.join(" ");
}
