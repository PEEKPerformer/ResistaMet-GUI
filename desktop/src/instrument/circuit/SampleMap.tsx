// The sample to scale: its outline or its photograph, the current lines, the
// spots measured so far coloured by value, and where the probe is or goes next.

import { useId } from "react";
import { colorScale, inkOn, resistanceRamp, type ColorScale } from "../../lib/map/colormap";
import { QUANTITIES, type FigurePhoto, type Quantity } from "../../lib/map/figure";
import {
  nearestSiteCells,
  niceLength,
  num,
  outlineHalfExtents,
  photoTransform,
  probeTips,
  toFigure,
  type Outline,
  type Point,
  type Viewport,
} from "../../lib/map/geometry";
import { classes } from "./Conductor";
import { polyline } from "./paths";
import type { ProbeLayout } from "./probeLayout";
import { rangeLabels, spotWords, type ProbeSpot } from "./probeSpots";
import { formatEngineering } from "../../lib/format";
import styles from "./circuit.module.css";
import own from "./probe.module.css";

export type SpotLabels = "none" | "name" | "value";

/** The edge of the sample as a shape of its own, in the figure. */
function OutlineShape({ outline, view, className }: { outline: Outline; view: Viewport; className: string | undefined }) {
  const half = outlineHalfExtents(outline);
  if (!half) return null;
  const middle = toFigure(view, { x: 0, y: 0 });
  const [w, h] = [half.x * view.pxPerMm, half.y * view.pxPerMm];
  return outline.shape === "circle" ? (
    <circle cx={middle.x} cy={middle.y} r={w} className={className} />
  ) : (
    <rect x={middle.x - w} y={middle.y - h} width={2 * w} height={2 * h} className={className} />
  );
}

export function SampleGround({ layout, outline, photo, lines }: { layout: ProbeLayout; outline: Outline | null; photo: FigurePhoto | null; lines: Point[][] }) {
  const clip = useId();
  const { pane, view } = layout;
  const bounded = outline !== null && outline.shape !== "unbounded";
  return (
    <g pointerEvents="none">
      <clipPath id={clip}>
        <rect {...pane} />
      </clipPath>
      {photo ? (
        // The clip goes on a group: on the image it would be read in the
        // image's own, turned coordinates.
        <g clipPath={`url(#${clip})`}>
          <image
            href={photo.href}
            width={photo.naturalWidth}
            height={photo.naturalHeight}
            transform={photoTransform(view, photo.registration, photo.naturalWidth, photo.naturalHeight)}
            preserveAspectRatio="none"
          />
        </g>
      ) : null}
      {bounded ? (
        <>
          {photo ? <OutlineShape outline={outline} view={view} className={own.outlineHalo} /> : null}
          <OutlineShape outline={outline} view={view} className={photo ? own.outline : styles.film} />
        </>
      ) : photo ? null : (
        <rect {...pane} className={outline === null ? classes(styles.film, styles.filmUnknown) : own.sheet} />
      )}
      <g clipPath={`url(#${clip})`}>
        {lines.map((line, i) => (
          <path key={i} d={polyline(line.map((p) => toFigure(view, p)))} strokeWidth={1} className={styles.line} />
        ))}
      </g>
    </g>
  );
}

/** Each spot's nearest-neighbour cell in its colour. Not an interpolation. */
export function SpotCells({ layout, outline, spots, scale }: { layout: ProbeLayout; outline: Outline | null; spots: ProbeSpot[]; scale: ColorScale }) {
  const clip = useId();
  const { pane, view } = layout;
  const placed = spots.filter((spot) => spot.at !== null && !spot.excluded);
  if (placed.length < 2) return null;
  const corners = [
    { x: pane.x, y: pane.y },
    { x: pane.x + pane.width, y: pane.y },
    { x: pane.x + pane.width, y: pane.y + pane.height },
    { x: pane.x, y: pane.y + pane.height },
  ];
  const cells = nearestSiteCells(
    placed.map((spot) => toFigure(view, spot.at!)),
    corners,
  );
  return (
    <g pointerEvents="none">
      <clipPath id={clip}>
        {outline !== null && outline.shape !== "unbounded" ? <OutlineShape outline={outline} view={view} className={undefined} /> : <rect {...pane} />}
      </clipPath>
      <g clipPath={`url(#${clip})`} opacity={0.55}>
        {cells.map((cell, i) => (cell.length > 2 ? <polygon key={placed[i]!.index} points={cell.map((p) => `${num(p.x)},${num(p.y)}`).join(" ")} fill={scale.color(placed[i]!.value)} /> : null))}
      </g>
    </g>
  );
}

