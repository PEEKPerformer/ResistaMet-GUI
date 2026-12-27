// The two-ended circuit: the instrument's terminals, the leads and the sample,
// lit by what the instrument reports. The length marked under the sample is
// the part the number is of: between the sense taps in 4-wire, leads and all
// in 2-wire.

import type { ReactNode } from "react";
import { classes, belowBlock, Conductor, CurrentArrow, Flow, isLive, Terminals } from "./Conductor";
import { NoteText } from "./NoteText";
import { fitted, roundedPath } from "./paths";
import {
  describeWiring,
  forceLook,
  measuredPath,
  measuredWords,
  notesFor,
  senseLook,
  terminalsReported,
  type CircuitReport,
  type Note,
  type Quantity,
} from "./report";
import { layoutWiring, type WiringLayout } from "./wiringLayout";
import styles from "./circuit.module.css";

export interface WiringProps {
  width: number;
  height: number;
  /** Read-backs and the status word of the last reading, never settings. */
  report: CircuitReport;
  /** The wiring that was set. */
  asked: 2 | 4;
  sample: string;
  /** What the marked length stands for: R, or V where the voltage is set or
   *  read. null marks nothing. */
  quantity?: Quantity | null;
  /** A paused run is still live, and is drawn so. */
  paused?: boolean;
  /** The voltage between the leads when it is above the touch threshold: "60 V". */
  hazard?: string | null;
  /** The limit in force, shown when the source is at it: "5 V". */
  limit?: string | null;
  /** The current goes in at Force LO. */
  reverse?: boolean;
  /** Let the current be seen to move. */
  flow?: boolean;
}

export function Wiring({
  width,
  height,
  report,
  asked,
  sample,
  quantity = "R",
  paused = false,
  hazard = null,
  limit = null,
  reverse = false,
  flow = false,
}: WiringProps) {
  const l = layoutWiring(width, height);
  const force = forceLook(report, hazard !== null);
  const sense = senseLook(report, asked, hazard !== null);
  const path = measuredPath(report, asked);
  const live = isLive(force);
  const arrows = { size: l.lead * 0.95, reverse, hazard: force === "hazard" };

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label={describeWiring({ report, asked, paused, quantity, sample, hazard, limit })}
      className={styles.drawing}
    >
      {quantity !== null && force === "live" && path.reported && path.wires === 2
        ? [l.forceHi, l.forceLo].map((lead, i) => (
            <path key={i} d={roundedPath(lead, l.lead * 1.5)} strokeWidth={l.lead + 13} className={classes(styles.conductor, quantity === "R" ? styles.included : styles.includedV)} />
          ))
        : null}
      <Conductor points={l.forceHi} kind="force" look={force} width={l.lead} />
      <Conductor points={l.forceLo} kind="force" look={force} width={l.lead} />
      {sense !== null
        ? [l.senseHi, l.senseLo].map((lead, i) => <Conductor key={i} points={belowBlock(lead, l.terminals)} kind="sense" look={sense} width={l.lead} />)
        : null}
      {live && flow && !paused ? [l.forceHi, l.forceLo].map((lead, i) => <Flow key={i} points={lead} width={l.lead} reverse={reverse} />) : null}
      <Sample layout={l} name={sample} live={live} hazardous={force === "hazard"} tapped={sense} measured={quantity !== null && path.reported ? path.wires : null} quantity={quantity} reverse={reverse} />
      {live ? (
        <>
          <CurrentArrow points={l.forceHi} {...arrows} />
          <CurrentArrow points={l.forceLo} {...arrows} />
        </>
      ) : null}
      <Terminals block={l.terminals} text={l.text} reported={terminalsReported(report)} force={force} sense={sense} />
      {quantity !== null ? <Dimension layout={l} quantity={quantity} wires={path.wires} reported={path.reported} /> : null}
      <Notes layout={l} notes={notesFor({ report, asked, paused, hazard, limit }, "the leads")} />
    </svg>
  );
}

interface SampleProps {
  layout: WiringLayout;
  name: string;
  live: boolean;
  hazardous: boolean;
  tapped: ReturnType<typeof senseLook>;
  measured: 2 | 4 | null;
  quantity: Quantity | null;
  reverse: boolean;
}

