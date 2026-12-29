// What the record says of a run, in the words and digits of the screen. Every
// number is the backend's; here they are only rounded, given a prefix and
// put into sentences.

import type { RunEntry, RunFigure, RunSetting } from "../../generated/results";
import type { Mode } from "../../generated/settings";
import { grouped } from "../continuous/figures.ts";
import { MODE_LABEL } from "../fields.ts";
import { engineering, formatEngineering, sentence, twoDigits } from "../format.ts";
import { flagText } from "../reading.ts";
import { readout } from "../readout.ts";
import { clock } from "../resultsToday.ts";

/** The test a run carried out, or else its mode. */
export function measuredWith({ test, mode }: Pick<RunEntry, "test" | "mode">): string {
  if (test) return test.name;
  return mode ? (MODE_LABEL[mode as Mode] ?? mode.replace(/_/g, " ")) : "Not known";
}

export const counted = (count: number, one: string, many = `${one}s`): string => `${grouped(count)} ${count === 1 ? one : many}`;

interface Ending {
  text: string;
  /** The run did not end the way it was meant to. */
  flagged: boolean;
}

/** End reasons that say the run ran its course, or somebody stopped it. */
const EXPECTED: Record<string, string> = {
  completed: "Complete",
  target_samples: "Complete",
  duration: "Complete",
  user_stop: "Stopped",
};

const UNEXPECTED: Record<string, string> = {
  read_error: "Lost contact",
  compliance_stop: "Stopped at the limit",
  overpower: "Too much power",
  power_envelope: "Too much power",
  write_error: "Rows not written",
  state_mismatch: "Instrument differed",
  cancelled: "Cancelled",
  aborted: "Aborted",
  prompt_timeout: "No answer",
};

export function endingOf({ state, end_reason: reason, spots }: Pick<RunEntry, "state" | "end_reason" | "spots">): Ending {
  if (state === "going") return { text: "Going now", flagged: false };
  if (state === "cut_off") return { text: "Cut off", flagged: true };
  if (state === "unreadable") return { text: "Not readable", flagged: true };
  if (spots.length > 0) return { text: counted(spots.filter((spot) => spot.spot?.counted).length, "spot"), flagged: false };
  if (reason === null) return { text: "Ended", flagged: false };
  if (reason in EXPECTED) return { text: EXPECTED[reason]!, flagged: false };
  const words = UNEXPECTED[reason] ?? reason.replace(/_/g, " ");
  return { text: sentence(words), flagged: true };
}

/** How many rows of the file carry each flag: "12 readings: voltage
 *  compliance". `summary` is GET /results/run's. */
export function flagsIn(summary: unknown): string[] {
  const kinds = (summary as { compliance?: { kinds?: Record<string, number> } } | null)?.compliance?.kinds ?? {};
  return Object.entries(kinds).map(([flag, count]) => `${counted(count, "reading")}: ${flagText(flag)}`);
}

/** Why a run's number may not be what it seems, with what only a reading of
 *  the whole file finds. `unchanged` is null for a file without a checksum. */
export function doubtsOf(run: Pick<RunEntry, "doubts">, summary: unknown): string[] {
  const changed = (summary as { unchanged?: boolean | null } | null)?.unchanged === false;
  return changed ? [...run.doubts, "the file was changed after the run"] : run.doubts;
}

interface FigureWords {
  /** "102.539", or a dash. */
  number: string;
  /** "± 0.062 Ω"; the unit alone without an uncertainty. */
  rest: string;
}

export function figureWords(figure: RunFigure | null): FigureWords {
  if (figure === null || figure.value === null) return { number: "–", rest: "" };
  const { sure, doubtful, uncertainty, unit } = readout({ value: figure.value, u: figure.u }, figure.unit);
  return { number: sure + doubtful, rest: [uncertainty === null ? "" : `± ${uncertainty}`, unit].filter(Boolean).join(" ") };
}

/** "102.539 ± 0.062 Ω", to be copied. */
export function valueText(figure: RunFigure | null): string {
  return figure === null || figure.value === null ? "" : readout({ value: figure.value, u: figure.u }, figure.unit).text;
}

/** Two figures: a spread is not known better. */
export const spreadText = (sd: number, unit: string): string => formatEngineering(sd, unit, 2);

/** A number as it was set: "1 mA", not "1.000 mA". */
export function settingWords({ value, unit }: Pick<RunSetting, "value" | "unit">): string {
  if (typeof value === "string") return value;
  if (unit === "m") {
    const [scale, shown] = value >= 1e-3 ? [1e3, "mm"] : value >= 1e-6 ? [1e6, "µm"] : [1e9, "nm"];
    return `${plain(value * scale)} ${shown}`;
  }
  if (unit === "") return plain(value);
  const { mantissa, unit: shown } = engineering(value, unit, 6);
  return `${plain(Number(mantissa))} ${shown}`;
}

/** Without the zeros of a fixed number of figures, or binary's last digit. */
const plain = (value: number): string => String(Number(value.toPrecision(6))).replace("-", "−");

/** "1 mA, voltage limit 5 V, 4-wire". */
export function settingsLine(settings: readonly RunSetting[]): string {
  return settings
    .map((setting) => {
      const words = settingWords(setting);
      return ["Current", "Voltage", "Leads", "Rate", "Direction"].includes(setting.name) ? words : `${setting.name === "NPLC" ? "NPLC" : lower(setting.name)} ${words}`;
    })
    .join(", ");
}

const lower = (words: string): string => words.charAt(0).toLowerCase() + words.slice(1);

/** "2026-12-27", the same in every language. */
export function isoDay(seconds: number): string {
  const at = new Date(seconds * 1000);
  return `${at.getFullYear()}-${twoDigits(at.getMonth() + 1)}-${twoDigits(at.getDate())}`;
}

/** Whether the number is a mean of spots. With one that counts it is that
 *  spot's own, and its n are readings. */
export const ofSpots = ({ spots }: RunEntry): boolean => spots.filter(({ spot }) => spot?.counted).length > 1;

/** Whether the words for an uncertainty have its k. A test's can, and the
 *  resistor check's is the one the person entered; any other is k = 1. */
export const saysK = (u_is: string): boolean => /\bk = /.test(u_is);

/** The run in one line, for a notebook: what, how much, how, when, by whom,
 *  and the file it can be found in. `summary`: as for doubtsOf. */
export function notebookLine(run: RunEntry, summary: unknown): string {
  const { figure, spots } = run;
  const value = valueText(figure);
  const spread = figure?.sd ? `SD ${spreadText(figure.sd, figure.unit)}` : "";
  const of = figure?.n ? (ofSpots(run) ? `mean of ${counted(figure.n, "spot")}` : `n = ${figure.n}`) : "";
  const result = value
    ? `${lower(figure!.name)} ${value}${detail([figure!.u !== null && figure!.u_is ? `${saysK(figure!.u_is) ? "" : "k = 1, "}${figure!.u_is}` : "", spread, of])}`
    : `${lower(measuredWith(run))}, no result`;
  return [
    `${run.sample}: ${result}`,
    settingsLine(run.settings),
    doubtsOf(run, summary).join(", "),
    [`${isoDay(run.started_at)} ${clock(run.started_at)}`, run.operator ?? run.folder].filter(Boolean).join(", "),
    spots.length > 0 ? `${counted(spots.length, "file")} from ${spots[0]!.name}` : run.name,
  ]
    .filter(Boolean)
    .join("; ");
}

const detail = (parts: string[]): string => {
  const said = parts.filter(Boolean).join("; ");
  return said ? ` (${said})` : "";
};
