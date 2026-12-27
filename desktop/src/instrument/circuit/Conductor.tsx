// The parts every circuit drawing is made of: conductors, the arrows on them,
// and the instrument's four terminals with their output contacts.

import type { Point } from "../../lib/map/geometry";
import { middleOfLongest, pointAlong, roundedPath } from "./paths";
import type { Look } from "./report";
import { TERMINALS, type TerminalBlock } from "./wiringLayout";
import styles from "./circuit.module.css";

export type LeadKind = "force" | "sense";

export const isLive = (look: Look | null): boolean => look === "live" || look === "hazard";

/** Class names, leaving out what does not apply. */
export const classes = (...names: (string | false | undefined)[]): string => names.filter(Boolean).join(" ");

function Stroke({ d, width, className, dash }: { d: string; width: number; className: string | undefined; dash?: string }) {
  return <path d={d} strokeWidth={width} strokeDasharray={dash} className={classes(styles.conductor, className)} />;
}

/** One lead. `width` is a force lead's; a sense lead is drawn thinner. */
export function Conductor({ points, kind, look, width }: { points: Point[]; kind: LeadKind; look: Look; width: number }) {
  const d = roundedPath(points, width * 1.5);
  const force = kind === "force";
  const w = force ? width : Math.max(3, width * 0.45);
  switch (look) {
    case "live":
      return force ? (
        <>
          <Stroke d={d} width={w} className={styles.casing} />
          <Stroke d={d} width={w * 0.52} className={styles.current} />
        </>
      ) : (
        <Stroke d={d} width={w} className={styles.voltage} />
      );
    case "hazard":
      return (
        <>
          <Stroke d={d} width={w + 4} className={styles.hazardEdge} />
          <Stroke d={d} width={w + 1.5} className={styles.hazard} />
          <Stroke d={d} width={w + 1.5} className={styles.hazardBand} dash="6 9" />
        </>
      );
    case "hazardAsked":
      return (
        <>
          <Stroke d={d} width={w + 4} className={styles.hazardEdge} dash="8 5" />
          <Stroke d={d} width={w + 1.5} className={styles.hazard} dash="8 5" />
          <Stroke d={d} width={Math.max(1.5, w - 3.5)} className={styles.hollow} />
        </>
      );
    case "asked":
      return force ? (
        <>
          <Stroke d={d} width={w} className={styles.asked} dash="6 4.5" />
          <Stroke d={d} width={w - 3.5} className={styles.hollow} />
        </>
      ) : (
        <Stroke d={d} width={2} className={styles.asked} dash="5 4.5" />
      );
    case "unknown":
      return (
        <>
          <Stroke d={d} width={force ? w : 2.5} className={styles.unknown} dash="7 5.5" />
          {force ? <Stroke d={d} width={w - 4} className={styles.hollow} /> : null}
        </>
      );
    case "open":
      return (
        <>
          <Stroke d={d} width={force ? w : w + 0.5} className={force ? styles.casing : styles.senseCasing} />
          <Stroke d={d} width={force ? w - 3.5 : w - 2} className={styles.hollow} />
        </>
      );
  }
}

/** Beads that drift along a live force lead. Decoration: reduced motion
 *  removes them, and the arrows stay. */
export function Flow({ points, width, reverse }: { points: Point[]; width: number; reverse: boolean }) {
  return (
    <path
      d={roundedPath(points, width * 1.5)}
      strokeWidth={width * 0.34}
      strokeDasharray="0 26"
      className={classes(styles.conductor, styles.flow, reverse && styles.reverse)}
    />
  );
}

/** The direction of the current: on the longest run of a lead, or a fraction
 *  `at` of the way along it. */
export function CurrentArrow({ points, at, size, reverse, hazard }: { points: Point[]; at?: number; size: number; reverse: boolean; hazard: boolean }) {
  const { at: p, degrees } = at === undefined ? middleOfLongest(points) : pointAlong(points, at);
  return (
    <path
      transform={`translate(${p.x} ${p.y}) rotate(${reverse ? degrees + 180 : degrees})`}
      d={`M${size} 0L${-size * 0.75} ${-size}V${size}z`}
      className={hazard ? styles.arrowHazard : styles.arrow}
    />
  );
}

/** The output contact below a force terminal: open when the output is off. */
function OutputContact({ x, from, to, look }: { x: number; from: number; to: number; look: Look }) {
  const top = from + 6;
  const pivot = to - 3;
  const unknown = look === "unknown";
  const lean = isLive(look) ? 0 : unknown ? 16 : 32;
  const reach = pivot - top;
  const tip = { x: x + reach * Math.sin((lean * Math.PI) / 180), y: pivot - reach * Math.cos((lean * Math.PI) / 180) };
  const wire = classes(styles.contact, unknown && styles.contactUnknown);
  return (
    <>
      <line x1={x} y1={from} x2={x} y2={top - 3} className={wire} />
      <line x1={x} y1={pivot} x2={tip.x} y2={tip.y} className={wire} />
      <circle cx={x} cy={top} r={3} className={classes(styles.jack, unknown && styles.jackUnknown)} />
      <circle cx={x} cy={pivot} r={3.2} className={classes(styles.contactPost, unknown && styles.contactPostUnknown)} />
    </>
  );
}

const JACK = { live: "jackLive", hazard: "jackHazard", unknown: "jackUnknown", open: "", hazardAsked: "", asked: "" } as const;

/** The four terminals. `reported`: the instrument has said which side they are
 *  on; until then the block is dashed. */
export function Terminals({ block, text, reported, force, sense }: { block: TerminalBlock; text: number; reported: boolean; force: Look; sense: Look | null }) {
  const { box, jacks, contactEnd } = block;
  return (
    <g>
      <rect {...box} rx={5} className={reported ? styles.block : styles.blockUnread} />
      {TERMINALS.map((name, i) => {
        const jack = jacks[i]!;
        const look = i === 0 || i === 3 ? force : sense;
        return (
          <g key={name}>
            <text x={jack.x} y={text * 1.15 + 2} textAnchor="middle" fontSize={text} className={classes(styles.jackName, look === null && styles.unusedName)}>
              {name}
            </text>
            <circle cx={jack.x} cy={jack.y} r={4.5} className={classes(styles.jack, look === null ? styles.jackUnused : styles[JACK[look]])} />
            {i === 0 || i === 3 ? <OutputContact x={jack.x} from={box.y + box.height} to={contactEnd} look={force} /> : null}
          </g>
        );
      })}
    </g>
  );
}

/** The leads are drawn from under the block, so the sense leads start at it. */
export function belowBlock(points: Point[], block: TerminalBlock): Point[] {
  return [{ x: points[0]!.x, y: block.box.y + block.box.height }, ...points.slice(1)];
}
