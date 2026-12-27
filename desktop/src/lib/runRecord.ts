// What this window knows about the run that is going, kept so that it can
// still be named when the backend no longer can: a process that died took its
// memory of the run with it, and the operator wants to know which run was cut
// off and where its rows are.

import type { SessionStatus } from "../generated/session";
import type { Mode } from "../generated/settings";
import { MODE_LABEL } from "./fields.ts";
import { runGoing } from "./runState.ts";

export interface RunRecord {
  runId: string;
  mode: Mode;
  /** These three come with the run's start, and are null when this window
   *  did not see it. */
  sample: string | null;
  user: string | null;
  settings: Record<string, unknown> | null;
  path: string | null;
}

export interface Runs {
  going: RunRecord | null;
  /** The run whose backend stopped under it, until the operator has read so. */
  cutOff: RunRecord | null;
  /** Contact was lost since `going` was last confirmed, so a status without
   *  that run means it is gone. Without this it means only that the status
   *  is older than the run. */
  doubted: boolean;
}

export const NO_RUNS: Runs = { going: null, cutOff: null, doubted: false };

/** The run in a sentence: "Voltage source run on film 3". */
export function runName({ mode, sample }: Pick<RunRecord, "mode" | "sample">): string {
  return `${MODE_LABEL[mode]} run${sample ? ` on ${sample}` : ""}`;
}

/** What a mode's view still shows is of the run that was cut off: no later
 *  run of it has ended or begun. */
export function showsCutOff(runs: Runs, mode: Mode, laterRunEnded: boolean): boolean {
  return runs.cutOff?.mode === mode && runs.going === null && !laterRunEnded;
}

/** Run ids count up within a backend process: "run-12". */
const count = (runId: string | null): number => Number(/(\d+)$/.exec(runId ?? "")?.[1] ?? 0);

export function runStarted(runs: Runs, start: Omit<RunRecord, "path">): Runs {
  const path = runs.going?.runId === start.runId ? runs.going.path : null;
  return { ...runs, going: { ...start, path }, doubted: false };
}

export function runEnded(runs: Runs, runId: string | null): Runs {
  return runs.going?.runId === runId ? { ...runs, going: null, doubted: false } : runs;
}

export function fileOpened(runs: Runs, runId: string | null, path: string): Runs {
  if (runs.going === null || runs.going.runId !== runId || runs.going.path === path) return runs;
  return { ...runs, going: { ...runs.going, path } };
}

export function contactLost(runs: Runs): Runs {
  return runs.going === null || runs.doubted ? runs : { ...runs, doubted: true };
}

/** The backend is a new process. */
export function restarted(runs: Runs): Runs {
  return runs.going === null ? runs : { going: null, cutOff: runs.going, doubted: false };
}

export function statusSeen(runs: Runs, status: SessionStatus): Runs {
  const { going, doubted } = runs;
  if (going !== null && isSameRun(going, status)) {
    if (!runGoing(status)) return { ...runs, going: null, doubted: false };
    if (!doubted && going.path === status.path) return runs;
    return { ...runs, going: { ...going, path: status.path ?? going.path }, doubted: false };
  }
  if (going !== null && !doubted && !runGoing(status)) return runs;
  // A later run of the same process: this one ended. Anything else is a new
  // process, which knows nothing of it.
  const endedUnseen = going === null || count(status.run_id) > count(going.runId);
  const next = endedUnseen ? (going === null ? runs : { ...runs, going: null, doubted: false }) : restarted(runs);
  if (!runGoing(status) || status.run_id === null || status.mode === null) return next;
  const { run_id: runId, mode, path } = status;
  return { ...next, going: { runId, mode, sample: null, user: null, settings: null, path } };
}

function isSameRun(run: RunRecord, status: SessionStatus): boolean {
  if (run.runId !== status.run_id) return false;
  return run.path === null || status.path === null || run.path === status.path;
}

/** What a page kept over a reload. The backend may have changed under it. */
export function readRuns(text: string | null): Runs {
  if (!text) return NO_RUNS;
  try {
    const stored = JSON.parse(text) as Partial<Runs> | null;
    const going = record(stored?.going);
    return { going, cutOff: record(stored?.cutOff), doubted: going !== null };
  } catch {
    return NO_RUNS;
  }
}

function record(value: unknown): RunRecord | null {
  if (typeof value !== "object" || value === null) return null;
  const { runId, mode, sample, user, settings, path } = value as Partial<RunRecord>;
  if (typeof runId !== "string" || typeof mode !== "string") return null;
  return { runId, mode, sample: sample ?? null, user: user ?? null, settings: settings ?? null, path: path ?? null };
}
