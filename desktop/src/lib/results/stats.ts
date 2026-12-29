// The figures under an opened run's number, from the backend's summary of its
// file (GET /results/run). The names and the order are the run screens'.

import type { QuantityStats } from "../../generated/events";
import type { RunEntry } from "../../generated/results";
import type { Mode } from "../../generated/settings";
import type { Departure, TestRecord } from "../../generated/tests";
import { figuresOf, grouped, percent, type Figure } from "../continuous/figures.ts";
import { HEADLINE, heldQuantity, readingOf, type TimedMode } from "../continuous/reading.ts";
import { departureWords } from "../namedTest.ts";
import { readout, type Reading } from "../readout.ts";
import { counted, ofSpots, saysK } from "./words.ts";

/** A summary is JSON as deep as the file's blocks; this walks into it. */
export type Json = Readonly<Record<string, unknown>>;

export function within(from: unknown, ...path: string[]): unknown {
  let at = from;
  for (const key of path) at = typeof at === "object" && at !== null ? (at as Json)[key] : undefined;
  return at;
}

export function numberIn(from: unknown, ...path: string[]): number | null {
  const found = within(from, ...path);
  return typeof found === "number" ? found : null;
}

/** A value with its uncertainty, or null where the file has none. */
function measured(label: string, found: unknown, unit: string, value: string[], u: string[]): Figure | null {
  const number = value.map((key) => numberIn(found, key)).find((one) => one !== null) ?? null;
  if (number === null) return null;
  const { sure, doubtful, uncertainty, unit: shown } = readout({ value: number, u: u.map((key) => numberIn(found, key)).find((one) => one !== null) }, unit);
  return { label, value: `${sure}${doubtful} ${shown}`, note: uncertainty === null ? undefined : `± ${uncertainty}` };
}

/** Where the rows of a timed mode have what its screen shows. */
const COLUMNS = { resistance: "R_ohm", voltage: "V_meas", current: "I_meas" };

/** The run's number. One that was at its limit throughout has the bound its own
 *  screen gave, from the last reading in its file. */
export function readingOfRun({ figure, mode }: RunEntry, summary: Json | null): Reading {
  const flags = Object.keys((within(summary, "compliance", "kinds") ?? {}) as Json);
  const all = flags.length > 0 && numberIn(summary, "compliance", "rows") === numberIn(summary, "rows");
  const timed = mode as TimedMode;
  if (figure === null || figure.value !== null || !all || figure.quantity !== HEADLINE[timed] || flags.some((flag) => heldQuantity(timed, flag) === null)) {
    return { value: figure?.value ?? null, u: figure?.u };
  }
  const values = Object.fromEntries(Object.entries(COLUMNS).map(([name, column]) => [name, numberIn(summary, "columns", column, "last")]));
  return readingOf(figure.quantity, timed, { values, compliance: flags[0]! });
}

/** `summary` is null until the file has been read. The figures of a timed run
 *  then keep their places, so that nothing moves when they come. */
export function statsOf(run: RunEntry, summary: Json | null): Figure[] {
  const result = within(summary, "result");
  const found: (Figure | null)[] = [];
  const quantity = { resistance: "R", source_v: "I", source_i: "V", four_point: "Rs" }[run.mode ?? ""];
  if (quantity) {
    const own = within(result, quantity) as Json | undefined;
    if (own === undefined && (summary !== null || run.figure === null)) return [];
    const [, ...spread] = figuresOf(own && ({ ...own, u_inst: own.u_inst_per_reading ?? own.u_total } as unknown as QuantityStats), run.figure?.unit ?? "");
    const counted = numberIn(own, "n") ?? run.figure?.n ?? 0;
    const rows = numberIn(summary, "rows") ?? counted;
    found.push(...spread, { label: "Readings", value: grouped(counted) + (rows > counted ? ` of ${grouped(rows)}` : "") });
    if (run.mode === "source_v" || run.mode === "source_i") found.push(measured("Resistance", within(result, "R"), "Ω", ["mean"], ["u_inst_per_reading"]));
    if (run.mode === "four_point") {
      found.push(measured("Resistivity", within(result, "rho"), "Ω·cm", ["mean"], ["u_total"]), measured("Conductivity", within(result, "sigma"), "S/cm", ["mean"], ["u_total"]));
    }
  }
  if (run.mode === "sweep") {
    const bend = numberIn(result, "nonlinearity", "pct_of_span");
    const back = numberIn(result, "hysteresis", "pct_of_span");
    const offset = within(result, "intercept");
    const unit = String(within(offset, "unit") ?? "");
    found.push(
      bend === null ? null : { label: "Non-linearity", value: percent(bend) },
      back === null ? null : { label: "Up against back", value: percent(back) },
      measured(`${unit === "A" ? "Current" : "Voltage"} at zero`, offset, unit, ["value"], ["standard_error"]),
      { label: "Points", value: grouped(numberIn(result, "n") ?? numberIn(summary, "rows") ?? 0) },
    );
  }
  if (run.mode === "vdp") {
    const asymmetry = numberIn(result, "homogeneity", "asymmetry_pct");
    const limit = numberIn(result, "homogeneity", "threshold_pct");
    found.push(
      asymmetry === null ? null : { label: "A against B", value: percent(asymmetry), note: limit === null ? undefined : `F76 limit ${limit} %` },
      measured("Resistivity", within(result, "rho"), "Ω·cm", ["value"], ["u"]),
    );
  }
  return found.filter((one) => one !== null);
}

/** What the run did otherwise than its test says, from the file's header, in
 *  the words the test's own screen has for it. */
export function departuresIn(mode: Mode, metadata: Json): string[] {
  const found: Record<string, Partial<Departure>> = {};
  for (const [line, value] of Object.entries(metadata)) {
    const [, key, side] = /^test\.departures\.(.+)\.(test|used)$/.exec(line) ?? [];
    if (key && side) found[key] = { ...found[key], [side]: value };
  }
  return departureWords(mode, found as TestRecord["departures"]);
}

/** What the number is of, and what its uncertainty is: "mean of 1 260
 *  readings, ± instrument accuracy, k = 1". */
export function basisOf(run: RunEntry): string {
  const { figure, mode } = run;
  if (figure === null || figure.value === null) return "";
  const mean = figure.n === null || figure.n === 0 ? "" : ofSpots(run) ? `mean of ${counted(figure.n, "spot")}` : mode === "sweep" ? `line through ${counted(figure.n, "point")}` : `mean of ${counted(figure.n, "reading")}`;
  const u = figure.u !== null && figure.u_is ? `± ${figure.u_is}${saysK(figure.u_is) ? "" : ", k = 1"}` : "";
  return [mean, u, figure.worked_out ? "worked out now from the rows: the file records no result" : ""].filter(Boolean).join(", ");
}
