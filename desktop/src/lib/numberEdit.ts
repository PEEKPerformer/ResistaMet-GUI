// What a numeric field shows and what a number typed into it means.
//
// One rule: a bare number is in the unit beside it. A field that reads
// "1.000 mA" is edited as "1" with "mA" still beside it, and 2 typed there is
// 2 mA. The unit stays put for as long as the operator's number is on show:
// 0.5 V typed is "0.5 V", not "500 mV", or a 2 typed next would be 2 mV. Text
// that names a unit ("2 A", "500 nm") means what it says.
//
// Text that cannot be read, or a number out of bounds, is refused: it stays
// on show with the reason, and the value in force does not move.
//
// Pure: NumberField.tsx holds one Edit and calls these.

import { outOfBounds, parseEngineering, typedSuffix } from "./engineeringParse.ts";
import { prefixFor, toSignificant } from "./format.ts";

export interface NumberField {
  unit?: string | undefined;
  min?: number | undefined;
  max?: number | undefined;
  /** An empty field means "no value". */
  nullable?: boolean | undefined;
  /** A count: whole numbers, shown as they are. */
  integer?: boolean | undefined;
  /** Significant figures at rest. */
  digits?: number | undefined;
  /** A value of the magnitude this field usually has. Zero has no magnitude
   *  of its own to pick a prefix by, and takes this one's. */
  zeroLike?: number | null | undefined;
  /** While there is no number whose unit would stand beside it, one of these
   *  has to be typed with it: a thickness of 150 is a film's or a wafer's. */
  ask?: readonly string[] | undefined;
}

export interface Edit {
  /** What the input holds. */
  text: string;
  /** What stands beside it; empty when the text names its own unit. */
  unit: string;
  /** Why the text was refused; null when it was not. */
  refused: string | null;
  /** The unit a bare number is in, fixed while there is operator's text. */
  readonly counted: Counted;
  /** No unit stands beside it: one has to be typed. */
  readonly asks: boolean;
  /** The cursor is in the field. */
  readonly open: boolean;
  /** The text the visit began with, to tell an edit from a look. */
  readonly pristine: string;
  /** The value it shows; a number that is typed is its own until it leaves. */
  readonly value: number | null;
}

interface Counted {
  /** The field's unit without a prefix. */
  base: string;
  prefix: string;
}

const EXPONENT: Record<string, number> = { T: 12, G: 9, M: 6, k: 3, "": 0, m: -3, "µ": -6, n: -9, p: -12, f: -15 };

/** Whether the field's unit is shown with SI prefixes. A bare quantity is
 *  not: 0.1 power-line cycles is not "100 m". */
function takesPrefix(field: NumberField): boolean {
  return field.unit !== undefined && !field.integer && prefixFor(1e3, field.unit).prefix !== "";
}

function countedIn(value: number | null, field: NumberField, before?: Counted): Counted {
  const base = field.unit ?? "";
  if (!takesPrefix(field)) return { base, prefix: "" };
  if (value) return { base, prefix: prefixFor(value, base).prefix };
  if (before !== undefined && before.base === base && before.prefix !== "") return before;
  return { base, prefix: field.zeroLike ? prefixFor(field.zeroLike, base).prefix : "" };
}

/** `value` as plain decimal digits in units of 10^`exponent`, to ten figures.
 *  Moves the decimal point instead of dividing: 1e-4 A is "100" µA, not
 *  99.99999999999999. */
function plain(value: number, exponent: number): string {
  if (value === 0) return "0";
  const [mantissa = "0", power = "0"] = Math.abs(value).toExponential(9).split("e");
  const digits = mantissa.replace(".", "");
  const point = 1 + Number(power) - exponent;
  const whole = point > 0 ? digits.slice(0, point).padEnd(point, "0") : "0";
  const fraction = (point > 0 ? digits.slice(point) : "0".repeat(-point) + digits).replace(/0+$/, "");
  return (value < 0 ? "-" : "") + whole + (fraction ? `.${fraction}` : "");
}

function atRest(value: number, field: NumberField, counted: Counted): string {
  const exponent = EXPONENT[counted.prefix] ?? 0;
  if (value === 0 || field.integer) return plain(value, exponent);
  const text = toSignificant(value / 10 ** exponent, field.digits ?? 4);
  // Below one it is as it was typed: 0.5 V, 0.0015 V.
  return Math.abs(Number(text)) < 1 ? plain(Number(text) || value / 10 ** exponent, 0) : text;
}

/** A value of this field in words, for a message. */
export function describeValue(value: number | null, field: NumberField, counted = countedIn(value, field)): string {
  if (value === null) return "unset";
  const unit = counted.prefix + counted.base;
  return `${atRest(value, field, counted)}${unit ? ` ${unit}` : ""}`;
}

