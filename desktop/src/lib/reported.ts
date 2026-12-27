// The list beside a run: what the instrument says it is doing, item by item,
// beside what the run asked of it. Everything the instrument has not said is
// shown as asked, however sure the app is of having sent it.

import type { ReportedItem } from "../frame/Reported/Reported";
import type { AskedState, ReportedState } from "../generated/events";
import type { Mode } from "../generated/settings";
import type { RunFacts } from "../state/runFacts";
import { grouped } from "./continuous/figures.ts";
import { flagText, isOwnLimit } from "./reading.ts";

/** What a mode will ask of the instrument, until the run says what it did ask
 *  (asked_state in resistamet_gui/session/configure.py). */
export function askedState(mode: Mode, settings: Readonly<Record<string, unknown>>): AskedState {
  const wires = (key: string) => (settings[key] === "4-wire" ? "4-wire" : "2-wire");
  const filter = settings.filter_enabled === true;
  switch (mode) {
    case "resistance":
      return { sense: wires("res_measurement_type"), source: "current", measure: "resistance", filter, offset_compensation: settings.res_offset_comp === true };
    case "source_v":
      return { sense: "2-wire", source: "voltage", measure: "current", filter };
    case "source_i":
      return { sense: "2-wire", source: "current", measure: "voltage", filter };
    case "four_point":
    case "vdp":
      return { sense: "4-wire", source: "current", measure: "voltage", filter };
    case "sweep":
      return settings.sweep_source === "current"
        ? { sense: wires("sweep_measurement_type"), source: "current", measure: "voltage", filter }
        : { sense: wires("sweep_measurement_type"), source: "voltage", measure: "current", filter };
  }
}

const onOff = (what: string, on: boolean): string => `${what} ${on ? "on" : "off"}`;
const capital = (word: string): string => word[0]!.toUpperCase() + word.slice(1);

export function reportedItems({ asked, report, flag, limit }: {
  asked: AskedState;
  report: ReportedState | null;
  /** The flag of the last reading; null before one. */
  flag: string | null;
  /** "5 V"; null when the instrument sets its own. */
  limit: string | null;
}): ReportedItem[] {
  const items = [
    item(`Sources ${asked.source}`, report && `sources ${report.source}`),
    item(`Reads ${asked.measure}`, report && `reads ${report.measure.includes(asked.measure) ? asked.measure : report.measure.join(", ") || "nothing"}`),
    item(asked.sense, report && report.sense),
    // Nothing is wrong with the rear ones, but the run's reset selects the front.
    report === null ? { text: "Front terminals", state: "asked" as const } : { text: `${capital(report.terminals)} terminals`, state: "reported" as const },
    item(onOff("Filter", asked.filter === true), report && onOff("filter", report.filter)),
  ];
  // Means something in the ohms function alone.
  if (typeof asked.offset_compensation === "boolean") {
    const compensated = report?.offset_compensation ?? null;
    items.push(item(onOff("Offset comp.", asked.offset_compensation), compensated === null ? null : onOff("offset comp.", compensated)));
  }
  items.push(limitItem(flag, limit));
  return items;
}

/** After the word "Reported": with which reading, or why it is not. */
export function reportedWhen({ report, unverified }: Pick<RunFacts, "report" | "unverified">, live: boolean, readings: number): string {
  if (!live) return "nothing since readings stopped";
  if (report !== null) return readings > 0 ? `with reading ${grouped(readings)}` : "with the last reading";
  if (unverified === "model") return "only the limit: this model's state cannot be checked";
  if (unverified === "unreadable") return "only the limit: the last state could not be read";
  return readings > 0 ? "so far: only the limit" : "nothing yet";
}

/** `reports` is null while the instrument has not said. */
function item(asked: string, reports: string | null): ReportedItem {
  if (reports === null) return { text: asked, state: "asked" };
  if (reports.toLowerCase() === asked.toLowerCase()) return { text: asked, state: "reported" };
  return { text: `Asked ${asked[0]!.toLowerCase()}${asked.slice(1)}, reports ${reports}`, state: "wrong" };
}

/** Whether something holds the source comes with every reading, and what. */
function limitItem(flag: string | null, limit: string | null): ReportedItem {
  if (flag === null || flag === "NO_STATUS" || flag === "STATE_MISMATCH") return { text: "Below the limit", state: "asked" };
  if (isOwnLimit(flag)) return { text: limit === null ? "At the limit" : `At the ${limit} limit`, state: "held" };
  const said = flagText(flag);
  return said === "" ? { text: "Below the limit", state: "reported" } : { text: capital(said), state: "held" };
}
