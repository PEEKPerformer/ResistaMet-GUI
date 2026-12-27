// What a data file says, for any file either app has written: the run it is
// from, its time axis, the quantities in it and the result it ends on.
//
// Three generations: `elapsed_s,R_ohm` with a `#` header (since May 2026),
// the same names with no header (December 2025 on), and before that friendly
// names, `Elapsed Time (s),Resistance (Ohms)`, after a Unix timestamp.

import type { VdpResultPayload } from "../generated/events";
import type { Mode } from "../generated/settings";
import { sweepPreview, type ParsedCsv } from "./csv.ts";
import { formatEngineering, formatWithUncertainty } from "./format.ts";
import type { XYCurve } from "./plot/curvePlot.ts";
import type { DataColor } from "./plot/figure.ts";
import type { TimeData, TimeTrace } from "./plot/timePlot.ts";
import { plottable, sampleFlag } from "./reading.ts";
import { fitSweep, type Sourced } from "./sweepFit.ts";
import { vdpVerdict } from "./vdpVerdict.ts";

export interface FileOrigin {
  sample: string | null;
  operator: string | null;
  startedAt: Date | null;
  mode: Mode | null;
}

/** A run's file name, `<unix time>_<sample>_<tag>_<source>`, and the mode
 *  behind each tag. Van der Pauw files have always had a header. */
const NAMED = /^(\d{9,11})_(.+)_(R|VSRC|ISRC|4PP|DATA)_/;
const TAGS: Record<string, Mode> = { R: "resistance", VSRC: "source_v", ISRC: "source_i", "4PP": "four_point", DATA: "sweep" };

/** The header says; for a file without one the name does. */
export function fileOrigin(parsed: ParsedCsv, name: string): FileOrigin {
  const m = parsed.metadata;
  const [, stamp, sample, tag] = NAMED.exec(name) ?? [];
  const started = m.started_at ?? m["Start Time (Human Readable)"];
  const at = started ? new Date(started) : stamp ? new Date(Number(stamp) * 1000) : null;
  return {
    sample: m.sample ?? m["Sample Name"] ?? sample ?? null,
    operator: m.user ?? m.User ?? null,
    startedAt: at && !Number.isNaN(at.getTime()) ? at : null,
    mode: (m.mode as Mode | undefined) ?? TAGS[tag ?? ""] ?? null,
  };
}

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

/** The strips a file opens on: its sheet resistance or resistance, then
 *  voltage and current. A file with none of them opens on its first column. */
