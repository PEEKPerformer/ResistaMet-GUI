// The voltage and current axes of the V-I plane.
//
// A SourceMeter works from microvolts to a kilovolt and from nanoamps to amps,
// in both directions, so each axis is logarithmic away from zero. A logarithm
// never reaches zero, and the output spends much of its life there, so near
// zero the axis is linear: exactly linear out to `linear`, exactly logarithmic
// beyond it, with no kink where they meet.

/** Voltages below this are drawn on the linear part: the resolution of the
 *  200 mV range. */
export const LINEAR_V = 1e-6;

/** Currents below this are drawn on the linear part. On the lowest range the
 *  data sheets allow an offset of 300 pA (2400, 2410) to 700 pA (2420, 2425,
 *  2430, 2440), so a slope read off less than a nanoamp means little. */
export const LINEAR_I = 1e-9;

/** Where the linear part ends. At this height its slope equals the logarithm's. */
const JOIN = 1 / Math.LN10;

/** Distance from zero in decades, with the sign of `value`. */
export function decades(value: number, linear: number): number {
  const x = Math.abs(value) / linear;
  const d = x <= 1 ? x * JOIN : JOIN + Math.log10(x);
  return value < 0 ? -d : d;
}

/** The value drawn at a distance from zero; undoes `decades`. */
export function atDecades(d: number, linear: number): number {
  const a = Math.abs(d);
  const x = a <= JOIN ? a / JOIN : 10 ** (a - JOIN);
  return (d < 0 ? -x : x) * linear;
}

/** The powers of ten in (linear, max], as exponents. */
export function decadeExponents(linear: number, max: number): number[] {
  const out: number[] = [];
  for (let e = Math.round(Math.log10(linear)) + 1; 10 ** e <= max * (1 + 1e-9); e++) out.push(e);
  return out;
}

/** Round tick values covering [lo, hi], about `count` of them, for a linear axis. */
export function linearTicks(lo: number, hi: number, count: number): number[] {
  const rough = (hi - lo) / Math.max(1, count);
  if (!(rough > 0) || !Number.isFinite(rough)) return [];
  const power = 10 ** Math.floor(Math.log10(rough));
  const digit = rough / power;
  const step = (digit < 1.5 ? 1 : digit < 3.5 ? 2 : digit < 7.5 ? 5 : 10) * power;
  const first = Math.ceil(lo / step - 1e-9);
  const last = Math.floor(hi / step + 1e-9);
  // Multiplying keeps 0.3 from drifting to 0.30000000000000004 step by step,
  // and the "+ 0" turns a -0 into 0.
  return Array.from({ length: last - first + 1 }, (_, k) => (first + k) * step + 0);
}
