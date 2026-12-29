// Where the parts of the four-point picture go: the probe head under the
// magnifier, and the sample to scale beside it or below it. Also the two ways
// the picture turns a position into another: into the magnifier, and out of a
// drag. Pixels, y down, unless a name says mm. Pure.

import {
  fitViewport,
  outlineHalfExtents,
  probeTips,
  roundMm,
  toFigure,
  toSample,
  type Box,
  type Outline,
  type Point,
  type Viewport,
} from "../../lib/map/geometry.ts";
import { clampTo, terminalBlock, type TerminalBlock } from "./wiringLayout.ts";

interface Lens {
  centre: Point;
  radius: number;
}

export interface ProbeLayout {
  width: number;
  height: number;
  text: number;
  /** Width of a force lead, px. */
  lead: number;
  /** null when the box is too small for more than the sample. */
  head: { terminals: TerminalBlock; lens: Lens; notes: Point } | null;
  /** The pane the sample is drawn in. */
  pane: Box;
  view: Viewport;
  /** Baseline of the row under the sample: the colour scale. */
  legendY: number;
}

/** Half the width of what the magnifier shows, in tip spacings. The array
 *  itself is 1.5 either side of its middle. */
const LENS_REACH = 2.3;

/** `half` is what the pane has to show, mm either side of the middle. With
 *  `upright` there is room at the right for a height written up the side.
 *  The magnifier goes beside the sample, above it, or beside it under the end
 *  of the terminals, whichever leaves the sample larger; without `probe` the sample has the whole box. */
export function layoutProbe(width: number, height: number, half: Point, upright = false, probe = true): ProbeLayout {
  const text = width >= 900 ? 16 : width >= 420 ? 14.5 : width >= 320 ? 13.5 : 12.5;
  const lead = width >= 900 ? 9 : width >= 420 ? 8 : 6;
  const row = text * 3.4; // the dimension line, and the colour scale under it
  const measure = upright ? text * 1.9 : 0;
  const whole: Box = { x: 4, y: 4, width: width - 8 - measure, height: height - 4 - row };
  const place = (head: ProbeLayout["head"], room: Box): ProbeLayout => {
    // No taller than the sample in it, so that its size and the colour scale
    // stand right under it.
    const { pxPerMm } = fitViewport(half, room, 0);
    const pane = { ...room, height: Math.min(room.height, 2 * half.y * pxPerMm) };
    return { width, height, text, lead, head, pane, view: fitViewport(half, pane, 0), legendY: pane.y + pane.height + row - 2 };
  };

  const placed: ProbeLayout[] = [];
  if (probe && width >= 500 && height >= 250) {
    // Narrower, and the names of the terminals run into each other.
    const column = clampTo(width * 0.34, 236, 330);
    const terminals = terminalBlock(column / 2 + 2, (column - text * 4) / 3.05, text);
    const radius = Math.min(column / 2 - 6, (height - terminals.contactEnd - text * 5.5) / 2, 150);
    const head = {
      terminals,
      lens: { centre: { x: column / 2 + 2, y: terminals.contactEnd + 30 + radius }, radius },
      notes: { x: column / 2 + 2, y: terminals.contactEnd + 30 + 2 * radius + text * 1.6 },
    };
    placed.push(place(head, { ...whole, x: column + 28, width: width - column - 32 - measure }));
  }
  const pitch = clampTo(width * 0.15, 50, 80);
  const terminals = terminalBlock((3 * pitch + text * 4) / 2 + 2, pitch, text);
  if (probe && height >= 270 && width >= 340) {
    // Beside the magnifier and under the end of the terminals.
    const radius = clampTo(width * 0.16, 48, 80);
    const lens = { centre: { x: terminals.box.x + terminals.box.width / 2, y: terminals.contactEnd + 24 + radius }, radius };
    const [left, top] = [lens.centre.x + radius + 12, terminals.contactEnd + 24];
    const head = { terminals, lens, notes: { x: lens.centre.x, y: lens.centre.y + radius + text * 1.4 } };
    placed.push(place(head, { ...whole, x: left, y: top, width: width - left - 4 - measure, height: height - top - row }));
  }
  if (probe && height >= 400 && width >= 230) {
    const radius = clampTo((height - terminals.contactEnd) * 0.17, 48, 96);
    const lens = { centre: { x: terminals.box.x + terminals.box.width / 2, y: terminals.contactEnd + 24 + radius }, radius };
    const aside = lens.centre.x + radius + 12;
    const foot = lens.centre.y + radius;
    const roomAside = width - aside >= text * 9;
    const top = foot + (roomAside ? 16 : text * 3.6);
    const head = { terminals, lens, notes: roomAside ? { x: aside, y: foot - text * 1.6 } : { x: lens.centre.x, y: foot + text * 1.4 } };
    placed.push(place(head, { ...whole, y: top, height: height - top - row }));
  }
  return placed.sort((a, b) => b.view.pxPerMm - a.view.pxPerMm)[0] ?? place(null, whole);
}

/** The probe's footprint on the sample: what the magnifier shows, but never too
 *  small to see or to take hold of. */
export function ringRadius(layout: ProbeLayout, spacingMm: number): number {
  return Math.max(11, LENS_REACH * spacingMm * layout.view.pxPerMm);
}

