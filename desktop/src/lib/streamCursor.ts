// Where the event stream is, and what to make of the next event.
//
// `cursor` counts the events of a backend process, across its runs. It starts
// again with the process. Nothing at or below the resume point is ever sent
// on the socket that resumed from it, so an event that is there is a new
// process's: the backend starts from its first one for a client whose last
// run (its id, which no other process gives again) it never had.
//
// An event without a cursor is placed by its run and `seq`, which counts
// within the run. run_started is emitted once per run, and a socket that
// resumed from (run, n) is never sent that run's events up to n again.

export interface Cursor {
  runId: string | null;
  lastSeq: number;
  /** The backend's cross-run cursor on the last event, if it stamps one. */
  hub: number | null;
}

/** The position the open socket resumed from; null for the HTTP history. */
export type ResumePoint = Cursor | null;

type Verdict =
  /** Next in order: deliver it. */
  | "deliver"
  /** Seen already (a resume overlaps what was delivered): drop it. */
  | "replay"
  /** Same run id, but it cannot be the run the cursor is on: the backend
   *  restarted and is counting from 1 again. */
  | "restarted"
  /** First sight of a newer run, and not from its beginning. */
  | "missed-head";

interface Positioned {
  type: string;
  run_id?: string | null;
  seq: number;
  cursor?: number | null;
}

export function judge(cursor: Cursor, event: Positioned, resume: ResumePoint): Verdict {
  const runId = event.run_id ?? null;
  const hub = event.cursor ?? null;
  if (hub !== null && cursor.hub !== null && hub <= cursor.hub) {
    return resume !== null && resume.hub !== null && hub <= resume.hub ? "restarted" : "replay";
  }
  if (runId !== cursor.runId) return runId !== null && event.seq > 1 ? "missed-head" : "deliver";
  if (hub !== null && cursor.hub !== null) return "deliver";
  if (event.seq > cursor.lastSeq) return "deliver";
  if (event.type === "run_started") return "restarted";
  if (resume !== null && resume.runId === runId && event.seq <= resume.lastSeq) return "restarted";
  return "replay";
}
