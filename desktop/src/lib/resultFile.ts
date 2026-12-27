// A data file as plots take it, for any file either app has written: its time
// axis, the quantities in it, the legs of a sweep. What the run was and what
// it came out at are the backend's to say (generated/results.ts).
//
// Three generations: `elapsed_s,R_ohm` with a `#` header (since May 2026),
// the same names with no header (December 2025 on), and before that friendly
// names, `Elapsed Time (s),Resistance (Ohms)`, after a Unix timestamp.

import { sweepPreview, type ParsedCsv } from "./csv.ts";
import type { XYCurve } from "./plot/curvePlot.ts";
import type { DataColor } from "./plot/figure.ts";
import type { TimeData, TimeTrace } from "./plot/timePlot.ts";
import { plottable, sampleFlag } from "./reading.ts";

/** Units of columns in files that do not state them. */
const UNITS: Record<string, string> = {
  R_ohm: "Ω", R_calc: "Ω", V_over_I: "Ω", V_meas: "V", V_set: "V", V: "V", I_meas: "A", I_set: "A", I: "A",
  Rs_ohm_sq: "Ω/sq", rho_ohm_cm: "Ω·cm", sigma_S_cm: "S/cm",
};

const SPELLINGS: Record<string, string> = { "Ω/□": "Ω/sq", Ohms: "Ω", "Ohms/sq": "Ω/sq", "Ohm*cm": "Ω·cm" };

export function columnUnit(parsed: ParsedCsv, column: string): string {
  const stated = parsed.metadata.units?.split(",")[parsed.columns.indexOf(column)];
  const inName = /\(([^)]+)\)\s*$/.exec(column)?.[1];
  const unit = (stated || UNITS[column] || inName) ?? "";
  return SPELLINGS[unit] ?? unit;
}

const isClock = (column: string) => /^(elapsed_s|timestamp|elapsed time)/i.test(column);

/** Seconds since the run began, or null for a file with no clock in it. A
 *  file with only a timestamp counts from its first row. */
export function elapsedSeconds(parsed: ParsedCsv): number[] | null {
  const column = (pattern: RegExp) => parsed.columns.find((name) => pattern.test(name) && name in parsed.data);
  const elapsed = column(/^elapsed/i);
  if (elapsed) return parsed.data[elapsed]!;
  const stamps = parsed.data[column(/^timestamp/i) ?? ""];
  return stamps ? stamps.map((t) => t - stamps[0]!) : null;
}

/** The columns there is something to plot of, in the file's order. */
export function quantityColumns(parsed: ParsedCsv): string[] {
  return parsed.columns.filter((name) => name in parsed.data && !isClock(name));
}

/** What the run was for, first; then what it was measured with. */
const SHEET = ["Rs_ohm_sq", "Sheet Rs (Ohms/sq)"];
const RESISTANCE = ["R_ohm", "R_calc", "Resistance (Ohms)", "V_over_I", "V/I (Ohms)"];
const VOLTAGE = ["V_meas", "V_set", "V", "Voltage (V)"];
const CURRENT = ["I_meas", "I_set", "I", "Current (A)"];

const COLOR_BY_UNIT: Record<string, DataColor> = { Ω: "r", V: "v", A: "i", "Ω/sq": "derived", "Ω·cm": "derived", "S/cm": "derived" };

/** As the run's own screen names them; a column picked by name keeps it. */
const SYMBOL: Record<string, string> = { Ω: "R", V: "V", A: "I", "Ω/sq": "Rs" };

/** The strips a file opens on: its sheet resistance or resistance, then
 *  voltage and current. A file with none of them opens on its first column. */
export function openingTraces(parsed: ParsedCsv): TimeTrace[] {
  const present = (names: string[]) => names.find((name) => name in parsed.data && parsed.data[name]!.some((v) => !Number.isNaN(plottable(v))));
  const main = present(SHEET) ?? present(RESISTANCE);
  const chosen = [main, present(VOLTAGE), present(CURRENT)].filter((name) => name !== undefined);
  if (chosen.length === 0) return quantityColumns(parsed).slice(0, 1).map((name) => columnTrace(parsed, name));
  return chosen.map((name) => {
    const trace = columnTrace(parsed, name);
    return { ...trace, label: SYMBOL[trace.unit] ?? trace.label, weight: name === main ? 2 : 1 };
  });
}

export function columnTrace(parsed: ParsedCsv, column: string): TimeTrace {
  const unit = columnUnit(parsed, column);
  return { key: column, label: column.replace(/\s*\([^)]*\)\s*$/, ""), unit, color: COLOR_BY_UNIT[unit] ?? "aux" };
}

function textColumn(parsed: ParsedCsv, pattern: RegExp): string[] {
  return parsed.text[parsed.columns.find((name) => pattern.test(name)) ?? ""] ?? [];
}

/** Worked out by the run from V and I. In compliance that is a number about
 *  the limit, not the sample, and a trace cannot say so: it breaks there, as
 *  the live plot does. `R_ohm` is the instrument's own reading and stays. */
function isComputed(parsed: ParsedCsv, column: string): boolean {
  if (column === "Resistance (Ohms)") return "Voltage (V)" in parsed.data;
  return column !== "R_ohm" && ["r", "derived"].includes(COLOR_BY_UNIT[columnUnit(parsed, column)] ?? "");
}

/** The run as a time plot takes it, or null for a file with no clock. */
export function fileTimeData(parsed: ParsedCsv): TimeData | null {
  const t = elapsedSeconds(parsed);
  if (t === null) return null;
  const compliance = textColumn(parsed, /^compliance/i);
  const events = textColumn(parsed, /^event$/i);
  const measured = ["R_ohm", ...VOLTAGE, ...CURRENT].filter((name) => name in parsed.data);
  const flags = t.map((_, i) => sampleFlag(measured.map((name) => parsed.data[name]![i]), compliance[i] || "OK"));
  const values = Object.fromEntries(
    quantityColumns(parsed).map((name) => {
      const computed = isComputed(parsed, name);
      return [name, parsed.data[name]!.map((v, i) => (computed && flags[i] !== "OK" ? NaN : plottable(v)))];
    }),
  );
  return {
    t,
    values,
    flags,
    marks: t.flatMap((at, i) => (events[i] ? [{ t: at, label: events[i]! }] : [])),
    historyRows: 0,
  };
}

/** A sweep file's legs as curves, or null for any other file. */
export function fileCurves(parsed: ParsedCsv): XYCurve[] | null {
  const sweep = sweepPreview(parsed);
  if (!sweep) return null;
  const compliance = textColumn(parsed, /^compliance$/i);
  return sweep.legs.map((leg, i) => ({
    label: i === 0 ? "Forward" : "Reverse",
    color: i === 0 ? "v" : "i",
    dashed: i > 0,
    x: parsed.data[sweep.x]!.slice(leg.from, leg.to),
    y: parsed.data[sweep.y]!.slice(leg.from, leg.to),
    compliance: compliance.slice(leg.from, leg.to),
  }));
}