interface SpotsProps {
  layout: ProbeLayout;
  spots: ProbeSpot[];
  scale: ColorScale;
  quantity: Quantity;
  labels: SpotLabels;
  spacingMm: number;
  angleDeg: number;
  selected: number | null;
  onSelect: ((index: number | null) => void) | undefined;
}

export function Spots({ layout, spots, scale, quantity, labels, spacingMm, angleDeg, selected, onSelect }: SpotsProps) {
  const { view, text } = layout;
  const r = text * 0.78;
  const chips = spots.flatMap((spot) => (spot.at === null ? [] : [toFigure(view, spot.at)]));
  /** A line under a spot that would lie on another one hides its number; what
   *  it says is in the table too. */
  const onAnother = ({ x, y }: Point) => chips.some((chip) => Math.abs(chip.x - x) < r + text && y > chip.y - r && y - text * 0.8 < chip.y + r);
  return spots.map((spot) => {
    if (spot.at === null) return null;
    const at = toFigure(view, spot.at);
    const fill = spot.excluded ? undefined : scale.color(spot.value);
    const tips = probeTips(spot.at, spot.angleDeg ?? angleDeg, spacingMm).map((tip) => toFigure(view, tip));
    const wide = Math.hypot(tips[3]!.x - tips[0]!.x, tips[3]!.y - tips[0]!.y) > 2 * r + 4;
    const under = [spot.edgeNote, labels === "name" ? spot.label : labels === "value" && spot.value !== null ? formatEngineering(spot.value, "", 3) : null].filter(Boolean);
    const toggle = () => onSelect?.(selected === spot.index ? null : spot.index);
    return (
      <g
        key={spot.index}
        {...(onSelect
          ? {
              role: "button",
              tabIndex: 0,
              "aria-pressed": selected === spot.index,
              className: own.spot,
              onClick: toggle,
              onPointerDown: (e) => e.stopPropagation(), // a look at a spot is not a new position
              onKeyDown: (e) => {
                if (e.key !== "Enter" && e.key !== " ") return;
                e.preventDefault();
                e.stopPropagation();
                toggle();
              },
            }
          : { role: "img" })}
        aria-label={spotWords(spot, quantity)}
      >
        {wide
          ? [4, 1.5].map((w) => <line key={w} x1={tips[0]!.x} y1={tips[0]!.y} x2={tips[3]!.x} y2={tips[3]!.y} strokeWidth={w} className={w === 4 ? styles.hollow : styles.casing} />)
          : null}
        {selected === spot.index ? <circle cx={at.x} cy={at.y} r={r + 4.5} className={own.selected} /> : null}
        <circle cx={at.x} cy={at.y} r={r} fill={fill} className={spot.excluded ? own.spotExcluded : own.spotDot} />
        {spot.excluded ? <line x1={at.x - r * 1.3} y1={at.y + r * 1.3} x2={at.x + r * 1.3} y2={at.y - r * 1.3} strokeWidth={2} className={own.strike} /> : null}
        <text x={at.x} y={at.y + text * 0.33} textAnchor="middle" fontSize={text * 0.93} {...(fill ? { style: { fill: inkOn(fill) } } : {})} className={spot.excluded ? own.excludedNumber : styles.strong}>
          {spot.index}
        </text>
        {under.map((words, i) => {
          const line = { x: at.x, y: at.y + r + text * (0.95 + i) };
          return onAnother(line) ? null : (
            <text key={i} {...line} textAnchor="middle" fontSize={text * 0.86} className={own.onSample}>
              {words}
            </text>
          );
        })}
      </g>
    );
  });
}

