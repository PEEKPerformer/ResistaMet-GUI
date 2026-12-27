// A plot, laid out: one or more panels stacked over a shared x axis. Pure:
// a description in, a Scene out, with the scales a cursor or a zoom needs to
// go from a pixel back to a value. Live strips, I-V curves and the exported
// file are all this one function.

import type { Clip, Prim, Scene } from "../map/scene.ts";
import { flagText } from "../reading.ts";
import { project, quantityTicks, timeTicks, type Scale, type Ticks } from "./axis.ts";
import type { FlagSpan, Run } from "./trace.ts";

/** "rest": the runs beside the one that is looked at. */
export type DataColor = "r" | "v" | "i" | "aux" | "derived" | "rest";

export interface PlotPalette {
  background: string;
  /** Behind a hollow marker. */
  plot: string;
  text: string;
  muted: string;
  grid: string;
  /** The panel's frame and its zero line. */
  frame: string;
  flag: string;
  data: Record<DataColor, string>;
  fontFamily: string;
}

/** The screen: CSS variables, so a theme change recolours a plot that is
 *  not being redrawn. What is not a voltage, a current or a resistance has
 *  no colour of its own. */
export const SCREEN: PlotPalette = {
  background: "transparent",
  plot: "var(--glass)",
  text: "var(--ink)",
  muted: "var(--ink-2)",
  grid: "var(--glass-line)",
  frame: "var(--glass-dot)",
  flag: "var(--hazard-mark)",
  data: { r: "var(--quantity-r)", v: "var(--quantity-v)", i: "var(--quantity-i)", aux: "var(--ink-2)", derived: "var(--quantity-r)", rest: "var(--glass-dot)" },
  fontFamily: "inherit",
};

/** A file: dark on white, whatever the app's theme. The colours are the light
 *  theme's in styles/theme.css, which a file cannot refer to. */
export const PRINT: PlotPalette = {
  background: "#ffffff",
  plot: "#ffffff",
  text: "#14191b",
  muted: "#414a4c",
  grid: "#dfe3e0",
  frame: "#8a948e",
  flag: "#a06800",
  data: { r: "#bc4c00", v: "#0064b0", i: "#8e3f7e", aux: "#414a4c", derived: "#bc4c00", rest: "#a9b1ac" },
  fontFamily: "Helvetica, Arial, sans-serif",
};

export interface Curve {
  label: string;
  color: DataColor;
  /** A second curve is dashed as well as another colour. */
  dashed?: boolean;
  runs: Run[];
  /** Mark every point. Otherwise only one with a gap on both sides is. */
  points?: boolean;
  /** Points drawn hollow: something held the source, or the reading is in
   *  doubt. `said` is what, in words. */
  hollow?: Run & { said: readonly string[] };
  /** Not in the key over the panel, which has room for a few. */
  unlisted?: boolean;
}

export interface Panel {
  /** Which quantity this is, for whoever asks where it was drawn. */
  key: string;
  label: string;
  unit: string;
  scale: Scale;
  /** Share of the height; 1 unless given. */
  weight?: number;
  curves: Curve[];
  /** Counts: bars from the foot of the axis, ticked in whole numbers. */
  bars?: { color: DataColor; at: { from: number; to: number; count: number }[] };
  /** Vertical error bars. */
  whiskers?: { color: DataColor; at: { x: number; low: number; high: number }[] };
  /** A dashed level across the panel. */
  level?: number;
}

export interface PlotSpec {
  /** Prefix for clip ids, which are global to a page. */
  id: string;
  width: number;
  height: number;
  palette: PlotPalette;
  /** The size of the axis text; 11 unless given. */
  text?: number | undefined;
  /** `ticks` for an axis that is not a quantity: named places along it. */
  x: { label: string; scale: Scale; unit: string | "time"; ticks?: Ticks };
  panels: Panel[];
  marks?: { at: number; label: string }[];
  flags?: FlagSpan[];
  /** What was measured, for a plot that leaves the app. */
  heading?: { title: string; detail: string };
}

