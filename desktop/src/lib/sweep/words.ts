// What a finished sweep found, in words: the backend's figures (sweep_result)
// with what they rest on, and, where there is no resistance, why not.

import type { SweepFit, SweepResultPayload } from "../../generated/events.ts";
import type { Fit } from "../../instrument/plane/ivFigure.ts";
import { legName, pointsOf, type Leg } from "../../instrument/plane/ivGeometry.ts";
import type { Ask } from "../../instrument/plane/operating.ts";
import { figure, limitText, setting, sourceText } from "../../instrument/plane/planeWords.ts";
import type { StatProps } from "../../ui/Stat/Stat";
import { flagText, isOwnLimit } from "../reading.ts";
import type { Reading } from "../readout.ts";
import { span } from "./plan.ts";

export interface SweepFinding {
  title: string;
  note: string;
  /** One, or one a leg when the legs give different resistances. */
  readings: { label: string | null; reading: Reading }[];
  stats: StatProps[];
  /** What a reader has to know before using the number, or why there is none. */
  remark: string | null;
  fits: Fit[];
}

/** Below this fraction of the value an uncertainty is rounding, not scatter:
 *  the backend's own threshold (calculations_sweep.ROUNDING). */
const ROUNDING = 1e-9;

const known = (x: number | null | undefined): x is number => typeof x === "number" && Number.isFinite(x);

/** The slope cannot be told from none: zero is within two standard errors.
 *  The backend judges whether two legs agree by the same measure. */
const unresolved = ({ r, u_r }: SweepFit): boolean => known(r) && known(u_r) && 2 * u_r >= Math.abs(r);

const points = (n: number): string => `${n}\u00a0${n === 1 ? "point" : "points"}`;

export function sweepFinding(result: SweepResultPayload, legs: readonly Leg[], ask: Ask | null): SweepFinding {
  const { forward, reverse, pooled, sourced } = result;
  const out = legs[0] ? legName(legs[0]) : "Up";
  const single = pooled ?? (reverse === null ? forward : null);
  const all = [forward, reverse].filter((fit) => fit !== null);
  const total = all.reduce((sum, fit) => sum + fit.n + fit.in_compliance + fit.not_a_number, 0);
  const left = leftOut(legs, all);
  const said = [...statsOf(result, single, all, out, largest(legs, sourced)), ...countsOf(left, total)];
  const stats = [...said.filter(({ minor }) => !minor), ...said.filter(({ minor }) => minor)];

  if (single !== null && known(single.r) && !(sourced === "voltage" && unresolved(single))) {
    return {
      title: single.curved ? "Average resistance" : "Resistance",
      note: `straight line through ${single.n === total ? points(total) : `${single.n} of ${points(total)}`}`,
      readings: [{ label: null, reading: readingOf(single) }],
      stats,
      remark: remarkOn(single, sourced),
      fits: fitsOf([["line", single]], sourced),
    };
  }

  const pair = reverse === null ? [] : ([[out, forward], ["Back", reverse]] as [string, SweepFit][]);
  const usable = pair.filter(([, fit]) => known(fit.r) && !(sourced === "voltage" && unresolved(fit)));
  if (usable.length > 0) {
    return {
      title: "Resistance",
      note: `a straight line for each leg, ${points(total)}`,
      readings: usable.map(([label, fit]) => ({ label, reading: readingOf(fit) })),
      stats,
      remark: usable.length === 2 ? whyApart(result, out) : `The ${(usable[0]![0] === "Back" ? out : "Back").toLowerCase()} leg gives no line.`,
      fits: fitsOf(usable.map(([label, fit]) => [label.toLowerCase(), fit]), sourced),
    };
  }
  return { title: "Resistance", note: points(total), readings: [{ label: null, reading: { value: null } }], stats: countsOf(left, total), remark: whyNone(all, left, total, sourced, ask), fits: [] };
}

/** A run that ended with points and recorded no result: they are still there to
 *  be looked at. */
export function unfinished(legs: readonly Leg[]): SweepFinding {
  const total = legs.reduce((sum, leg) => sum + leg.voltages.length, 0);
  return { title: "Resistance", note: points(total), readings: [{ label: null, reading: { value: null } }], stats: countsOf(leftOut(legs, []), total), remark: "The run recorded no result. The points are as they were measured.", fits: [] };
}