/** Where the word at the ring of the next spot stands, by its baseline: over
 *  the ring, under it or left of it, the first of these that is in the pane and
 *  not on a spot. On one it would hide the spot's number and its note. */
export function wordAtRing({ pane, text }: Pick<ProbeLayout, "pane" | "text">, ring: Point, r: number, spots: readonly Point[]): Point & { textAnchor: "middle" | "end" } {
  const wide = 2.2 * text;
  const places = [
    { x: ring.x, y: ring.y - r - text * 0.45, textAnchor: "middle" },
    { x: ring.x, y: ring.y + r + text * 1.05, textAnchor: "middle" },
    { x: ring.x - r - text * 0.45, y: ring.y + text * 0.33, textAnchor: "end" },
  ] as const;
  const boxOf = ({ x, y, textAnchor }: (typeof places)[number]) => ({ left: textAnchor === "end" ? x - wide : x - wide / 2, top: y - text, right: textAnchor === "end" ? x : x + wide / 2, bottom: y });
  const inPane = (at: (typeof places)[number]) => boxOf(at).top > pane.y && boxOf(at).left > pane.x;
  // A spot is its number with a line under it.
  const free = (at: (typeof places)[number]) => {
    const { left, top, right, bottom } = boxOf(at);
    return !spots.some((spot) => right > spot.x - 1.4 * text && left < spot.x + 1.4 * text && bottom > spot.y - 0.8 * text && top < spot.y + 1.8 * text);
  };
  return places.find((at) => inPane(at) && free(at)) ?? places.find(inPane) ?? places[1];
}

/** Sample mm -> magnifier. The array lies level in it whatever its angle on
 *  the sample: the sample turns under the probe. */
export function intoLens(lens: Lens, probe: Point, angleDeg: number, spacingMm: number): (p: Point) => Point {
  const scale = lens.radius / (LENS_REACH * spacingMm);
  const turn = (-angleDeg * Math.PI) / 180;
  return (p) => {
    const x = p.x - probe.x;
    const y = p.y - probe.y;
    return {
      x: lens.centre.x + scale * (x * Math.cos(turn) - y * Math.sin(turn)),
      y: lens.centre.y - scale * (x * Math.sin(turn) + y * Math.cos(turn)),
    };
  };
}

/** The tips on or past the edge, 1 to 4 in the order of the array. The same
 *  test as the backend's: a tip on the edge is off. */
export function tipsOffSample(outline: Outline | null, probe: Point, angleDeg: number, spacingMm: number): number[] {
  const half = outline && outlineHalfExtents(outline);
  if (!outline || !half) return [];
  const on = (tip: Point): boolean =>
    outline.shape === "circle" ? Math.hypot(tip.x, tip.y) < half.x : Math.abs(tip.x) < half.x && Math.abs(tip.y) < half.y;
  return probeTips(probe, angleDeg, spacingMm).flatMap((tip, i) => (on(tip) ? [] : [i + 1]));
}

/** Arrow keys and the pointer move the probe on this grid. A pixel is about
 *  that wide, and 7.0 reads better in a file than 6.97. */
const GRID_MM = 0.1;

/** The position under the pointer, on the grid, within the pane. */
export function dropPosition(view: Viewport, pane: Box, at: Point): Point {
  const inside = { x: clampTo(at.x, pane.x, pane.x + pane.width), y: clampTo(at.y, pane.y, pane.y + pane.height) };
  const p = toSample(view, inside);
  return { x: roundMm(p.x, GRID_MM), y: roundMm(p.y, GRID_MM) };
}

const ARROWS: Record<string, Point> = { ArrowLeft: { x: -1, y: 0 }, ArrowRight: { x: 1, y: 0 }, ArrowUp: { x: 0, y: 1 }, ArrowDown: { x: 0, y: -1 } };

/** An arrow key moves the probe one step of the grid, with Shift ten. Up is
 *  +y: the sample's y points up the screen. */
export function nudged(from: Point | null, key: string, shift: boolean): Point | null {
  const direction = ARROWS[key];
  if (!direction) return null;
  const step = GRID_MM * (shift ? 10 : 1);
  const start = from ?? { x: 0, y: 0 };
  return { x: roundMm(start.x + direction.x * step), y: roundMm(start.y + direction.y * step) };
}

/** The position after `value` was typed as its x or y. The other one starts at
 *  the centre; an emptied field takes the position away. */
export function typed(from: Point | null, axis: "x" | "y", value: number | null): Point | null {
  return value === null ? null : { x: from?.x ?? 0, y: from?.y ?? 0, [axis]: roundMm(value) };
}

/** The angle of the array when its last tip is pulled towards `at`, in whole
 *  degrees from -179 to 180, or in steps of 15 with Shift. */
export function draggedAngle(view: Viewport, probe: Point, at: Point, coarse: boolean): number {
  const centre = toFigure(view, probe);
  const degrees = (Math.atan2(centre.y - at.y, at.x - centre.x) * 180) / Math.PI;
  return turned(Math.round(degrees / (coarse ? 15 : 1)) * (coarse ? 15 : 1), 0);
}

/** `degrees` turned by `by`, kept within -179.9 to 180. */
export function turned(degrees: number, by: number): number {
  const full = (((degrees + by) % 360) + 360) % 360;
  return Number((full > 180 ? full - 360 : full).toFixed(1));
}