/** What is the same for every plot: where it is drawn, and in what. */
export type Frame = Pick<PlotSpec, "id" | "width" | "height" | "palette" | "text" | "heading">;

export interface PlacedPanel {
  key: string;
  scale: Scale;
  top: number;
  bottom: number;
}

export interface PlotFigure {
  scene: Scene;
  x: { scale: Scale; from: number; to: number };
  panels: PlacedPanel[];
}

/** The lengths that go with a size of text. */
function lengths(text = 11) {
  const at = text / 11;
  return {
    text,
    /** Mean width of a character, for text that must be placed after other
     *  text. Exact widths need a browser. */
    char: 6.3 * at,
    right: 18 * at,
    /** Tick labels and the axis title under the last panel. */
    foot: 34 * at,
    /** The title line over each panel. */
    head: 20 * at,
    /** From one tick to the next, at the least. */
    tickX: 90 * at,
    tickY: 38 * at,
  };
}
const PANEL_MIN = 48;
const HEADING = 40;
const LINE_WIDTH = 1.5;
const POINT_RADIUS = 2.4;
/** A mark's label longer than this is left to the log and the file. */
const MARK_LABEL_MAX = 12;

function axisTitle(label: string, unit: string): string {
  return unit ? `${label} (${unit})` : label;
}

/** A log axis shows magnitudes; the bars say so when a sign was dropped. */
export function magnitudeLabel(label: string, negative: boolean): string {
  return negative ? `|${label}|` : label;
}

const px = (value: number) => Math.round(value * 10) / 10;

function linePath(runs: Run[], toX: (v: number) => number, toY: (v: number) => number): string {
  let d = "";
  for (const { x, y } of runs) {
    if (x.length < 2) continue;
    d += `M${px(toX(x[0]!))} ${px(toY(y[0]!))}L`;
    for (let i = 1; i < x.length; i++) d += `${px(toX(x[i]!))} ${px(toY(y[i]!))} `;
  }
  return d;
}

function pointPath(x: number[], y: number[], r: number, toX: (v: number) => number, toY: (v: number) => number): string {
  let d = "";
  for (let i = 0; i < x.length; i++) d += `M${px(toX(x[i]!) - r)} ${px(toY(y[i]!))}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0`;
  return d;
}

/** How many panels fit in a height and can still be read. */
export function panelsThatFit({ height, text }: Pick<Frame, "height" | "text">): number {
  const { foot, head } = lengths(text);
  return Math.max(1, Math.floor((height - foot) / (head + PANEL_MIN)));
}