function Sample({ layout: l, name, live, hazardous, tapped, measured, quantity, reverse }: SampleProps) {
  const { x, y, width, height } = l.sample;
  const [from, to] = measured === 4 ? l.taps : [x, x + width];
  const size = Math.min(l.text * 1.4, height * 0.5);
  const lines = height >= 60 ? 5 : height >= 40 ? 4 : 3;
  const tap = l.clamp * 0.62;
  return (
    <g>
      <rect x={x} y={y} width={width} height={height} className={styles.film} />
      {hazardous ? <rect x={x} y={y} width={width} height={height} className={styles.energised} /> : null}
      {live && !hazardous && measured !== null ? (
        <rect x={from} y={y + 0.75} width={to - from} height={height - 1.5} className={quantity === "V" ? styles.measuredV : styles.measured} />
      ) : null}
      {live && !hazardous
        ? Array.from({ length: lines }, (_, i) => {
            const at = y + (height * (i + 0.5)) / lines;
            const run = [
              { x: x + l.clamp, y: at },
              { x: x + width - l.clamp, y: at },
            ];
            return (
              <g key={i}>
                <line x1={run[0]!.x} y1={at} x2={run[1]!.x} y2={at} strokeWidth={1.25} className={styles.line} />
                <CurrentArrow points={run} at={i % 2 ? 0.9 : 0.12} size={4.5} reverse={reverse} hazard={false} />
              </g>
            );
          })
        : null}
      <rect x={x} y={y} width={l.clamp} height={height} className={styles.clamp} />
      <rect x={x + width - l.clamp} y={y} width={l.clamp} height={height} className={styles.clamp} />
      {tapped !== null
        ? l.taps.map((at) => (
            <rect
              key={at}
              x={at - tap / 2}
              y={y - 2}
              width={tap}
              height={tap}
              className={classes(styles.tap, tapped === "live" && styles.tapLive, (tapped === "asked" || tapped === "unknown") && styles.tapAsked)}
            />
          ))
        : null}
      <text x={x + width / 2} y={y + height / 2 + size * 0.34} textAnchor="middle" fontSize={size} strokeWidth={size * 0.45} className={styles.name}>
        {fitted(name, width - 2 * l.clamp - size, size)}
      </text>
    </g>
  );
}

/** The marked length: solid once the instrument has said which wiring it is. */
function Dimension({ layout: l, quantity, wires, reported }: { layout: WiringLayout; quantity: Quantity; wires: 2 | 4; reported: boolean }) {
  const [from, to] = wires === 4 ? l.taps : [l.forceHi[2]!.x - l.lead / 2, l.width - l.forceHi[2]!.x + l.lead / 2];
  const y = l.dimensionY;
  return (
    <g>
      <path
        d={`M${from} ${y - 5}V${y + 5}M${to} ${y - 5}V${y + 5}M${from} ${y}H${to}`}
        strokeWidth={2.25}
        strokeDasharray={reported ? undefined : "5 4"}
        className={quantity === "R" ? styles.dimensionR : styles.dimensionV}
      />
      <text x={l.width / 2} y={y + l.text * 1.25} textAnchor="middle" fontSize={l.text}>
        <tspan className={styles.strong}>{quantity}</tspan> {measuredWords(quantity, wires)}
      </text>
    </g>
  );
}

function Notes({ layout: l, notes }: { layout: WiringLayout; notes: Note[] }): ReactNode {
  const { clear, text } = l;
  const room = clear.height - 6;
  // What does not fit is still in the drawing's description.
  const shown: { kind: Note["kind"]; words: string; height: number }[] = [];
  let used = 0;
  for (const { kind, text: words, more } of notes) {
    const lines = [{ kind, words, height: text * (kind === "volts" ? 1.9 : kind === "limit" ? 1.6 : 1.25) }];
    if (more !== undefined) lines.push({ kind: kind === "volts" ? "plain" : kind, words: more, height: text * 1.25 });
    const height = lines.reduce((sum, line) => sum + line.height, 0);
    if (used + height > room && shown.length > 0) break;
    shown.push(...lines);
    used += height;
  }
  const x = clear.x + clear.width / 2;
  let y = clear.y + 3 + (room - used) / 2;
  return shown.map(({ kind, words, height }) => {
    const size = kind === "volts" ? text * 1.7 : text;
    const baseline = y + height / 2 + size * 0.34;
    y += height;
    return (
      <NoteText key={words} x={x} y={baseline} size={size} kind={kind} centred>
        {words}
      </NoteText>
    );
  });
}
