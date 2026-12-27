// The record as the rows of a list: a heading for each day, or the runs of a
// sample together under its name, a film's spots under it while it is open,
// and which row the arrow keys go to.

import type { RunEntry } from "../../generated/results";
import { clock } from "../resultsToday.ts";

/** `film`: the one a spot is on. `again`: the sample is the one above. */
export type ListRow =
  | { kind: "heading"; key: string; text: string }
  | { kind: "run"; key: string; run: RunEntry; time: string; film: string | null; again: boolean };

export interface Arrangement {
  bySample: boolean;
  /** Films whose spots are shown. */
  open: ReadonlySet<string>;
  now: Date;
}

export function listRows(runs: readonly RunEntry[], { bySample, open, now }: Arrangement): ListRow[] {
  const rows: ListRow[] = [];
  let last: string | null = null;
  for (const run of runs) {
    const key = bySample ? sampleKey(run.sample) : dayWords(run.started_at, now);
    const first = key !== last;
    if (first && !bySample) rows.push({ kind: "heading", key: `heading ${key}`, text: key });
    last = key;
    const time = (entry: RunEntry) => (bySample ? dayOrTime(entry.started_at, now) : clock(entry.started_at));
    rows.push({ kind: "run", key: run.id, run, time: time(run), film: null, again: bySample && !first });
    if (open.has(run.id)) for (const spot of run.spots) rows.push({ kind: "run", key: spot.id, run: spot, time: time(spot), film: run.id, again: false });
  }
  return rows;
}

/** As the backend groups them: capitals and spaces do not make a sample. */
const sampleKey = (sample: string): string => sample.replace(/[\s_]+/g, " ").trim().toLowerCase();

const DAY_S = 86_400;
const midnight = (at: Date): number => new Date(at.getFullYear(), at.getMonth(), at.getDate()).getTime() / 1000;

/** "Today", "Yesterday", "Friday 25 December", with the year when it is another. */
export function dayWords(seconds: number, now: Date): string {
  const at = new Date(seconds * 1000);
  // Whole days between two midnights; the hour of a clock change is rounded away.
  const ago = Math.round((midnight(now) - midnight(at)) / DAY_S);
  if (ago === 0) return "Today";
  if (ago === 1) return "Yesterday";
  const day = `${WEEKDAYS[at.getDay()]} ${at.getDate()} ${MONTHS[at.getMonth()]}`;
  return at.getFullYear() === now.getFullYear() ? day : `${day} ${at.getFullYear()}`;
}

/** "14:27" today, "25 Dec" before, "25 Dec 2025" in another year: as much as
 *  a narrow column has room for. */
export function dayOrTime(seconds: number, now: Date): string {
  const at = new Date(seconds * 1000);
  if (midnight(at) === midnight(now)) return clock(seconds);
  // The year may go on a line of its own, the month not.
  const day = `${at.getDate()}\u00a0${MONTHS[at.getMonth()]!.slice(0, 3)}`;
  return at.getFullYear() === now.getFullYear() ? day : `${day} ${at.getFullYear()}`;
}

/** "14:27" today, else "25 Dec, 14:27". */
export function dayAndTime(seconds: number, now: Date): string {
  const day = dayOrTime(seconds, now);
  return day === clock(seconds) ? day : `${day}, ${clock(seconds)}`;
}

const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

/** The run `by` rows away from `from`, or the first when that is not listed;
 *  it stops at the ends. */
export function step(rows: readonly ListRow[], from: string | null, by: number): string | null {
  const runs = rows.filter((row) => row.kind === "run");
  if (runs.length === 0) return null;
  const at = runs.findIndex((row) => row.key === from);
  return runs[at < 0 ? 0 : Math.min(runs.length - 1, Math.max(0, at + by))]!.key;
}

/** The entry with this id, a spot under its film included. */
export function findRun(runs: readonly RunEntry[], id: string | null): RunEntry | null {
  for (const run of runs) {
    if (run.id === id) return run;
    const spot = run.spots.find((entry) => entry.id === id);
    if (spot) return spot;
  }
  return null;
}
