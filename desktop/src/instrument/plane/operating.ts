// What a run asks of the instrument, and what that means for a sample.
//
// A source-measure unit holds one quantity and limits the other, so what a run
// may do to the sample is a box on the V-I plane: the sourced level by the
// limit. Everything here is Ohm's law on that box, for the drawing and the few
// words beside it. Measured results come from the backend.

import { LINEAR_I, LINEAR_V } from "./axis.ts";
import { currentAt, voltageAt, type Envelope } from "./envelope.ts";

type Source = "current" | "voltage";

type Drive =
  /** One level, held. Null: the instrument chooses it (auto-ohms). */
  | { kind: "level"; level: number | null }
  /** The level, then its opposite, for every reading. */
  | { kind: "reversal"; level: number }
  | { kind: "sweep"; start: number; stop: number };

/** What the source is told to do. Volts or amps, by `source`. */
export interface Ask {
  source: Source;
  drive: Drive;
  /** Limit on the other quantity, which holds in both directions. Null: the
   *  instrument chooses it. */
  limit: number | null;
  /** What is set and not used, where the instrument chooses. */
  unused?: { level: number; limit: number };
}

/** A point on the plane. */
export interface Point {
  v: number;
  i: number;
}

/** The 2400 family answers 9.9e37 when a reading overflows. It is a flag, not
 *  a number of volts. */
const OVERFLOW = 9e36;

export function isReading(value: number | null | undefined): value is number {
  return typeof value === "number" && Math.abs(value) < OVERFLOW;
}

/** The lowest and highest sourced value; null while the instrument chooses. */
export function sourceSpan(ask: Ask): [number, number] | null {
  const { drive } = ask;
  switch (drive.kind) {
    case "level":
      return drive.level === null ? null : [drive.level, drive.level];
    case "reversal":
      return [-Math.abs(drive.level), Math.abs(drive.level)];
    case "sweep":
      return [Math.min(drive.start, drive.stop), Math.max(drive.start, drive.stop)];
  }
}

/** The sourced value furthest from zero, with its sign. */
export function peakSource(ask: Ask): number | null {
  const span = sourceSpan(ask);
  if (span === null) return null;
  return Math.abs(span[1]) >= Math.abs(span[0]) ? span[1] : span[0];
}

/** Which samples can be read at the peak source value before the limit steps
 *  in: up to `ohms` when current is sourced, down to `ohms` when voltage is.
 *  Null when the source or the limit is zero or not known: no reading then
 *  gives a resistance. */
export function readableRange(ask: Ask): { side: "up to" | "down to"; ohms: number } | null {
  const level = Math.abs(peakSource(ask) ?? 0);
  const limit = Math.abs(ask.limit ?? 0);
  if (level === 0 || limit === 0) return null;
  return ask.source === "current" ? { side: "up to", ohms: limit / level } : { side: "down to", ohms: level / limit };
}

/** Where a sample of `ohms` would sit at the peak source value. Null when it
 *  would not leave zero, or when nobody can say. */
export function operatingPoint(ask: Ask, ohms: number): (Point & { atLimit: boolean }) | null {
  const level = peakSource(ask);
  if (!level || !ask.limit || !(ohms > 0) || !Number.isFinite(ohms)) return null;
  const limit = Math.abs(ask.limit);
  const sign = level < 0 ? -1 : 1;
  if (ask.source === "current") {
    return Math.abs(level) * ohms < limit
      ? { v: level * ohms, i: level, atLimit: false }
      : { v: sign * limit, i: (sign * limit) / ohms, atLimit: true };
  }
  return Math.abs(level) / ohms < limit
    ? { v: level, i: level / ohms, atLimit: false }
    : { v: sign * limit * ohms, i: sign * limit, atLimit: true };
}

/** How many times the last run's source this one asks for, once that is a
 *  hundred or more: the slip of a prefix, not a choice. */
export function sourceJump(ask: Ask, last: Ask): number | null {
  const now = Math.abs(peakSource(ask) ?? 0);
  const before = Math.abs(peakSource(last) ?? 0);
  if (ask.source !== last.source || before === 0) return null;
  // 0.1 / 0.001 is 99.99999999999999 to a computer.
  return now / before >= 100 * (1 - 1e-9) ? now / before : null;
}

/** The part of the ask the model cannot give, or null when it can give it all.
 *  `most` is what it can do instead: of the sourced quantity when that alone
 *  is too much, otherwise of the limited one at the asked level. */
export function beyondModel(ask: Ask, envelope: Envelope): { part: "source" | "limit"; most: number } | null {
  const level = Math.abs(peakSource(ask) ?? 0);
  const [maxSource, limitAt] =
    ask.source === "current" ? ([envelope.maxI, voltageAt] as const) : ([envelope.maxV, currentAt] as const);
  if (level > maxSource * (1 + 1e-9)) return { part: "source", most: maxSource };
  const most = limitAt(envelope, level);
  return Math.abs(ask.limit ?? 0) > most * (1 + 1e-9) ? { part: "limit", most } : null;
}

/** Every reading is a pair, at the level and at its opposite. */
export const isReversal = (ask: Ask | null): boolean => ask?.drive.kind === "reversal";

/** The largest voltage the run may put on the leads: an open lead takes a
 *  current source to its limit. Null when the instrument chooses it. */
export function reachableVolts(ask: Ask): number | null {
  const volts = ask.source === "voltage" ? peakSource(ask) : ask.limit;
  return volts === null ? null : Math.abs(volts);
}

/** One reading as the backend reported it. */
export interface Reading extends Point {
  /** The resistance the backend gives for it, for the scale's label. */
  ohms?: number | null | undefined;
  /** The instrument's uncertainty on each, where the backend sends it. */
  uV?: number | null | undefined;
  uI?: number | null | undefined;
  /** The source was at its limit, by the instrument's own status. */
  atLimit: boolean;
  /** `v` is the voltage that was set, and a limit keeps the output under it. */
  below?: boolean | undefined;
}

type LineVerdict =
  "drawn" | "at limit" | "current too small" | "voltage too small" | "signs differ" | "no reading";

/** Whether a load line may be drawn through a reading, or why not. V / I
 *  means nothing when either is no larger than its uncertainty; where that is
 *  not known, the linear part of the axis stands in for it. */
export function loadLineVerdict(reading: Reading): LineVerdict {
  const { v, i } = reading;
  if (!isReading(v) || !isReading(i)) return "no reading";
  if (reading.atLimit) return "at limit";
  if (Math.abs(i) <= (isReading(reading.uI) ? reading.uI : LINEAR_I)) return "current too small";
  if (Math.abs(v) <= (isReading(reading.uV) ? reading.uV : LINEAR_V)) return "voltage too small";
  return Math.sign(v) === Math.sign(i) ? "drawn" : "signs differ";
}
