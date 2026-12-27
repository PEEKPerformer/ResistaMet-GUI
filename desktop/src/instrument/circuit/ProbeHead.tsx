// The probe under the magnifier: the four leads down to the four tips, the tip
// spacing, the edge if it is near, and the current through the film while the
// output is on. The array is always level here; the sample turns under it.

import { useId } from "react";
import { num, probeTips, type Outline, type Point } from "../../lib/map/geometry";
import { classes, belowBlock, Conductor, CurrentArrow, isLive, Terminals } from "./Conductor";
import { polyline } from "./paths";
import { intoLens, type ProbeLayout } from "./probeLayout";
import type { Look } from "./report";
import styles from "./circuit.module.css";
import own from "./probe.module.css";

interface Props {
  layout: ProbeLayout;
  head: NonNullable<ProbeLayout["head"]>;
  outline: Outline | null;
  /** null: no position was given, so no edge can be drawn. */
  position: Point | null;
  angleDeg: number;
  spacingMm: number;
  force: Look;
  /** Solid only once the instrument has reported 4-wire. */
  sense: Look | null;
  terminalsReported: boolean;
  /** Current lines on the sample, mm. */
  lines: Point[][];
  tipsOff: number[];
}

export function ProbeHead({ layout, head, outline, position, angleDeg, spacingMm, force, sense, terminalsReported, lines, tipsOff }: Props) {
  const clip = useId();
  const { terminals, lens } = head;
  const { centre, radius } = lens;
  const { text, lead } = layout;
  const probe = position ?? { x: 0, y: 0 };
  const show = intoLens(lens, probe, angleDeg, spacingMm);
  const tips = probeTips(probe, angleDeg, spacingMm).map(show);
  const lookOf = (i: number) => (i === 0 || i === 3 ? force : sense);

  const leads = terminals.jacks.map((jack, i) => {
    const tip = tips[i]!;
    const start = i === 0 || i === 3 ? { x: jack.x, y: terminals.contactEnd } : jack;
    const bend = centre.y - radius;
    return [start, { x: jack.x, y: Math.max(start.y + 4, bend - 14) }, { x: tip.x, y: centre.y - radius * 0.62 }, { x: tip.x, y: tip.y - lead * 0.5 }];
  });
  const [, second, third] = tips as [Point, Point, Point, Point];
  const spacingY = centre.y + radius * 0.34;

  return (
    <g>
      <clipPath id={clip}>
        <circle cx={centre.x} cy={centre.y} r={radius} />
      </clipPath>
      <g clipPath={`url(#${clip})`}>
        <circle cx={centre.x} cy={centre.y} r={radius} className={own.beyond} />
        <Film outline={position === null ? null : outline} show={show} lens={lens} scale={radius} />
        {lines.map((line, i) => (
          <path key={i} d={polyline(line.map(show))} strokeWidth={1.25} className={styles.line} />
        ))}
      </g>
      <circle cx={centre.x} cy={centre.y} r={radius} className={own.lensRim} />
      {leads.map((points, i) => {
        const look = lookOf(i);
        if (look === null) return null;
        const outer = i === 0 || i === 3;
        return <Conductor key={i} points={outer ? points : belowBlock(points, terminals)} kind={outer ? "force" : "sense"} look={look} width={lead} />;
      })}
      {isLive(force) ? (
        <>
          <CurrentArrow points={leads[0]!.slice(-2)} at={0.45} size={lead * 0.95} reverse={false} hazard={force === "hazard"} />
          <CurrentArrow points={leads[3]!.slice(-2)} at={0.45} size={lead * 0.95} reverse hazard={force === "hazard"} />
        </>
      ) : null}
      {tips.map((tip, i) => (
        <Tip key={i} at={tip} size={lead * 0.72} force={i === 0 || i === 3} live={isLive(lookOf(i))} off={tipsOff.includes(i + 1)} />
      ))}
      <path d={`M${num(second.x)} ${num(centre.y + lead)}V${num(spacingY + 4)}M${num(third.x)} ${num(centre.y + lead)}V${num(spacingY + 4)}M${num(second.x)} ${num(spacingY)}H${num(third.x)}`} strokeWidth={1.5} className={styles.dimensionInk} />
      <text x={centre.x} y={spacingY + text * 1.1} textAnchor="middle" fontSize={text * 0.93} className={own.onFilm}>
        {num(spacingMm, 3)} mm
      </text>
      <Terminals block={terminals} text={text} reported={terminalsReported} force={force} sense={sense} />
    </g>
  );
}

/** The film under the magnifier, as far as it goes. */
function Film({ outline, show, lens, scale }: { outline: Outline | null; show: (p: Point) => Point; lens: { centre: Point }; scale: number }) {
  if (outline?.shape === "circle") {
    const middle = show({ x: 0, y: 0 });
    const rim = show({ x: outline.diameterMm / 2, y: 0 });
    return <circle cx={middle.x} cy={middle.y} r={Math.hypot(rim.x - middle.x, rim.y - middle.y)} className={styles.film} />;
  }
  if (outline?.shape === "rectangle") {
    const [x, y] = [outline.lengthMm / 2, outline.widthMm / 2];
    const corners = [{ x: -x, y: -y }, { x, y: -y }, { x, y }, { x: -x, y }].map(show);
    return <path d={`${polyline(corners)}Z`} className={styles.film} />;
  }
  return <circle cx={lens.centre.x} cy={lens.centre.y} r={scale + 2} className={styles.film} />;
}

function Tip({ at, size, force, live, off }: { at: Point; size: number; force: boolean; live: boolean; off: boolean }) {
  return (
    <>
      <circle cx={at.x} cy={at.y} r={size} className={classes(own.tip, live && (force ? own.tipForce : own.tipSense), off && own.tipOff)} />
      {off ? <path d={`M${at.x - size * 1.5} ${at.y - size * 1.5}l${size * 3} ${size * 3}M${at.x + size * 1.5} ${at.y - size * 1.5}l${-size * 3} ${size * 3}`} strokeWidth={2.5} className={styles.unknown} /> : null}
    </>
  );
}
