// Axes: the range the data asks for, where the ticks go, what they say, and
// the step from a value to a pixel. Pure; the figure (figure.ts) draws them.

import { axisLabels, engineering, prefixFor } from "../format.ts";

export interface Range {
  min: number;
  max: number;
}

export interface Scale extends Range {
  /** Logarithmic, of the magnitude: a log axis has no sign, so the axis
   *  title says |I| when any value on it is negative. */
  log: boolean;
}

export interface RangeOptions {
  log?: boolean;
  /** Keep zero on the axis. Has no meaning on a log axis. */
  zero?: boolean;
}

/** Room left beyond the data at each end, as a fraction of its span. */
const PADDING = 0.05;

/** A span below this fraction of the value is under the last digit the
 *  instrument gives; zooming further would draw rounding as if it were data. */
const SMALLEST_SPAN = 1e-6;

/** The axis for data between `lo` and `hi`: the data fills it, with a little
 *  room, and the ends rest on round numbers so that a live axis stays still
 *  until the data leaves it. With no data at all (null) it is 0 to 1. */
export function autoRange(data: Range | null, { log = false, zero = false }: RangeOptions = {}): Scale {
  if (data === null) return log ? { min: 1, max: 10, log } : { min: 0, max: 1, log };
  let { min: lo, max: hi } = data;
  if (log) {
    const pad = Math.max(PADDING * Math.log10(hi / lo), 0.05);
    return { min: lo / 10 ** pad, max: hi * 10 ** pad, log };
  }
  if (zero) {
    lo = Math.min(0, lo);
    hi = Math.max(0, hi);
  }
  const size = Math.max(Math.abs(lo), Math.abs(hi));
  // A flat trace gets one per cent either side; zero, one unit.
  if (hi === lo) return size === 0 ? { min: -1, max: 1, log } : { min: lo - size / 100, max: hi + size / 100, log };
  const spare = Math.max(0, SMALLEST_SPAN * size - (hi - lo)) / 2;
  const pad = PADDING * (hi - lo) + spare;
  // Zero, when asked for, is the end of the axis, not a line near its end.
  const low = zero && lo === 0 ? 0 : lo - pad;
  const high = zero && hi === 0 ? 0 : hi + pad;
  const rest = niceStep(high - low, 20);
  return { min: Math.floor(low / rest) * rest, max: Math.ceil(high / rest) * rest, log };
}

/** 1, 2 or 5 times a power of ten. */
function niceStep(span: number, target: number): number {
  const raw = (span / target) * (1 - 1e-9); // 0.4000…01 / 2 is still 0.2
  const decade = 10 ** Math.floor(Math.log10(raw));
  return ([1, 2, 5, 10].find((m) => m * decade >= raw) ?? 10) * decade;
}

function multiples(step: number, { min, max }: Range): number[] {
  const at: number[] = [];
  // toPrecision: 3 * 0.1 is 0.30000000000000004.
  for (let k = Math.ceil(min / step - 1e-9); k * step <= max + step * 1e-9; k++) at.push(Number((k * step).toPrecision(12)));
  return at;
}

/** Where a value falls between pixels `from` and `to`. NaN for one the
 *  scale has no place for: a gap, or zero on a log axis. */
export function project(value: number, scale: Scale, from: number, to: number): number {
  if (!scale.log) return from + ((value - scale.min) / (scale.max - scale.min)) * (to - from);
  const magnitude = Math.abs(value);
  if (!(magnitude > 0)) return NaN;
  return from + (Math.log(magnitude / scale.min) / Math.log(scale.max / scale.min)) * (to - from);
}

/** The value at a pixel: the inverse of `project`. */
export function unproject(pixel: number, scale: Scale, from: number, to: number): number {
  const fraction = (pixel - from) / (to - from);
  return scale.log ? scale.min * (scale.max / scale.min) ** fraction : scale.min + fraction * (scale.max - scale.min);
}

export interface Ticks {
  at: number[];
  labels: string[];
  /** The unit the labels are in, with its SI prefix; "" for none. */
  unit: string;
}

/** Ticks for a quantity: one prefix for the axis, stated once in its title.
 *  A log axis can span many prefixes, so there each tick carries its own.
 *  `whole` is for counts, which have no tick at one and a half. */
