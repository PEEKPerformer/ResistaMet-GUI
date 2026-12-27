// The van der Pauw rewiring: what to do with the leads now, the square with a
// tag at the end of every lead, and the four wirings with what was measured.
//
// Where the leads are is an instruction. The instrument cannot tell which
// contact a lead is on, so a lead is dashed until the output is on, and the
// picture never says that the contacts have been checked.

import { useMemo, type CSSProperties } from "react";
import { classes, Conductor, CurrentArrow, isLive } from "./Conductor";
import { cornerLines } from "./currentLines";
import { fitted, polyline } from "./paths";
import { disagreement, forceLook, senseLook, type CircuitReport, type Look } from "./report";
import { CONTACTS, CORNER, cornersMoved, f76Labels, LEAD_NAME, LEADS, stepNote, stepWords, wiringInWords, wiringOf, type Lead, type Wiring, type WiringStep } from "./vdpMoves";
import { cornerAt, layoutVdp, leadEnd, moveArrows, tagAt, type MoveArrow, type SquareLayout } from "./vdpLayout";
import styles from "./circuit.module.css";
import own from "./VdpWiring.module.css";

/** The cable a bench uses for a lead. The name is written beside the colour. */
export interface Cable {
  colour: string;
  name: string;
}

export interface VdpWiringProps {
  width: number;
  height: number;
  /** Read-backs and the status word of the last reading, never settings. */
  report: CircuitReport;
  /** The backend's wirings: GET /schema/settings, `modes.vdp.wiring`. */
  steps: WiringStep[];
  /** Index of the wiring the run asks for or measures. */
  current: number;
  /** Index of the wiring measured last, where the leads still are. null:
   *  nothing is connected yet. */
  connected: number | null;
  /** V / I of each wiring as text, from the backend. null: not measured. */
  resistances: (string | null)[];
  sample: string;
  cables?: Partial<Record<Lead, Cable>>;
  /** The finished result: "56.64" and "± 0.21 Ω/sq". */
  result?: { value: string; uncertainty: string } | null;
  /** Measure a wiring again. Left out while that cannot be done. */
  onRetake?: (index: number) => void;
  /** The voltage on the leads when it is above the touch threshold. */
  hazard?: string | null;
}

export function VdpWiring({ width, height, report, steps, current, connected, resistances, sample, cables = {}, result = null, onRetake, hazard = null }: VdpWiringProps) {
  const layout = layoutVdp(width, height, Object.keys(cables).length > 0);
  const wirings = steps.map(wiringOf);
  const to = wirings[current] ?? null;
  const from = connected === null ? null : (wirings[connected] ?? null);
  if (to === null) return <p className={own.sub}>The backend gave no wiring to draw.</p>;

  const done = result !== null && report.output === "off";
  const live = report.output === "on";
  const instructing = report.output === "off" && !done;
  const wrong = disagreement(report, 4);
  const force = done ? "open" : instructing ? "asked" : forceLook(report, hazard !== null);
  const sense = done || instructing ? force : (senseLook(report, 4, hazard !== null) ?? "asked");
  const sized = { width, height, "--text": `${layout.square.text}px`, "--heading": `${layout.heading}px`, "--strip": `${layout.strip}px` } as CSSProperties;

  return (
    <div className={own.wiring} style={sized}>
      <div>
        <h2 className={classes(own.step, report.output === "unknown" && own.alarm)} aria-live="polite">
          {done ? sample : stepWords(report, from, to, current + 1)}
        </h2>
        <p className={own.sub}>
          {wrong ? <strong className={own.alarm}>{wrong.join(", ")}. </strong> : null}
          {done ? "Sheet resistance from the four wirings" : stepNote(report, hazard)}
        </p>
      </div>
      <div className={own.body} data-list={layout.list ?? "none"}>
        <Square layout={layout.square} from={instructing ? from : null} to={to} force={force} sense={sense} cables={cables} sample={sample} result={done ? result : null} />
        {layout.list ? <Moves from={instructing ? from : null} to={to} cables={cables} /> : null}
      </div>
      <ol className={classes(own.strip, layout.narrow && own.narrow)}>
        {steps.map((step, i) => {
          const wiring = wirings[i];
          const now = i === current && !done;
          const measured = resistances[i] ?? null;
          return (
            <li key={step.index} className={own.cell} aria-current={now ? "step" : undefined}>
              {wiring ? <Small wiring={wiring} /> : null}
              <span className={own.value}>{measured ?? (now ? (live ? "measuring" : "now") : "–")}</span>
              <span className={own.caption}>
                Wiring {i + 1}
                {wiring ? <span className={own.f76}>V {f76Labels(wiring)[0]}</span> : null}
              </span>
              {measured !== null && onRetake && report.output === "off" ? (
                <button type="button" className={own.retake} aria-label={`Retake wiring ${i + 1}`} onClick={() => onRetake(i)}>
                  Retake
                </button>
              ) : null}
            </li>
          );
        })}
      </ol>
    </div>
  );
}

