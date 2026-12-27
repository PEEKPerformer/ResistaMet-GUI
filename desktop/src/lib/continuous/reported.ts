// The list beside the plane: what the instrument says it is doing, item by
// item, beside what this run asked of it. Everything the instrument has not
// said is shown as asked, however sure the app is of having sent it.

import type { ReportedItem } from "../../frame/Reported/Reported";
import type { ReportedState } from "../../generated/events";
import { askFor } from "../../instrument/plane/fromBackend.ts";
import { limitText } from "../../instrument/plane/planeWords.ts";
import { heldQuantity, type TimedMode } from "./reading.ts";
import { wiresOf } from "./words.ts";

const MEASURES: Record<TimedMode, ReportedState["measure"][number]> = { resistance: "resistance", source_v: "current", source_i: "voltage" };

const onOff = (what: string, on: boolean): string => `${what} ${on ? "on" : "off"}`;
const capital = (word: string): string => word[0]!.toUpperCase() + word.slice(1);

export function reportedItems(
  mode: TimedMode,
  settings: Readonly<Record<string, unknown>>,
  report: ReportedState | null,
  /** The flag of the last reading; null before one. */
  flag: string | null,
): ReportedItem[] {
  const source = mode === "source_v" ? "voltage" : "current";
  const items = [
    item(`Sources ${source}`, report && `sources ${report.source}`),
    item(`Reads ${MEASURES[mode]}`, report && `reads ${report.measure.includes(MEASURES[mode]) ? MEASURES[mode] : report.measure.join(", ")}`),
    item(`${wiresOf(mode, settings)}-wire`, report && report.sense),
    // Nothing is wrong with the rear ones, but the run's reset selects the front.
    report === null ? { text: "Front terminals", state: "asked" as const } : { text: `${capital(report.terminals)} terminals`, state: "reported" as const },
    item(onOff("Filter", settings.filter_enabled === true), report && onOff("filter", report.filter)),
  ];
  if (mode === "resistance") {
    const compensated = report?.offset_compensation ?? null;
    items.push(item(onOff("Offset comp.", settings.res_offset_comp === true), compensated === null ? null : onOff("offset comp.", compensated)));
  }
  items.push(limitItem(mode, settings, flag));
  return items;
}

/** `reports` is null while the instrument has not said. */
function item(asked: string, reports: string | null): ReportedItem {
  if (reports === null) return { text: asked, state: "asked" };
  if (reports.toLowerCase() === asked.toLowerCase()) return { text: asked, state: "reported" };
  return { text: `Asked ${asked[0]!.toLowerCase()}${asked.slice(1)}, reports ${reports}`, state: "wrong" };
}

/** Whether something holds the source comes with every reading. */
function limitItem(mode: TimedMode, settings: Readonly<Record<string, unknown>>, flag: string | null): ReportedItem {
  if (flag === null || flag === "NO_STATUS" || flag === "STATE_MISMATCH") return { text: "Below the limit", state: "asked" };
  if (heldQuantity(mode, flag) === null) return { text: "Below the limit", state: "reported" };
  const ask = askFor(mode, settings);
  const limit = ask && limitText(ask);
  return { text: limit === null ? "At the limit" : `At the ${limit} limit`, state: "held" };
}
