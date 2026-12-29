// The four-point probe on the sample. On the left or above, the probe under a
// magnifier; beside it the sample to scale with the spots measured so far and
// the place of this one. Lit by what the instrument reports.
//
// The probe is placed by a click or a drag, by the arrow keys, and by typing in
// fields of the view's own: all three end in `onPosition`. Its angle is set by
// the handle at its last tip, the bracket keys, or a field, and ends in
// `onAngle`.

import { useMemo, useRef, type KeyboardEvent, type PointerEvent } from "react";
import { figureHalfExtents, type FigurePhoto, type Quantity } from "../../lib/map/figure";
import { probeTips, toFigure, type Outline, type Point } from "../../lib/map/geometry";
import { classes, isLive } from "./Conductor";
import { probeLines } from "./currentLines";
import { NoteText } from "./NoteText";
import { outerTangents } from "./paths";
import { layoutProbe, nudged, ringRadius, tipsOffSample, turned, wordAtRing, type ProbeLayout } from "./probeLayout";
import { ProbeHead } from "./ProbeHead";
import { edgeWords, outlineWords, positionWords, type EdgeEffect, type ProbeSpot } from "./probeSpots";
import { forceLook, inOneLine, notesFor, outputWords, senseLook, terminalsReported, type CircuitReport, type Note } from "./report";
import { SampleGround, SampleSize, ScaleLegend, SpotCells, Spots, spotScale, type SpotLabels } from "./SampleMap";
import { useProbePointer, type PhotoTool } from "./useProbePointer";
import styles from "./circuit.module.css";
import own from "./probe.module.css";

export interface ProbeProps {
  width: number;
  height: number;
  /** Read-backs and the status word of the last reading, never settings. */
  report: CircuitReport;
  /** null: the sample's dimensions are missing. */
  outline: Outline | null;
  spacingMm: number;
  /** Direction of the array, degrees anticlockwise from +x. */
  angleDeg: number;
  /** Where the spot being measured is, or the next one: mm from the centre, y
   *  up. null: none was given. */
  position: Point | null;
  /** The backend's word on that position. */
  edge?: EdgeEffect | null;
  spots?: ProbeSpot[];
  quantity?: Quantity;
  labels?: SpotLabels;
  /** Fill each spot's nearest-neighbour cell. */
  cells?: boolean;
  photo?: FigurePhoto | null;
  photoTool?: PhotoTool | null;
  selected?: number | null;
  onSelect?: (index: number | null) => void;
  /** Left out while the position may not change. null clears it. */
  onPosition?: (at: Point | null) => void;
  onAngle?: (degrees: number) => void;
  /** A paused run is still live, and is drawn so. */
  paused?: boolean;
  /** The voltage on the tips when it is above the touch threshold: "60 V". */
  hazard?: string | null;
  /** The limit in force, shown when the source is at it: "5 V". */
  limit?: string | null;
}

const SHEET: Outline = { shape: "unbounded" };