const readingOf = ({ r, u_r }: SweepFit): Reading => ({ value: r, u: known(r) && known(u_r) && u_r > ROUNDING * Math.abs(r) ? u_r : null });

function remarkOn(fit: SweepFit, sourced: "voltage" | "current"): string | null {
  if (fit.n === 2) return "Two points always make a line: nothing says how good this one is.";
  // Before the next one: about a curve, the line's scatter says nothing.
  if (fit.curved) return "The points curve away from the line, so this is the slope over the whole sweep.";
  if (sourced === "current" && unresolved(fit)) return "No more than its scatter: a short, or too little current to tell.";
  return null;
}

function whyApart({ forward, reverse, hysteresis_at, sourced }: SweepResultPayload, out: string): string {
  if (!known(forward.u_r) || !known(reverse?.u_r)) return "Too few points a leg to say whether the two agree.";
  const most = known(hysteresis_at) ? `, most at ${figure(hysteresis_at, sourced === "voltage" ? "V" : "A", 3)}` : "";
  return `${out} and back differ by more than their scatter${most}: there is no single resistance.`;
}

function whyNone(fits: SweepFit[], { atLimit, others, missing }: LeftOut, total: number, sourced: "voltage" | "current", ask: Ask | null): string {
  if (total === 0) return "The sweep returned no points.";
  if (missing === total) return "No point has a reading: past the measurement range.";
  const limit = ask && limitText(ask);
  const at = `the ${limit ? `${limit} ` : ""}limit`;
  // At a current limit the sample lets too much through, at a voltage limit
  // too little.
  const why = sourced === "voltage" ? "a short, or a limit too low for this sample" : "an open lead, or a limit too low for this sample";
  if (atLimit === total) return `Every point is at ${at}: ${why}.`;
  const usable = fits.reduce((sum, fit) => sum + fit.n, 0);
  if (usable < 2 * fits.length) {
    const reasons = [...(atLimit > 0 ? [`${atLimit} at ${at}`] : []), ...[...others].map(([flag, n]) => `${n} flagged ${flagText(flag)}`), ...(missing > 0 ? [`${missing} without a reading`] : [])];
    return `Too few of the ${points(total)} are left for a line: ${reasons.join(", ")}.${others.size === 0 && missing === 0 ? ` ${sentence(why)}.` : ""}`;
  }
  if (fits.some((fit) => fit.curved)) return "The points curve, and no straight line describes them.";
  if (sourced === "voltage") return "The current does not follow the voltage beyond its scatter: an open lead, or too high a resistance for this sweep.";
  return "The points make no line.";
}

function statsOf(result: SweepResultPayload, single: SweepFit | null, all: SweepFit[], out: string, most: number): StatProps[] {
  const { hysteresis_pct, sourced, reverse } = result;
  const stats: StatProps[] = [];
  const bends = single !== null ? [single] : all;
  const pct = Math.max(...bends.map((fit) => fit.nonlinearity_pct ?? NaN));
  if (known(pct)) stats.push({ label: "Non-linearity", value: percent(pct), note: bends.some((fit) => fit.curved) ? "significant" : "not significant" });
  else if (bends.every((fit) => fit.n >= 2 && fit.n < 5)) stats.push({ label: "Non-linearity", value: "\u2013", note: "needs 5 points" });
  if (reverse !== null && known(hysteresis_pct))
    stats.push({ label: `${out} against back`, value: percent(hysteresis_pct) });
  // Only one that is more than its scatter, or than what rounding leaves over.
  if (single !== null && known(single.offset) && known(single.u_offset) && Math.abs(single.offset) > Math.max(2 * single.u_offset, ROUNDING * most))
    stats.push({ label: `${sourced === "voltage" ? "Current" : "Voltage"} at zero`, value: figure(single.offset, sourced === "voltage" ? "A" : "V", 3), note: `\u00b1\u00a0${figure(single.u_offset, sourced === "voltage" ? "A" : "V", 2)}`, minor: true });
  if (single !== null && known(single.r2) && single.n > 2) stats.push({ label: "r\u00b2", value: rSquared(single.r2), minor: true });
  return stats;
}

/** The points that are in no line, by the reason: the flag each carries, or
 *  that it has no reading. */
interface LeftOut {
  atLimit: number;
  /** By flag, those the instrument held or doubted for a reason of its own. */
  others: Map<string, number>;
  missing: number;
}

