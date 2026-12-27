// How a measured number is written on the display.
//
// The uncertainty is given to two significant figures and the value to the
// same place. The digits the uncertainty reaches are set apart, not dropped:
// 102.408 ± 0.061 is "102.4", which can be trusted, and "08", which cannot.
// Without an uncertainty nothing says which digits to trust, so none are set
// apart.

import { prefixFor as prefixOf, toSignificant } from "./format.ts";

export interface Reading {
  /** In base units; null when there is no reading. */
  value: number | null;
  /** One standard uncertainty, in base units. */
  u?: number | null | undefined;
  /** The value is only a bound: something was at its limit. */
  bound?: "≥" | "≤" | undefined;
}

interface Readout {
  bound: string;
  /** The digits above the uncertainty, with the sign. */
  sure: string;
  /** The digits it reaches. */
  doubtful: string;
  uncertainty: string | null;
  unit: string;
  /** All of it in one string, to be read out and to be copied. */
  text: string;
}

/** What a 2400 returns for "no number": over range, or not measured. */
const OVERFLOW = 9.9e37;

/** The figures a 2400 sends of a reading. No number here has more. */
const DIGITS_SENT = 7;

/** A number without a unit, such as a gauge factor, takes no prefix: 0.5 is
 *  not "500 m". */
const prefixFor = (value: number, unit: string) => (unit === "" ? { scale: 1, prefix: "" } : prefixOf(value, unit));

export function readout({ value, u, bound }: Reading, unit = "", digits = 5): Readout {
  if (value === null || Number.isNaN(value)) return words("–", unit, "no reading");
  if (Math.abs(value) >= OVERFLOW) return words("Over range", "", "over range");
  if (bound !== undefined) {
    const { number, unit: shown } = plain(value, unit, Math.min(digits, 3));
    return { bound, sure: number, doubtful: "", uncertainty: null, unit: shown, text: join(`${bound} ${number}`, shown) };
  }
  const doubt = typeof u === "number" && Number.isFinite(u) ? u : 0;
  const largest = Math.max(Math.abs(value), doubt);
  const { scale, prefix } = prefixFor(largest, unit);
  // The power of ten of the uncertainty's first figure, once rounded to two:
  // 0.0996 is 0.10, whose first figure is in the tenths.
  const first = powerOf(doubt / scale, 1);
  const decimals = Math.max(0, Math.min(1 - first, DIGITS_SENT - 1 - powerOf(largest / scale, DIGITS_SENT - 1)));
  const uncertainty = (doubt / scale).toFixed(decimals);
  // None, or less than the last digit sent: what rounding left over.
  if (!(Number(uncertainty) > 0)) {
    const { number, unit: shown } = plain(value, unit, digits);
    return { bound: "", sure: number, doubtful: "", uncertainty: null, unit: shown, text: join(number, shown) };
  }
  const number = minus((value / scale).toFixed(decimals));
  const cut = Math.max(signLength(number), positionOf(first, number));
  return {
    bound: "",
    sure: number.slice(0, cut),
    doubtful: number.slice(cut),
    uncertainty,
    unit: prefix + unit,
    text: join(`${number} ± ${uncertainty}`, prefix + unit),
  };
}

/** The power of ten of a number's first figure, once rounded to so many
 *  decimals of it. */
const powerOf = (x: number, decimals: number): number => Number(x.toExponential(decimals).split("e")[1]);

/** Where in `number` the digit of a power of ten stands. */
function positionOf(power: number, number: string): number {
  const point = number.includes(".") ? number.indexOf(".") : number.length;
  return power >= 0 ? point - 1 - power : point - power;
}

function plain(value: number, unit: string, digits: number): { number: string; unit: string } {
  const { scale, prefix } = prefixFor(value, unit);
  return { number: minus(toSignificant(value / scale, digits)), unit: prefix + unit };
}

function words(sure: string, unit: string, text: string): Readout {
  return { bound: "", sure, doubtful: "", uncertainty: null, unit, text };
}

const minus = (number: string): string => number.replace("-", "−");
const signLength = (number: string): number => (number.startsWith("−") ? 1 : 0);
const join = (number: string, unit: string): string => (unit ? `${number} ${unit}` : number);
