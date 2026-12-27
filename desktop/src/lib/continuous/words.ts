// What the display and the strip say in words about a run in the three timed
// modes. Short, and only what is known.

import { formatElapsed } from "../format.ts";
import type { LogLine } from "../logLines.ts";
import { askFor } from "../../instrument/plane/fromBackend.ts";
import type { Ask } from "../../instrument/plane/operating.ts";
import { boundText, limitText, setting, sourceText } from "../../instrument/plane/planeWords.ts";
import { grouped } from "./figures.ts";
import { heldQuantity, readsOpen, type Sampled, type TimedMode } from "./reading.ts";

type Settings = Readonly<Record<string, unknown>>;

/** Seconds as a person says them: "10 min", "1.5 h". */
function duration(seconds: number): string {
  const [size, unit] = seconds >= 7200 ? [3600, "h"] : seconds >= 120 ? [60, "min"] : [1, "s"];
  return `${Number((seconds / size).toPrecision(3))}\u00a0${unit}`;
}

/** The setting that ends a run by itself, in hours; resistance has none. */
export const DURATION_KEY: Record<TimedMode, string | null> = {
  resistance: null,
  source_v: "vsource_duration_hours",
  source_i: "isource_duration_hours",
};

/** Only the resistance mode can sense at the sample. */
export function wiresOf(mode: TimedMode, settings: Settings): 2 | 4 {
  return mode === "resistance" && settings.res_measurement_type === "4-wire" ? 4 : 2;
}

export function cableNullOf(settings: Settings): number {
  const ohms = settings.res_cable_null;
  return typeof ohms === "number" ? ohms : 0;
}

/** The settings of a run in one line, for the strip under it. `ends`: what
 *  ends it, where that is not one of them. */
export function askedWords(mode: TimedMode, settings: Settings, ends: string | null = null): string[] {
  const ask = askFor(mode, settings);
  const auto = mode === "resistance" && settings.res_auto_range === true;
  const rate = settings.sampling_rate;
  const hours = settings[DURATION_KEY[mode] ?? ""];
  const said = [
    auto ? "auto range" : ask && sourceText(ask),
    ask?.limit != null && `limit ${limitText(ask)}`,
    `${wiresOf(mode, settings)}-wire`,
    typeof rate === "number" && (rate < 0.5 ? `every ${duration(1 / rate)}` : `${Number(rate.toPrecision(3))}\u00a0Hz`),
    ends ?? (typeof hours === "number" && hours > 0 ? `for ${duration(hours * 3600)}` : "until stopped"),
    settings.stop_on_compliance === true && "stops at the limit",
  ];
  return said.filter((words) => typeof words === "string");
}

/** A run to be looked at as a whole: asked to go on for an hour or more, or
 *  reading less than once in two seconds. Known before it starts, so that the
 *  display does not rearrange itself under somebody's eyes. */
export function isLongLog(mode: TimedMode, settings: Settings): boolean {
  const hours = settings[DURATION_KEY[mode] ?? ""];
  const rate = settings.sampling_rate;
  return (typeof hours === "number" && hours >= 1) || (typeof rate === "number" && rate < 0.5);
}

/** What qualifies every number of a run with a cable null, or null. */
export function lessNull(settings: Settings): string | null {
  const ohms = cableNullOf(settings);
  return ohms > 0 ? `less ${setting(ohms, "Ω")} cable null` : null;
}

export interface LimitWords {
  title: string;
  meaning: string;
}

/** What holds the source and what that says of the sample; null while nothing
 *  does. */
export function limitWords(mode: TimedMode, ask: Ask | null, sample: Sampled): LimitWords | null {
  const held = heldQuantity(mode, sample.compliance);
  if (held === null) return null;
  const limit = ask && limitText(ask);
  const bound = ask && boundText(ask);
  const flagged = "Rows are flagged.";
  if (sample.compliance === "OVP") return { title: "The overvoltage protection is holding the output", meaning: flagged };
  if (sample.compliance === "RANGE_COMP") return { title: "The measurement range is holding the output", meaning: `Below the limit that was set. ${flagged}` };
  if (sample.compliance === "OVERRANGE") return { title: "Past the measurement range", meaning: flagged };
  const title = limit === null ? "The instrument's own limit is holding the output" : `The ${limit} limit is holding the output`;
  if (held === "i") return { title, meaning: `${bound ? `The sample is ${bound}, with ` : "There is "}less than ${ask ? sourceText(ask) : "was set"} on it. ${flagged}` };
  return { title, meaning: `The sample is ${bound ?? "past the top range"}, or a lead is open. ${flagged}` };
}

/** Beside the title of the big number: which reading it is, and what is to be
 *  known before it is believed. */
export function readingNote(run: {
  mode: TimedMode;
  sample: Sampled & { count: number };
  paused: boolean;
  /** The window missed some: the count is what it has seen. */
  gap: boolean;
  /** Seconds since the reading came, once no more come; null while they do. */
  staleS: number | null;
  settings: Settings;
}): string {
  const { mode, sample, paused, gap, staleS, settings } = run;
  const which = staleS !== null ? `last reading, ${formatElapsed(staleS)} ago` : paused ? "last reading before the pause" : `reading ${gap ? "≥\u00a0" : ""}${grouped(sample.count)}`;
  const doubt =
    heldQuantity(mode, sample.compliance) !== null
      ? "at the limit"
      : sample.compliance === "NO_STATUS"
        ? "state not reported"
        : sample.compliance === "STATE_MISMATCH"
          ? "not what was asked for"
        : readsOpen(mode, sample)
          ? "within its uncertainty, lead open?"
          : null;
  return [which, doubt, lessNull(settings)].filter(Boolean).join(", ");
}

/** What a run does before its first reading, by its own log. */
const SETTING_UP: Record<string, string> = {
  connecting: "connecting",
  connected: "setting up",
  configuring: "setting up",
  aux_connecting: "waiting for the aux sensor",
  starting: "output on",
};

/** The last lines of a run: what is older is about another one. */
const LAST_LINES = new Set(["completed", "cleanup"]);

export function setUpNote(log: readonly LogLine[], settleS: number, now: number): string {
  for (let i = log.length - 1; i >= 0; i--) {
    const { code, t } = log[i]!;
    if (code === "settling") {
      const left = Math.min(settleS, t + settleS - now / 1000);
      return settleS < 2 || left <= 0 ? `settling ${duration(settleS)}` : `settling, ${Math.ceil(left)}\u00a0s left`;
    }
    if (SETTING_UP[code]) return SETTING_UP[code];
    if (LAST_LINES.has(code)) break;
  }
  return "starting";
}

/** How a run came to its end, for the line under its file. */
export function endNote(ended: { reason: string; durationS: number | null }): string {
  const after = ended.durationS === null ? "" : ` after ${formatElapsed(ended.durationS)}`;
  if (ended.reason === "user_stop") return `Stopped${after}`;
  if (ended.reason === "compliance_stop") return `Stopped at the limit${after}`;
  if (ended.reason === "duration" || ended.reason === "completed") return `Done${after}`;
  return `Ended${after}: ${ended.reason.replace(/_/g, " ")}`;
}