/** The field showing its value. */
export function idle(value: number | null, field: NumberField, before?: Counted): Edit {
  return shown(value, field, countedIn(value, field, before));
}

function shown(value: number | null, field: NumberField, counted: Counted): Edit {
  const text = value === null ? "" : atRest(value, field, counted);
  const asks = value === null && field.ask !== undefined;
  return { text, unit: asks ? "" : counted.prefix + counted.base, refused: null, counted, asks, open: false, pristine: text, value };
}

/** The cursor enters. Refused text stays, to be corrected, not retyped. */
export function entered(edit: Edit, value: number | null): Edit {
  if (edit.open) return edit;
  if (edit.refused !== null) return { ...edit, open: true, pristine: edit.text };
  const text = value === null ? "" : plain(value, EXPONENT[edit.counted.prefix] ?? 0);
  return { ...edit, text, open: true, pristine: text };
}

export function typed(edit: Edit, text: string): Edit {
  return { ...edit, text, unit: edit.asks || typedSuffix(text) ? "" : edit.counted.prefix + edit.counted.base };
}

/** The value changed, or the field did, from outside. Text the operator is
 *  in the middle of is theirs; anything else follows. */
export function followed(edit: Edit, value: number | null, field: NumberField): Edit {
  if (!edit.open) return cancelled(edit, value, field);
  if (edit.text !== edit.pristine) return edit;
  return entered(cancelled(edit, value, field), value);
}

/** Escape: the edit is dropped. The value it showed goes on being shown in
 *  the same unit, another one in its own. */
export function cancelled(edit: Edit, value: number | null, field: NumberField): Edit {
  const same = value !== null && value !== 0 && value === edit.value && edit.counted.base === (field.unit ?? "");
  return same ? shown(value, field, edit.counted) : idle(value, field, edit.counted);
}

/** The cursor leaves. `commit` is the value to store; undefined when there
 *  is nothing to. */
export function left(edit: Edit, value: number | null, field: NumberField): { edit: Edit; commit?: number | null } {
  if (!edit.open) return { edit };
  // The text offered is the value to ten figures; storing it after a mere
  // look would quietly round the setting.
  if (edit.text === edit.pristine) {
    return { edit: edit.refused !== null ? { ...edit, open: false } : cancelled(edit, value, field) };
  }
  const text = edit.text.trim();
  if (text === "") {
    return field.nullable
      ? { edit: idle(null, field, edit.counted), commit: null }
      : { edit: cancelled(edit, value, field) };
  }
  const reading = read(text, field, edit);
  if (typeof reading === "string") return { edit: { ...edit, open: false, refused: reading } };
  return { edit: shown(reading, field, named(text, field, edit.counted)), commit: reading };
}

/** The unit a number was typed in: its own, or the one beside it. */
function named(text: string, field: NumberField, counted: Counted): Counted {
  const suffix = typedSuffix(text);
  if (!suffix || !takesPrefix(field)) return counted;
  return { ...counted, prefix: suffix === counted.base ? "" : suffix.charAt(0).replace(/[uμ]/, "µ") };
}

/** The number, or why it is refused. */
function read(text: string, field: NumberField, { counted, asks }: Edit): number | string {
  const { base, prefix } = counted;
  const bare = typedSuffix(text) === "";
  if (bare && asks) return `Add the unit: ${field.ask!.map((unit) => `${text} ${unit}`).join(" or ")}`;
  // Written with an exponent, a number is usually meant in the plain unit,
  // and the unit beside it says otherwise. A thousandfold is too much to guess.
  if (bare && prefix !== "" && /e/i.test(text)) return `Add the unit: ${text} ${base} or ${text} ${prefix}${base}`;
  const value = parseEngineering(bare ? `${text} ${prefix}${base}` : text, { unit: base || undefined, prefixes: takesPrefix(field) });
  if (value === null) {
    const pointed = text.replace(",", ".");
    if (parseEngineering(pointed, { unit: base || undefined, prefixes: takesPrefix(field) }) !== null) return `Use a point: ${pointed}`;
    return base ? `Not a number in ${base}` : "Not a number";
  }
  if (field.integer && !Number.isInteger(value)) return "Whole numbers only";
  switch (outOfBounds(value, field.min, field.max)) {
    case "above":
      return `Above ${describeValue(field.max ?? null, field)}`;
    case "below":
      // A form passes "greater than zero" as the smallest step above it.
      if (field.min !== undefined && field.min > 0 && field.min <= Number.EPSILON) return "Must be above 0";
      return `Below ${describeValue(field.min ?? null, field)}`;
    default:
      return value;
  }
}