export function quantityTicks(scale: Scale, unit: string, target: number, whole = false): Ticks {
  if (scale.log) {
    const at = logTicks(scale, target);
    return { at, labels: at.map((v) => shortEngineering(v, unit)), unit };
  }
  let at: number[] = [];
  // One tick gives no idea of the scale: finer until there are two.
  for (let n = target; at.length < 2 && n < target + 8; n++) at = multiples(niceStep(scale.max - scale.min, n), scale);
  if (whole) at = at.filter(Number.isInteger);
  const largest = at.reduce((m, v) => Math.max(m, Math.abs(v)), 0);
  return { at, labels: axisLabels(at, unit).map((label) => label.split(" ")[0]!), unit: prefixFor(largest || 1, unit).prefix + unit };
}

function shortEngineering(value: number, unit: string): string {
  const { mantissa, unit: prefixed } = engineering(value, unit, 6);
  const suffix = prefixed.slice(0, prefixed.length - unit.length);
  return `${Number(mantissa)}${suffix ? ` ${suffix}` : ""}`;
}

/** Whole decades, with 2 and 5 between them when there is room. Less than a
 *  decade has no such ticks and gets round numbers instead. */
function logTicks({ min, max }: Range, target: number): number[] {
  const decades = Math.log10(max / min);
  if (decades < 1) return multiples(niceStep(max - min, target), { min, max });
  const every = Math.max(1, Math.ceil(decades / target));
  const steps = decades * 3 <= target ? [1, 2, 5] : [1];
  const at: number[] = [];
  for (let k = Math.floor(Math.log10(min) / every) * every; k <= Math.log10(max); k += every) {
    for (const m of steps) {
      const tick = Number(`${m}e${k}`);
      if (tick >= min * (1 - 1e-9) && tick <= max * (1 + 1e-9)) at.push(tick);
    }
  }
  return at;
}

const MINUTE = 60;
const HOUR = 3600;
const DAY = 86400;
const CLOCK_STEPS = [1, 2, 5, 10, 15, 30, MINUTE, 120, 300, 600, 900, 1800, HOUR, 2 * HOUR, 3 * HOUR, 6 * HOUR, 12 * HOUR, DAY];

/** Ticks for elapsed time, at the steps a clock has, and the format they are
 *  written in: seconds, min:s or h:min, whichever the range calls for. */
export function timeTicks({ min, max }: Range, target: number): Ticks {
  const raw = ((max - min) / target) * (1 - 1e-9);
  const step = raw < 1 || raw > DAY ? niceStep(max - min, target) : CLOCK_STEPS.find((s) => s >= raw)!;
  const at = multiples(step, { min, max });
  const decimals = step < 1 ? Math.ceil(-Math.log10(step) - 1e-9) : 0;
  const pad = (n: number) => String(n).padStart(2, "0");
  const seconds = (t: number) => (t % MINUTE).toFixed(decimals).padStart(decimals ? 3 + decimals : 2, "0");
  if (max < MINUTE) return { at, labels: at.map((t) => t.toFixed(decimals)), unit: "s" };
  if (max < HOUR) return { at, labels: at.map((t) => `${Math.floor(t / MINUTE)}:${seconds(t)}`), unit: "min:s" };
  if (step >= HOUR) return { at, labels: at.map((t) => String(Math.round(t / HOUR))), unit: "h" };
  const hours = (t: number) => `${Math.floor(t / HOUR)}:${pad(Math.floor((t % HOUR) / MINUTE))}`;
  if (step >= MINUTE) return { at, labels: at.map(hours), unit: "h:min" };
  return { at, labels: at.map((t) => `${hours(t)}:${seconds(t)}`), unit: "h:min:s" };
}

/** An elapsed time in full, for the sample under the cursor. */
export function clockTime(elapsedS: number): string {
  // To the digits shown, first: 59.996 s is a minute, not 60.00 s.
  const t = Math.round(elapsedS * 100) / 100;
  if (t < MINUTE) return `${t.toFixed(2)} s`;
  const seconds = (t % MINUTE).toFixed(2).padStart(5, "0");
  const minutes = Math.floor(t / MINUTE);
  if (t < HOUR) return `${minutes}:${seconds}`;
  return `${Math.floor(t / HOUR)}:${String(minutes % 60).padStart(2, "0")}:${seconds}`;
}