interface SquareProps {
  layout: SquareLayout;
  /** Where the leads come from; null draws no moves. */
  from: Wiring | null;
  to: Wiring;
  force: Look;
  sense: Look;
  cables: Partial<Record<Lead, Cable>>;
  sample: string;
  result: { value: string; uncertainty: string } | null;
}

function Square({ layout: l, from, to, force, sense, cables, sample, result }: SquareProps) {
  const { centre, side, text } = l;
  const live = isLive(force);
  const numeral = Math.max(text, Math.min(34, side * 0.085));
  const cut = Math.max(12, Math.min(44, side * 0.12));
  const big = Math.min(side * 0.3, 150);
  const crossed = from !== null && LEADS.some((lead) => cornersMoved(from[lead], to[lead]) === 2);
  const flowing = force === "live";
  const { forceHi, forceLo } = to;
  const lines = useMemo(() => (flowing ? cornerLines(CORNER[forceHi], CORNER[forceLo]) : []), [flowing, forceHi, forceLo]);
  return (
    <svg width={l.width} height={l.height} viewBox={`0 0 ${l.width} ${l.height}`} role="img" aria-label={`Square sample, contacts numbered counter-clockwise from the top left. ${wiringInWords(to)}.`} className={styles.drawing}>
      <rect x={centre.x - side / 2} y={centre.y - side / 2} width={side} height={side} className={styles.film} />
      {force === "hazard" ? <rect x={centre.x - side / 2} y={centre.y - side / 2} width={side} height={side} className={styles.energised} /> : null}
      {result ? <rect x={centre.x - side / 2} y={centre.y - side / 2} width={side} height={side} className={styles.measured} /> : null}
      {lines.map((line, i) => (
        <path key={i} d={polyline(line.map((p) => ({ x: centre.x + p.x * side, y: centre.y + p.y * side })))} strokeWidth={1.25} className={styles.line} />
      ))}
      {CONTACTS.map((contact) => {
        const { x, y } = cornerAt(l, contact);
        const [i, j] = [Math.sign(CORNER[contact].x), Math.sign(CORNER[contact].y)];
        return (
          <g key={contact}>
            <path d={`M${x} ${y}H${x - i * cut}L${x} ${y - j * cut}z`} className={classes(styles.clamp, own.contact)} />
            <text x={x - i * (cut + numeral * 0.32)} y={y - j * (cut + numeral * 0.32) + numeral * 0.35} textAnchor="middle" fontSize={numeral} className={styles.name} strokeWidth={5}>
              {contact}
            </text>
          </g>
        );
      })}
      {result ? (
        <>
          <text x={centre.x} y={centre.y + big * 0.22} textAnchor="middle" fontSize={big} className={own.result}>
            {result.value}
          </text>
          <text x={centre.x} y={centre.y + big * 0.72} textAnchor="middle" fontSize={big * 0.36}>
            {result.uncertainty}
          </text>
        </>
      ) : crossed ? null : (
        <text x={centre.x} y={centre.y + text * 0.45} textAnchor="middle" fontSize={text * 1.3} strokeWidth={8} className={styles.name}>
          {fitted(sample, side * 0.6, text * 1.3)}
        </text>
      )}
      {from ? moveArrows(l, from, to).map((arrow, i) => <Bow key={i} arrow={arrow} size={text * 0.62} />) : null}
      {LEADS.map((lead) => {
        const contact = to[lead];
        const outer = lead === "forceHi" || lead === "forceLo";
        const [end, corner] = [leadEnd(l, contact), cornerAt(l, contact)];
        const start = from ? leadEnd(l, from[lead]) : end;
        const tag = tagAt(l, contact);
        const cable = cables[lead];
        const inset = cable ? text * 1.35 : text * 0.55;
        const travel = { "--dx": `${start.x - end.x}px`, "--dy": `${start.y - end.y}px` } as CSSProperties;
        return (
          <g key={`${lead}${from?.[lead] ?? ""}${contact}`} style={travel} className={from ? own.travel : undefined}>
            <Conductor points={[end, corner]} kind={outer ? "force" : "sense"} look={outer ? force : sense} width={l.leadWidth} />
            {live && outer ? <CurrentArrow points={lead === "forceHi" ? [end, corner] : [corner, end]} at={lead === "forceHi" ? 0.55 : 0.5} size={l.leadWidth * 0.85} reverse={false} hazard={force === "hazard"} /> : null}
            <rect x={tag.x} y={tag.y} width={l.tag.width} height={l.tag.height} rx={4} className={own.tag} />
            {cable ? <rect x={tag.x + text * 0.35} y={tag.y + text * 0.35} width={text * 0.62} height={l.tag.height - text * 0.7} fill={cable.colour} className={own.swatch} /> : null}
            <text x={tag.x + inset} y={tag.y + l.tag.height / 2 + text * 0.34} fontSize={text} className={styles.strong}>
              {LEAD_NAME[lead]}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

/** A move, as a bowed arrow. */
function Bow({ arrow: { from, bend, to }, size }: { arrow: MoveArrow; size: number }) {
  const angle = Math.atan2(to.y - bend.y, to.x - bend.x);
  const barb = (side: 1 | -1) => `${to.x - size * 1.5 * Math.cos(angle + side * 0.55)} ${to.y - size * 1.5 * Math.sin(angle + side * 0.55)}`;
  return <path d={`M${from.x} ${from.y}Q${bend.x} ${bend.y} ${to.x} ${to.y}M${barb(1)}L${to.x} ${to.y}L${barb(-1)}`} strokeWidth={size * 0.32} className={own.bow} />;
}

/** Every lead with the contact it leaves and the one it goes to. */
function Moves({ from, to, cables }: { from: Wiring | null; to: Wiring; cables: Partial<Record<Lead, Cable>> }) {
  return (
    <ul className={own.moves}>
      {LEADS.map((lead) => {
        const cable = cables[lead];
        const moved = from !== null && from[lead] !== to[lead];
        return (
          <li key={lead}>
            {cable ? <span className={own.chip} style={{ background: cable.colour }} /> : null}
            <span className={own.lead}>{LEAD_NAME[lead]}</span>
            {cable ? <span className={own.cable}>{cable.name}</span> : null}
            <span className={own.contacts} aria-label={moved ? `from contact ${from[lead]} to contact ${to[lead]}` : `contact ${to[lead]}`}>
              {moved ? (
                <>
                  <span className={own.was}>{from[lead]}</span>
                  <svg viewBox="0 0 26 14" className={own.arrow} aria-hidden="true">
                    <path d="M1 7H24M17 1l7 6-7 6" />
                  </svg>
                </>
              ) : null}
              <strong>{to[lead]}</strong>
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** A wiring at a glance: the side the current runs along, and the side the
 *  voltage is read on. */
function Small({ wiring }: { wiring: Wiring }) {
  const at = (contact: Wiring[Lead]) => `${20 + CORNER[contact].x * 26} ${20 + CORNER[contact].y * 26}`;
  return (
    <svg viewBox="0 0 40 40" className={own.small} aria-hidden="true">
      <rect x="7" y="7" width="26" height="26" className={own.smallSquare} />
      <path d={`M${at(wiring.forceHi)}L${at(wiring.forceLo)}`} strokeWidth="8" className={styles.casing} strokeLinecap="round" />
      <path d={`M${at(wiring.forceHi)}L${at(wiring.forceLo)}`} strokeWidth="4" className={styles.current} strokeLinecap="round" />
      <path d={`M${at(wiring.senseHi)}L${at(wiring.senseLo)}`} strokeWidth="3" className={styles.voltage} strokeLinecap="round" />
    </svg>
  );
}
