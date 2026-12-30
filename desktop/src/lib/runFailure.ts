// A run that did not end as it should, in words: what happened, what to check
// next, and what is kept. The backend's own sentences where it sends them;
// here are only the names of its end reasons (docs/api-reference.md, Why a run ended).

import type { ConnectionDiagnosis } from "../generated/events";
import { grouped } from "./continuous/figures.ts";
import { fileName } from "./format.ts";

export interface EndedRun {
  reason: string;
  ok: boolean;
  path: string | null;
  /** Rows in the file; null when the backend did not say. */
  samples: number | null;
  /** The error that ended it. */
  error: string | null;
  diagnosis: ConnectionDiagnosis | null;
  /** The instrument read back that its output is off. */
  outputOff: boolean;
}

interface RunFailure {
  what: string;
  check: string;
  kept: string;
  /** The same run started again is likely to go through as it is: the start
   *  sets the instrument up afresh. */
  again: boolean;
}

/** Ends that a person chose. They know. */
const CHOSEN: ReadonlySet<string> = new Set(["aborted", "cancelled"]);

/** The instrument did not report what was asked, or could not be read: the
 *  backend's own sentences, the first of them the title
 *  (resistamet_gui/session/state_check.py). */
const OF_THE_STATE: ReadonlySet<string> = new Set(["state_mismatch", "state_unverified"]);

const WHAT: Record<string, string> = {
  connect_failed: "The instrument could not be reached",
  instrument_busy: "Another program is using the instrument",
  configure_failed: "The instrument could not be set up",
  output_on_failed: "The output could not be turned on",
  aux_connect_failed: "The auxiliary sensor did not answer",
  file_create_failed: "The data file could not be made",
  read_error: "The instrument stopped answering",
  sweep_error: "The sweep was not finished",
  write_error: "The data file is not complete",
  compliance_stop: "Stopped at the limit, as this profile asks",
  overpower: "Stopped: too much power at the probe",
  power_envelope: "Not started: too much power for the probe",
  spot_refused: "Not started: the spot is off the sample",
  output_unverified: "Stopped: the output is not confirmed off",
  model_changed: "Not started: another instrument is at this address",
  prompt_timeout: "Stopped: the question was not answered in time",
  state_unverified: "The instrument's state could not be verified",
  worker_error: "The run ended on a fault in the program",
};

export function runFailure(run: EndedRun): RunFailure | null {
  if (run.ok || CHOSEN.has(run.reason)) return null;
  if (OF_THE_STATE.has(run.reason) && run.error !== null) {
    const [what, check] = firstSentence(run.error);
    // The backend cuts a run short where it is sure of what is reported, and
    // says "Stopped". Otherwise the next run would end the same way.
    return { what, check, kept: kept(run), again: what.startsWith("Stopped: ") };
  }
  const what = run.diagnosis?.title ?? WHAT[run.reason] ?? `The run ended: ${run.reason.replace(/_/g, " ")}`;
  return { what, check: advice(run), kept: kept(run), again: false };
}

function advice({ error, diagnosis }: EndedRun): string {
  if (diagnosis === null) return error ?? "";
  const { next_step: step, on_bus: found } = diagnosis;
  return found && found.length > 0 ? `${step} On the bus: ${found.join(", ")}.` : step;
}

/** Without its full stop: it is a title. */
export function firstSentence(text: string): [string, string] {
  const end = text.indexOf(". ");
  return end === -1 ? [text.replace(/\.$/, ""), ""] : [text.slice(0, end), text.slice(end + 2)];
}

function kept({ path, samples, reason, outputOff }: EndedRun): string {
  const off = outputOff ? "Output is off. " : "";
  const file = fileName(path);
  if (file === undefined) return `${off}Nothing was measured, and no file was made.`;
  // How many rows it should have had is the backend's sentence to say.
  if (samples === null || reason === "write_error") return `${off}What was written is in ${file}.`;
  if (samples === 0) return `${off}${file} has no rows.`;
  return `${off}${grouped(samples)} ${samples === 1 ? "row is" : "rows are"} in ${file}.`;
}