export function layoutPlot(spec: PlotSpec): PlotFigure {
  const { palette, width, height, x } = spec;
  const { text: TEXT, char: CHAR, right: RIGHT, foot: FOOT, head: PANEL_HEAD, tickX, tickY } = lengths(spec.text);
  const prims: Prim[] = [];
  const clips: Clip[] = [];
  const head = spec.heading ? HEADING : 0;
  const bottom = height - FOOT;

  // Panels first: their labels decide how far in the plot starts.
  const weights = spec.panels.map((p) => p.weight ?? 1);
  const share = Math.max(0, bottom - head - PANEL_HEAD * spec.panels.length) / weights.reduce((a, b) => a + b, 0);
  let y = head;
  const placed = spec.panels.map((panel, k) => {
    const top = y + PANEL_HEAD;
    y = top + share * weights[k]!;
    return { panel, top, bottom: y, ticks: quantityTicks(panel.scale, panel.unit, clamp((y - top) / tickY, 2, 8), panel.bars !== undefined) };
  });
  const widest = Math.max(4, ...placed.flatMap((p) => p.ticks.labels.map((label) => label.length)));
  // In steps, so that a digit more or less does not move the whole plot.
  const left = Math.ceil((widest * CHAR + 12) / 12) * 12;
  const right = width - RIGHT;
  const toX = (v: number) => project(v, x.scale, left, right);

  if (spec.heading) {
    prims.push(
      { kind: "text", x: 12, y: 20, text: spec.heading.title, size: 14, weight: 600, fill: palette.text },
      { kind: "text", x: 12, y: 36, text: spec.heading.detail, size: TEXT, fill: palette.muted },
    );
  }

  const columns = clamp((right - left) / tickX, 2, 10);
  const xTicks: Ticks = x.ticks ?? (x.unit === "time" ? timeTicks(x.scale, columns) : quantityTicks(x.scale, x.unit, columns));

  placed.forEach(({ panel, top, bottom, ticks }, k) => {
    const toY = (v: number) => project(v, panel.scale, bottom, top);
    const clip = `${spec.id}-panel${k}`;
    clips.push({ id: clip, kind: "rect", x: left, y: top, width: right - left, height: Math.max(0, bottom - top) });

    for (const at of xTicks.at) prims.push(vertical(toX(at), top, bottom, { stroke: at === 0 && x.unit !== "time" ? palette.frame : palette.grid }));
    ticks.at.forEach((at, i) => {
      prims.push(horizontal(toY(at), left, right, { stroke: at === 0 ? palette.frame : palette.grid }));
      prims.push({ kind: "text", x: left - 6, y: toY(at) + 4, text: ticks.labels[i]!, size: TEXT, fill: palette.muted, anchor: "end" });
    });
    prims.push({ kind: "rect", x: left, y: top, width: right - left, height: Math.max(0, bottom - top), stroke: palette.frame });

    if (panel.bars) {
      const fill = palette.data[panel.bars.color];
      for (const { from, to, count } of panel.bars.at) {
        // The gap between bars is the plot showing through, not a line on it.
        if (count > 0) prims.push({ kind: "rect", x: toX(from) + 0.5, y: toY(count), width: Math.max(1, toX(to) - toX(from) - 1), height: bottom - toY(count), fill });
      }
    }
    // Marks under the trace, so that they never hide a reading; over bars,
    // which would hide them.
    for (const mark of spec.marks ?? []) {
      if (mark.at < x.scale.min || mark.at > x.scale.max) continue;
      const at = toX(mark.at);
      prims.push(vertical(at, top, bottom, { stroke: palette.muted, dash: "4 3" }));
      if (k > 0 || mark.label.length > MARK_LABEL_MAX || bottom - top < 3 * TEXT) continue;
      const fits = at + 4 + mark.label.length * CHAR <= right;
      prims.push({ kind: "text", x: fits ? at + 4 : at - 4, y: top + TEXT + 3, text: mark.label, size: TEXT - 1, fill: palette.muted, anchor: fits ? "start" : "end" });
    }

    if (panel.level !== undefined) prims.push(horizontal(toY(panel.level), left, right, { stroke: palette.muted, dash: "6 4" }));
    if (panel.whiskers) {
      const stroke = palette.data[panel.whiskers.color];
      let d = "";
      for (const { x: at, low, high } of panel.whiskers.at) {
        const [c, y1, y2] = [px(toX(at)), px(toY(low)), px(toY(high))];
        d += `M${c} ${y1}L${c} ${y2}M${c - 5} ${y1}L${c + 5} ${y1}M${c - 5} ${y2}L${c + 5} ${y2}`;
      }
      if (d) prims.push({ kind: "path", d, stroke, strokeWidth: LINE_WIDTH, clip });
    }

    for (const curve of panel.curves) {
      const stroke = palette.data[curve.color];
      const line = linePath(curve.runs, toX, toY);
      if (line) prims.push({ kind: "path", d: line, stroke, strokeWidth: LINE_WIDTH, clip, ...(curve.dashed ? { dash: "6 4" } : {}) });
      const marked = curve.points ? curve.runs : curve.runs.filter((run) => run.x.length === 1);
      const points = marked.map((run) => pointPath(run.x, run.y, POINT_RADIUS, toX, toY)).join("");
      if (points) prims.push({ kind: "path", d: points, fill: stroke, clip });
      if (curve.hollow && curve.hollow.x.length > 0) {
        prims.push({ kind: "path", d: pointPath(curve.hollow.x, curve.hollow.y, POINT_RADIUS + 0.6, toX, toY), fill: palette.plot, stroke, strokeWidth: 1.2, clip });
      }
    }

    // A strip along the top wherever the samples carry a flag, at least
    // three pixels long: one sample in compliance must not be missed.
    for (const span of spec.flags ?? []) {
      const from = Math.max(left, Math.min(right - 3, toX(span.from)));
      const to = Math.min(right, Math.max(from + 3, toX(span.to)));
      if (to > left) prims.push({ kind: "rect", x: from, y: top, width: to - from, height: 3, fill: palette.flag });
    }

    panelHead(prims, panel, axisTitle(panel.label, ticks.unit), left, top - 0.35 * PANEL_HEAD, palette, TEXT);
  });

  xTicks.at.forEach((at, i) => {
    const last = toX(at) > right - 10;
    prims.push({ kind: "text", x: last ? right + RIGHT - 2 : toX(at), y: bottom + 1.3 * TEXT, text: xTicks.labels[i]!, size: TEXT, fill: palette.muted, anchor: last ? "end" : "middle" });
  });
  prims.push({ kind: "text", x: (left + right) / 2, y: bottom + 2.65 * TEXT, text: axisTitle(x.label, xTicks.unit), size: TEXT, fill: palette.text, anchor: "middle" });

  const said = [...new Set((spec.flags ?? []).map((span) => flagText(span.flag)))].join(", ");
  if (said) prims.push({ kind: "text", x: right, y: head + 0.65 * PANEL_HEAD, text: `▬ ${said}`, size: TEXT, fill: palette.flag, anchor: "end" });

  return {
    scene: { width, height, fontFamily: palette.fontFamily, background: palette.background, clips, prims },
    x: { scale: x.scale, from: left, to: right },
    panels: placed.map(({ panel, top, bottom }) => ({ key: panel.key, scale: panel.scale, top, bottom })),
  };
}