export function Probe({
  width,
  height,
  report,
  outline,
  spacingMm,
  angleDeg,
  position,
  edge = null,
  spots = [],
  quantity = "rs",
  labels = "none",
  cells = false,
  photo = null,
  photoTool = null,
  selected = null,
  onSelect,
  onPosition,
  onAngle,
  paused = false,
  hazard = null,
  limit = null,
}: ProbeProps) {
  const svg = useRef<SVGSVGElement>(null);
  // Without edges and without a photograph the spots say how much to show.
  const placed = [...spots.map(({ at }) => at), position].flatMap((at) => (at === null ? [] : [{ x_mm: at.x, y_mm: at.y }]));
  const half = figureHalfExtents(outline ?? SHEET, photo, placed);
  const layout = layoutProbe(width, height, half, outline?.shape === "rectangle");
  const { view, pane, head } = layout;
  const { handlers, startTurn } = useProbePointer(svg, { layout, spacingMm, position, photo, photoTool, onPosition, onAngle });

  const live = report.output === "on";
  const tipsOff = position === null ? [] : tipsOffSample(outline, position, angleDeg, spacingMm);
  const scale = spotScale(spots);
  const scaleKnown = outline !== null && (outline.shape !== "unbounded" || (photo ? photo.calibrated : placed.length > 0));

  // Without a position there is no telling where the edges are, and without
  // edges the sheet is taken as endless, as the backend takes it.
  const drawn = live && tipsOff.length === 0 && outline !== null && (position !== null || outline.shape === "unbounded");
  const shape = JSON.stringify(outline);
  const { x: px, y: py } = position ?? { x: 0, y: 0 };
  const lines = useMemo(() => {
    if (!drawn) return [];
    const tips = probeTips({ x: px, y: py }, angleDeg, spacingMm);
    return probeLines(JSON.parse(shape) as Outline, tips[0], tips[3]);
  }, [drawn, shape, px, py, angleDeg, spacingMm]);

  const keyDown = (e: KeyboardEvent<SVGRectElement>) => {
    if (!onPosition || photoTool) return;
    const moved = nudged(position, e.key, e.shiftKey);
    const turn = { "[": 1, "]": -1, "{": 15, "}": -15 }[e.key];
    if (moved) onPosition(moved);
    else if (turn !== undefined && onAngle) onAngle(turned(angleDeg, turn));
    else if ((e.key === "Escape" || e.key === "Delete" || e.key === "Backspace") && position) onPosition(null);
    else return;
    e.preventDefault();
    e.stopPropagation();
  };

  const effect = edgeWords(edge, tipsOff);
  const sense = senseLook(report, 4, hazard !== null);
  const notes = notesFor({ report, asked: 4, paused, hazard, limit }, "the tips");
  const where = position === null ? "no position" : positionWords(position, angleDeg);
  const placing = onPosition !== undefined && photoTool === null;
  const summary = [
    `Four-point probe. ${outputWords(report, paused)}. ${outlineWords(outline)}, tips ${spacingMm.toFixed(3)} mm apart`,
    `${report.output === "off" || report.output === "unread" ? "Next spot" : "This spot"} at ${where}`,
    ...(effect ? [effect] : []),
    ...(notes.length > 0 ? [notes.map(inOneLine).join(". ")] : []),
    ...(live ? ["Current enters at tip 1 and leaves at tip 4, voltage is read between tips 2 and 3"] : []),
  ].join(". ");

  return (
    <svg
      ref={svg}
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      role="group"
      aria-label={`${summary}.`}
      className={classes(styles.drawing, photoTool?.kind === "align" && own.grabbing, (placing || photoTool?.kind === "scale") && own.placing)}
      {...handlers}
    >
      <SampleGround layout={layout} outline={outline} photo={photo} lines={position === null ? [] : lines} />
      {cells ? <SpotCells layout={layout} outline={outline} spots={spots} scale={scale} /> : null}
      <rect
        {...pane}
        className={own.pane}
        {...(placing
          ? {
              tabIndex: 0,
              role: "application",
              "aria-label": `Probe position, ${where}. Arrow keys move it 0.1 mm, with Shift 1 mm.${onAngle ? " Brackets turn it." : ""}`,
              onKeyDown: keyDown,
            }
          : {})}
      />
      <Spots layout={layout} spots={spots} scale={scale} quantity={quantity} labels={labels} spacingMm={spacingMm} angleDeg={angleDeg} selected={selected} onSelect={onSelect} />
      {position !== null && scaleKnown ? (
        <Placement
          layout={layout}
          position={position}
          angleDeg={angleDeg}
          spacingMm={spacingMm}
          output={report.output}
          sensing={isLive(sense)}
          off={tipsOff}
          spots={spots.flatMap(({ at }) => (at === null ? [] : [toFigure(view, at)]))}
          onTurn={placing && onAngle ? startTurn : null}
        />
      ) : null}
      {photoTool?.kind === "scale" ? <ScalePoints points={photoTool.points.map((p) => toFigure(view, p))} /> : null}
      <SampleSize layout={layout} outline={outline} photo={photo} scaleKnown={scaleKnown} />
      <ScaleLegend layout={layout} scale={scale} quantity={quantity} />
      {head ? (
        <ProbeHead
          layout={layout}
          head={head}
          outline={outline}
          position={position}
          angleDeg={angleDeg}
          spacingMm={spacingMm}
          force={forceLook(report, hazard !== null)}
          sense={sense}
          terminalsReported={terminalsReported(report)}
          lines={lines}
          tipsOff={tipsOff}
        />
      ) : null}
      <ProbeNotes layout={layout} where={position === null ? "No position" : where} effect={effect === null ? null : { kind: tipsOff.length > 0 ? "alarm" : "plain", text: effect }} notes={notes} />
    </svg>
  );
}

