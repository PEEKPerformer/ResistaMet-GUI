// What a run warned of that bears on its data and that no other part of the
// screen says: rows that could not be written, an instrument that reported an
// error, a model whose accuracy is not known. In the log alone nobody at the
// bench would see it before the sample is off the probes.

import type { LogEntry } from "./logLines";
import { firstSentence } from "./runFailure.ts";

/** Said elsewhere, or nothing anybody has to do anything about. */
const NOT_NEWS: ReadonlySet<string> = new Set([
  // At the limit: the display and the row flags.
  "compliance",
  "vdp_result_invalid",
  // The question that asks for the wiring again says why.
  "vdp_compliance",
  "vdp_overflow",
  "vdp_no_status",
  "vdp_state",
  "vdp_no_difference",
  "vdp_negative",
  "vdp_not_reciprocal",
  "vdp_directions_differ",
  // Before Start, with the settings that cause it.
  "power_envelope",
  "cable_null_in_4_wire",
  // Where it is a choice of the screen, a sweep, before Start as well.
  "filter_type_overridden",
  // How the run ended, or an output left on: notices of their own.
  "prompt_timeout",
  "output_unverified",
  "output_off_failed",
  "output_found_on",
  "cleanup",
  // Over by itself, or the run ends with a read error.
  "retry",
  "large_file",
]);

/** The warnings of one run, each once however often it is repeated. */
export function withWarning(warnings: readonly LogEntry[], entry: LogEntry, seen: ReadonlySet<string>): readonly LogEntry[] {
  if (entry.level === "info" || NOT_NEWS.has(entry.code) || seen.has(warningText(entry))) return warnings;
  if (warnings.some((w) => warningText(w) === warningText(entry))) return warnings;
  return [...warnings, entry];
}

/** The backend starts most of them with the word; the notice says so already. */
export function warningText({ message }: Pick<LogEntry, "message">): string {
  return message.replace(/^Warning:\s*/, "");
}

/** As a notice has it: the first sentence, and what follows. */
export function warningParts(entry: Pick<LogEntry, "message">): { title: string; rest: string } {
  const [first, rest] = firstSentence(warningText(entry));
  return { title: `${first}.`, rest };
}

/** The run has ended on what it warned of, and that is said with the end. */
export function withoutTheEnd(warnings: readonly LogEntry[], reason: string | undefined): readonly LogEntry[] {
  return warnings.filter(({ code }) => code !== reason);
}