export function openingTraces(parsed: ParsedCsv): TimeTrace[] {
  const present = (names: string[]) => names.find((name) => name in parsed.data && parsed.data[name]!.some((v) => !Number.isNaN(plottable(v))));
  const main = present(SHEET) ?? present(RESISTANCE);
  const chosen = [main, present(VOLTAGE), present(CURRENT)].filter((name) => name !== undefined);
  if (chosen.length === 0) return quantityColumns(parsed).slice(0, 1).map((name) => columnTrace(parsed, name));
  return chosen.map((name) => ({ ...columnTrace(parsed, name), weight: name === main ? 2 : 1 }));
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

export interface ResultLine {
  label: string;
  value: string;
}

export interface FileResult {
  lines: ResultLine[];
  /** A check the result passed or failed, in the words the run view uses. */
  verdict?: { tone: "ok" | "danger"; label: string; detail: string };
}

/** The end block's numbers. The writers differ in how they spell nothing. */
function numberAt(parsed: ParsedCsv, key: string): number {
  const text = parsed.footer[key];
  return text === undefined || text === "" ? NaN : Number(text);
}

/** The result the run ended on, or null for a file that has none. */
export function fileResult(parsed: ParsedCsv): FileResult | null {
  if ("vdp_result.sheet_resistance" in parsed.footer) return vdpResult(parsed);
  if ("spot_stats.rs.mean" in parsed.footer) return spotResult(parsed);
  const curves = fileCurves(parsed);
  return curves ? sweepResult(parsed, curves) : null;
}

function vdpResult(parsed: ParsedCsv): FileResult {
  const at = (key: string) => numberAt(parsed, `vdp_result.${key}`);
  const verdict = vdpVerdict({
    valid: parsed.footer["vdp_result.valid"] !== "false",
    invalid_reason: parsed.footer["vdp_result.invalid_reason"] ?? "",
    homogeneous: parsed.footer["vdp_result.homogeneous"] === "true",
    asymmetry_pct: at("asymmetry_pct"),
  } satisfies Partial<VdpResultPayload>);
  const lines = [{ label: "Sheet resistance", value: formatWithUncertainty(at("sheet_resistance"), at("sheet_resistance_uncertainty"), "Ω/sq") }];
  if (at("thickness_cm") > 0) lines.push({ label: "Resistivity", value: formatWithUncertainty(at("rho_avg"), at("rho_avg_uncertainty"), "Ω·cm") });
  lines.push({ label: "Current", value: formatEngineering(at("current_a"), "A") });
  return { lines, verdict };
}

function spotResult(parsed: ParsedCsv): FileResult {
  const at = (key: string) => numberAt(parsed, `spot_stats.${key}`);
  const quantities = [
    { key: "rs", label: "Sheet resistance", unit: "Ω/sq" },
    { key: "rho", label: "Resistivity", unit: "Ω·cm" },
    { key: "sigma", label: "Conductivity", unit: "S/cm" },
  ];
  const lines = quantities
    .filter(({ key }) => key === "rs" || Number.isFinite(at(`${key}.mean`)))
    .map(({ key, label, unit }) => ({ label, value: formatWithUncertainty(at(`${key}.mean`), at(`${key}.u_total`), unit) }));
  const excluded = at("n_excluded");
  lines.push({ label: "Samples", value: `${at("n")}${excluded > 0 ? `, ${excluded} in compliance left out` : ""}` });
  return { lines };
}

function sweepResult(parsed: ParsedCsv, curves: XYCurve[]): FileResult {
  // Since October 2026 the column names say what was sourced; before that
  // only the header did, and without either it is not known.
  const stated = parsed.metadata["params.source_function"];
  const sourced: Sourced | null = "I_source" in parsed.data ? "current" : stated === "voltage" || stated === "current" ? stated : null;
  const legs = curves.map((c, i) => ({ direction: i === 0 ? ("forward" as const) : ("reverse" as const), voltages: c.x, currents: c.y, compliance: c.compliance ?? [] }));
  const fit = fitSweep(legs, sourced);
  const shown = fit.pooled ? [{ label: "Fit R", fit: fit.pooled }] : fit.legs.map((leg) => ({ label: `Fit R, ${leg.direction}`, fit: leg }));
  return {
    lines: [
      ...shown.map(({ label, fit: line }) => ({ label, value: formatWithUncertainty(line.r, line.u, "Ω") })),
      { label: "Points", value: `${parsed.rows}${shown.some((s) => s.fit.excluded > 0) ? `, ${shown.reduce((n, s) => n + s.fit.excluded, 0)} left out of the fit` : ""}` },
    ],
  };
}

export interface ColumnStats {
  n: number;
  mean: number;
  /** Sample standard deviation; NaN below two samples. */
  sd: number;
  min: number;
  max: number;
  /** Samples left out: flagged, or with no value. */
  excluded: number;
}

/** One quantity over the whole run, from the samples nothing was said about. */
export function columnStats(data: TimeData, column: string): ColumnStats {
  const values = (data.values[column] ?? []).filter((v, i) => data.flags[i] === "OK" && !Number.isNaN(v));
  const n = values.length;
  const mean = values.reduce((sum, v) => sum + v, 0) / n;
  const squares = values.reduce((sum, v) => sum + (v - mean) ** 2, 0);
  let min = Infinity;
  let max = -Infinity;
  for (const v of values) {
    if (v < min) min = v;
    if (v > max) max = v;
  }
  const sd = n > 1 ? Math.sqrt(squares / (n - 1)) : NaN;
  // Equal readings give a mean that is off in its last bit, and an SD of
  // 1e-13 that is nobody's scatter.
  return { n, mean, sd: sd < 1e-12 * Math.abs(mean) ? 0 : sd, min: n ? min : NaN, max: n ? max : NaN, excluded: data.t.length - n };
}