interface PlacementProps {
  layout: ProbeLayout;
  position: Point;
  angleDeg: number;
  spacingMm: number;
  output: CircuitReport["output"];
  sensing: boolean;
  /** The tips that are off the sample. */
  off: number[];
  /** Where the measured ones are, in the figure. */
  spots: Point[];
  onTurn: ((e: PointerEvent<SVGElement>) => void) | null;
}

/** This spot on the sample: dashed while it is only where the next one goes,
 *  solid once the output is on there. */
function Placement({ layout, position, angleDeg, spacingMm, output, sensing, off, spots, onTurn }: PlacementProps) {
  const live = output === "on";
  const { view, head, text } = layout;
  const centre = toFigure(view, position);
  const r = ringRadius(layout, spacingMm);
  const tips = probeTips(position, angleDeg, spacingMm).map((tip) => toFigure(view, tip));
  const dot = Math.max(1.6, Math.min(4, 0.16 * spacingMm * view.pxPerMm));
  const direction = { x: Math.cos((angleDeg * Math.PI) / 180), y: -Math.sin((angleDeg * Math.PI) / 180) };
  const handle = { x: centre.x + direction.x * (r + 17), y: centre.y + direction.y * (r + 17) };
  const reach = head && outerTangents(head.lens.centre, head.lens.radius, centre, r);
  return (
    <g>
      <g pointerEvents="none">
        {reach?.map(([a, b], i) => <line key={i} x1={a.x} y1={a.y} x2={b.x} y2={b.y} strokeWidth={1} className={own.reach} />)}
        <circle cx={centre.x} cy={centre.y} r={r} className={classes(own.ring, live ? own.ringLive : own.ringNext, off.length > 0 && own.ringOff)} />
        {tips.map((tip, i) => (
          <circle key={i} cx={tip.x} cy={tip.y} r={dot} className={off.includes(i + 1) ? own.dotOff : i === 0 || i === 3 ? (live ? own.dotForce : own.dot) : sensing ? own.dotSense : own.dot} />
        ))}
        {output !== "off" && output !== "unread" ? null : (
          <text {...wordAtRing(layout, centre, r, spots)} fontSize={text} className={classes(own.onSample, styles.strong)}>
            next
          </text>
        )}
      </g>
      {onTurn ? (
        <g
          className={own.handle}
          onPointerDown={(e) => {
            e.stopPropagation();
            onTurn(e);
          }}
        >
          <line x1={centre.x + direction.x * r} y1={centre.y + direction.y * r} x2={handle.x} y2={handle.y} strokeWidth={1.5} className={styles.casing} />
          <circle cx={handle.x} cy={handle.y} r={12} className={own.grip} />
          <circle cx={handle.x} cy={handle.y} r={4.5} className={own.knob} />
        </g>
      ) : null}
    </g>
  );
}

/** Where the probe is, what presses, and what the edge does: beside the
 *  magnifier, or in the corner of the pane when there is none. */
function ProbeNotes({ layout, where, effect, notes }: { layout: ProbeLayout; where: string; effect: Note | null; notes: Note[] }) {
  const { text, head, pane } = layout;
  const at = head?.notes ?? { x: pane.x + 4, y: pane.y + text };
  const centred = head !== null && at.x === head.lens.centre.x;
  const lines: Note[] = [...notes, ...(effect ? [effect] : [])];
  return (
    <g pointerEvents="none">
      {head ? (
        <text x={at.x} y={at.y} textAnchor={centred ? "middle" : "start"} fontSize={text} className={styles.halo}>
          {where}
        </text>
      ) : null}
      {lines.map((note, i) => (
        <NoteText key={note.text} x={at.x} y={at.y + (i + (head ? 1 : 0)) * text * 1.35} size={text} kind={note.kind} centred={centred}>
          {inOneLine(note)}
        </NoteText>
      ))}
    </g>
  );
}

/** The two points of a scale calibration, and the line between them. */
function ScalePoints({ points }: { points: Point[] }) {
  return (
    <g pointerEvents="none">
      {points.length === 2 ? <line x1={points[0]!.x} y1={points[0]!.y} x2={points[1]!.x} y2={points[1]!.y} strokeWidth={2} className={styles.casing} /> : null}
      {points.map((p, i) => (
        <circle key={i} cx={p.x} cy={p.y} r={4.5} className={own.knob} />
      ))}
    </g>
  );
}