function leftOut(legs: readonly Leg[], all: readonly SweepFit[]): LeftOut {
  const marked = legs.flatMap((leg) => leg.compliance).filter((flag) => flag !== "OK");
  // The backend's count, of the points that are in the file.
  const flagged = all.length === 0 ? marked.length : all.reduce((sum, fit) => sum + fit.in_compliance, 0);
  const others = new Map<string, number>();
  for (const flag of marked) if (!isOwnLimit(flag)) others.set(flag, (others.get(flag) ?? 0) + 1);
  const apart = [...others.values()].reduce((sum, n) => sum + n, 0);
  // It counts every flagged point together.
  return { atLimit: Math.max(0, flagged - apart), others, missing: all.reduce((sum, fit) => sum + fit.not_a_number, 0) };
}

const sentence = (words: string): string => words.charAt(0).toUpperCase() + words.slice(1);

function countsOf({ atLimit, others, missing }: LeftOut, total: number): StatProps[] {
  const rows: [string, number][] = [["At the limit", atLimit], ...[...others].map(([flag, n]): [string, number] => [sentence(flagText(flag)), n]), ["No reading", missing]];
  return rows.filter(([, n]) => n > 0).map(([label, n]) => ({ label, value: `${n} of ${total}`, note: "left out" }));
}

/** The largest reading of the measured quantity. */
function largest(legs: readonly Leg[], sourced: "voltage" | "current"): number {
  const values = legs.flatMap((leg) => pointsOf(leg)).map((p) => (p === null ? 0 : Math.abs(sourced === "voltage" ? p.i : p.v)));
  return values.reduce((most, value) => Math.max(most, value), 0);
}

/** Two figures, and nothing finer than a thousandth: under it is rounding. */
function percent(value: number): string {
  if (value < 0.001) return "<\u00a00.001\u00a0%";
  return `${value >= 10 ? value.toFixed(0) : Number(value.toPrecision(2))}\u00a0%`;
}

/** As many nines as it has, and the figure after them; never rounded to 1. */
function rSquared(value: number): string {
  const short = 1 - value;
  if (short <= 1e-9) return "1";
  const decimals = Math.min(9, Math.max(2, 1 - Math.floor(Math.log10(short))));
  return (Math.floor(value * 10 ** decimals) / 10 ** decimals).toFixed(decimals);
}

/** The lines to draw. A fit's offset is of the measured quantity: a current
 *  where voltage was sourced, and i = i0 + v / R is v = R i - R i0. */
function fitsOf(fits: [string, SweepFit][], sourced: "voltage" | "current"): Fit[] {
  return fits.flatMap(([name, { r, offset }]) =>
    known(r) && known(offset)
      ? [{ ohms: r, offsetV: sourced === "current" ? offset : -offset * r, label: `${name}, ${figure(r, "\u03a9")}` }]
      : [],
  );
}

/** How a sweep came to its end, for the line under its file. */
export function endWords({ reason, durationS, samples }: { reason: string; durationS: number | null; samples: number | null }): string {
  const after = durationS === null ? "" : ` after ${span(durationS)}`;
  const rows = samples === null ? "" : `${points(samples)}. `;
  if (reason === "completed") return `${rows}Done${after}.`;
  if (reason === "user_stop") return `${rows}Stopped${after}.`;
  return `${rows}Ended${after}: ${reason.replace(/_/g, " ")}.`;
}

type Settings = Readonly<Record<string, unknown>>;

/** The settings of a sweep in one line, for the strip under it. */
export function askedWords(settings: Settings, ask: Ask | null, plan: { points: number; legs: 1 | 2 } | null): string[] {
  return [
    ask && sourceText(ask),
    ask && `limit\u00a0${limitText(ask)}`,
    plan && `${points(plan.points)}${plan.legs === 2 ? " each way" : ""}`,
    settings.sweep_measurement_type === "4-wire" ? "4-wire" : "2-wire",
  ].filter((words) => typeof words === "string");
}

/** The rest of them, for a picture that leaves the app. */
export function timingWords({ sweep_delay: delay, nplc }: Settings): string[] {
  return [typeof delay === "number" && delay > 0 && `${setting(delay, "s")} delay`, typeof nplc === "number" && `${nplc}\u00a0NPLC`].filter((words) => typeof words === "string");
}