/** The size of the sample along its edges, or a length to judge it by. */
export function SampleSize({ layout, outline, photo, scaleKnown }: { layout: ProbeLayout; outline: Outline | null; photo: FigurePhoto | null; scaleKnown: boolean }) {
  const { pane, view, text } = layout;
  const half = outline && outlineHalfExtents(outline);
  if (!outline || !half) {
    const length = niceLength((0.35 * pane.width) / view.pxPerMm);
    const [x, y] = [pane.x, pane.y + pane.height + text];
    if (!scaleKnown) {
      return (
        <text x={pane.x} y={y + text * 0.34} fontSize={text}>
          {outline === null ? "Sample size not entered" : photo ? "Scale not set" : "No edges given: taken as infinite"}
        </text>
      );
    }
    return <Measure from={{ x, y }} to={{ x: x + length * view.pxPerMm, y }} words={`${num(length, 3)} mm`} text={text} beside />;
  }
  const a = toFigure(view, { x: -half.x, y: -half.y });
  const b = toFigure(view, half);
  const below = a.y + text;
  const across = <Measure from={{ x: a.x, y: below }} to={{ x: b.x, y: below }} words={`${outline.shape === "circle" ? "Ø " : ""}${num(2 * half.x)} mm`} text={text} />;
  if (outline.shape === "circle") return across;
  return (
    <>
      {across}
      <Measure from={{ x: b.x + text, y: a.y }} to={{ x: b.x + text, y: b.y }} words={`${num(2 * half.y)} mm`} text={text} />
    </>
  );
}

/** A dimension line, level or upright, broken by what it measures. */
function Measure({ from, to, words, text, beside = false }: { from: Point; to: Point; words: string; text: number; beside?: boolean }) {
  const upright = from.x === to.x;
  const [tx, ty] = upright ? [5, 0] : [0, 5];
  const middle = { x: (from.x + to.x) / 2, y: (from.y + to.y) / 2 };
  const at = beside ? { x: to.x + text * 0.6, y: to.y + text * 0.34 } : { x: middle.x, y: middle.y + text * 0.34 };
  return (
    <g pointerEvents="none">
      <path d={`M${from.x - tx} ${from.y - ty}l${2 * tx} ${2 * ty}M${to.x - tx} ${to.y - ty}l${2 * tx} ${2 * ty}M${from.x} ${from.y}L${to.x} ${to.y}`} strokeWidth={1.25} className={styles.dimensionInk} />
      <text
        x={at.x}
        y={at.y}
        textAnchor={beside ? "start" : "middle"}
        fontSize={text}
        transform={upright ? `rotate(-90 ${middle.x} ${middle.y})` : undefined}
        className={styles.halo}
      >
        {words}
      </text>
    </g>
  );
}

const RAMP_STEPS = 12;

/** What the colours of the spots stand for. */
export function ScaleLegend({ layout, scale, quantity }: { layout: ProbeLayout; scale: ColorScale; quantity: Quantity }) {
  const ramp = useId();
  if (!Number.isFinite(scale.min)) return null;
  const { pane, text, legendY } = layout;
  const { symbol, unit } = QUANTITIES[quantity];
  const labels = rangeLabels(scale.min, scale.max, unit);
  const width = Math.min(150, pane.width * 0.32);
  const x = pane.x + pane.width / 2 - width / 2;
  if (scale.flat) {
    return (
      <text x={pane.x + pane.width / 2} y={legendY} textAnchor="middle" fontSize={text}>
        <tspan className={styles.strong}>{symbol}</tspan> {formatEngineering(scale.min, unit)}
      </text>
    );
  }
  return (
    <g role="img" aria-label={`Color scale: ${symbol} from ${labels.low} to ${labels.high} ${labels.unit}`}>
      <linearGradient id={ramp}>
        {Array.from({ length: RAMP_STEPS + 1 }, (_, i) => (
          <stop key={i} offset={i / RAMP_STEPS} stopColor={resistanceRamp(i / RAMP_STEPS)} />
        ))}
      </linearGradient>
      <rect x={x} y={legendY - text * 0.78} width={width} height={text * 0.85} fill={`url(#${ramp})`} className={own.ramp} />
      <text x={x - 7} y={legendY} textAnchor="end" fontSize={text}>
        <tspan className={styles.strong}>{symbol}</tspan> {labels.low}
      </text>
      <text x={x + width + 7} y={legendY} fontSize={text}>
        {labels.high} {labels.unit}
      </text>
    </g>
  );
}

export const spotScale = (spots: ProbeSpot[]): ColorScale =>
  colorScale(
    spots.filter((spot) => spot.at !== null && !spot.excluded).map((spot) => spot.value),
    resistanceRamp,
  );