/** The panel's axis title, then a key to its curves when it has several. */
function panelHead(prims: Prim[], panel: Panel, title: string, left: number, y: number, palette: PlotPalette, size: number): void {
  const { char: CHAR } = lengths(size);
  let x = left;
  const swatch = (curve: Curve) => {
    prims.push({ kind: "line", x1: x, y1: y - 4, x2: x + 16, y2: y - 4, stroke: palette.data[curve.color], strokeWidth: 2.5, ...(curve.dashed ? { dash: "5 3" } : {}) });
    x += 21;
  };
  const text = (words: string, fill: string) => {
    prims.push({ kind: "text", x, y, text: words, size, fill });
    x += words.length * CHAR + 16;
  };
  if (panel.curves.length === 1) swatch(panel.curves[0]!);
  text(title, palette.text);
  if (panel.curves.length > 1) {
    for (const curve of panel.curves.filter((one) => !one.unlisted)) {
      swatch(curve);
      text(curve.label, palette.muted);
    }
  }
  const flagged = [...new Set(panel.curves.flatMap((curve) => curve.hollow?.said ?? []))];
  if (flagged.length > 0) {
    prims.push({ kind: "circle", cx: x + 4, cy: y - 4, r: 3, fill: palette.plot, stroke: palette.text, strokeWidth: 1.2 });
    x += 13;
    text(flagged.join(", "), palette.muted);
  }
}

function clamp(value: number, low: number, high: number): number {
  return Math.min(high, Math.max(low, Math.round(value)));
}

function vertical(x: number, y1: number, y2: number, paint: { stroke: string; dash?: string }): Prim {
  return { kind: "line", x1: x, y1, x2: x, y2, strokeWidth: 1, ...paint };
}

function horizontal(y: number, x1: number, x2: number, paint: { stroke: string; dash?: string }): Prim {
  return { kind: "line", x1, y1: y, x2, y2: y, strokeWidth: 1, ...paint };
}
