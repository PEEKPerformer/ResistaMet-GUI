// The session as the UI sees it: status from the backend, plus what the event
// stream has told us since. One store, read through useSyncExternalStore, so
// every panel agrees on the run state without prop threading.
//
// High-rate data (samples) does not live here. React re-rendering on every
// sample at 50 Hz is exactly the thing to avoid; the plot keeps its own
// buffers (see state/samples.ts) and re-renders on a timer. This store only
// changes when something a panel shows changes.

import { useSyncExternalStore } from "react";
import type { AnyEvent, ConnectionDiagnosis } from "../generated/events";
import type { Mode } from "../generated/settings";
import type { InstrumentInfo, SessionStatus, StartRequest } from "../lib/api";
import { withLine, type LogEntry, type LogLine } from "../lib/logLines.ts";
import { contactLost, fileOpened, readRuns, restarted, runEnded, runStarted, statusSeen, type Runs } from "../lib/runRecord.ts";
import type { EndedRun } from "../lib/runFailure.ts";
import { runGoing } from "../lib/runState.ts";
import { warningText, withWarning } from "../lib/runWarnings.ts";

export interface SessionSnapshot {
  status: SessionStatus | null;
  connected: boolean;
  /** Whether the last status request was answered; null before the first. */
  backendReachable: boolean | null;
  /** The SourceMeter as last seen. */
  instrument: InstrumentInfo | null;
  /** How the last run ended, kept until the next one starts. Duration and
   *  sample count are null when the backend did not report them. */
  lastRunEnded: (EndedRun & { runId: string | null; endedAt: number; durationS: number | null }) | null;
  /** The error that is ending the run that is going. */
  runError: { message: string; diagnosis: ConnectionDiagnosis | null } | null;
  /** What the last run warned of and nobody has read yet. */
  warnings: readonly LogEntry[];
  /** The failure that has been read (endOf). */
  failureSeen: string | null;
  /** The last run this window started, and what it asked for. */
  lastStart: { runId: string; request: StartRequest } | null;
  log: LogLine[];
  gap: boolean;
  /** When the operator saw on the front panel that the output is off, while
   *  the backend was gone and could not be told (ms). */
  seenOffAt: number | null;
  /** When the instrument last read back its output off (ms). */
  outputOffAt: number | null;
  /** The run that last connected to the instrument, and the one that has
   *  turned its output on. */
  connectedRun: string | null;
  energizedRun: string | null;
  /** The API role that started the current run, or the last one ("ui",
   *  "agent"); null for a run started without the API, or before any run.
   *  Set by run_started, and by every status, which still has it after a
   *  reload has lost the event. */
  runStartedBy: string | null;
  /** The run that is going, as this window knows it, and one that was cut
   *  off (lib/runRecord.ts). */
  runs: Runs;
  /** The settings the last run_started announced, with the run they are for:
   *  what its results, which stay on screen after it, were measured with. */
  runSettings: { runId: string | null; settings: Record<string, unknown> } | null;
  /** The source current the four-point current finder chose, with the run
   *  it chose it for. */
  fppSelectedCurrent: { runId: string | null; currentA: number } | null;
}

/** These are kept over a reload, which is how the window comes back after the
 *  shell has restarted a dead backend, and not over a restart of the app. */
const RUNS_KEY = "resistamet.runs";
const FAILURE_KEY = "resistamet.failureSeen";
const WARNINGS_KEY = "resistamet.warningsSeen";

function stored(key: string): string | null {
  try {
    return sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

function store(key: string, value: string): void {
  try {
    sessionStorage.setItem(key, value);
  } catch {
    // storage unavailable: a reload forgets what was read, and which run was going
  }
}

function readWarningsSeen(): Set<string> {
  try {
    return new Set(JSON.parse(stored(WARNINGS_KEY) ?? "[]") as string[]);
  } catch {
    return new Set();
  }
}

/** The warnings that have been read in this launch, as they are worded. */
const warningsSeen = readWarningsSeen();

let snapshot: SessionSnapshot = {
  status: null,
  connected: false,
  backendReachable: null,
  instrument: null,
  lastRunEnded: null,
  runError: null,
  warnings: [],
  failureSeen: stored(FAILURE_KEY),
  lastStart: null,
  log: [],
  gap: false,
  seenOffAt: null,
  outputOffAt: null,
  connectedRun: null,
  energizedRun: null,
  runStartedBy: null,
  runs: readRuns(stored(RUNS_KEY)),
  runSettings: null,
  fppSelectedCurrent: null,
};

const listeners = new Set<() => void>();

function publish(next: SessionSnapshot): void {
  if (next.runs !== snapshot.runs) store(RUNS_KEY, JSON.stringify(next.runs));
  if (next.failureSeen !== snapshot.failureSeen && next.failureSeen !== null) store(FAILURE_KEY, next.failureSeen);
  snapshot = next;
  for (const listener of listeners) listener();
}

export function getSessionSnapshot(): SessionSnapshot {
  return snapshot;
}

export function useSession(): SessionSnapshot {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    getSessionSnapshot,
    getSessionSnapshot,
  );
}

/** Prompts that have had their answer, by id. A status that still names one
 *  was read before the answer landed; showing it again would offer the
 *  operator a button that either does nothing or, a moment later, belongs to
 *  the next prompt. Ids carry the run id, so they do not repeat. */
const answeredPrompts = new Set<string>();

function withoutAnsweredPrompt(status: SessionStatus): SessionStatus {
  const pending = status.pending_prompt;
  if (pending === null || !answeredPrompts.has(pending.prompt_id)) return status;
  return { ...status, pending_prompt: null };
}

/** The prompt has its answer, from here or from another client. */
export function markPromptAnswered(promptId: string): void {
  answeredPrompts.add(promptId);
  if (snapshot.status?.pending_prompt?.prompt_id === promptId) {
    publish({ ...snapshot, status: withoutAnsweredPrompt(snapshot.status) });
  }
}

/** The backend is a new process. Its run and prompt ids start again, so
 *  what was remembered about the old one's would be held against them. */
export function backendRestarted(): void {
  answeredPrompts.clear();
  publish({
    ...snapshot,
    lastRunEnded: null,
    gap: false,
    runSettings: null,
    fppSelectedCurrent: null,
    outputOffAt: null,
    connectedRun: null,
    energizedRun: null,
    runs: restarted(snapshot.runs),
  });
}

/** This window has started a run. */
export function noteStart(runId: string, request: StartRequest): void {
  publish({ ...snapshot, lastStart: { runId, request } });
}

/** The operator has read how the last run failed. */
export function dismissFailure(): void {
  if (snapshot.lastRunEnded !== null) publish({ ...snapshot, failureSeen: endOf(snapshot.lastRunEnded) });
}

/** Which end of a run. The time too: run ids start again with the backend. */
export const endOf = ({ runId, endedAt }: NonNullable<SessionSnapshot["lastRunEnded"]>): string => `${runId} ${endedAt}`;

/** The operator has read which run was cut off. */
export function dismissCutOff(): void {
  if (snapshot.runs.cutOff !== null) publish({ ...snapshot, runs: { ...snapshot.runs, cutOff: null } });
}

/** The run the pending prompt belongs to, for an answer to name. */
export function promptRunId(promptId: string): string | null {
  const status = snapshot.status;
  return status?.pending_prompt?.prompt_id === promptId ? status.run_id : null;
}

export function setStatus(incoming: SessionStatus): void {
  const status = withoutAnsweredPrompt(incoming);
  // After a reload the events that named the instrument are gone; the backend
  // remembers the last one it saw. Only fills a gap: a live event or an
  // Identify is newer than any status that was in flight. Unless a simulated
  // one has taken its place or gone: then what was seen is not what is there.
  const swapped = snapshot.status !== null && snapshot.status.simulated !== status.simulated;
  const instrument = swapped ? status.instrument : (snapshot.instrument ?? status.instrument);
  publish({
    ...snapshot,
    status,
    instrument,
    outputOffAt: swapped ? null : snapshot.outputOffAt,
    backendReachable: true,
    runStartedBy: status.started_by,
    runs: statusSeen(snapshot.runs, status),
  });
}

export function setBackendReachable(reachable: boolean): void {
  if (snapshot.backendReachable === reachable) return;
  publish({ ...snapshot, backendReachable: reachable, runs: reachable ? snapshot.runs : contactLost(snapshot.runs) });
}

export function setConnected(connected: boolean): void {
  if (snapshot.connected === connected) return;
  publish({ ...snapshot, connected, runs: connected ? snapshot.runs : contactLost(snapshot.runs) });
}

export function setGap(gap: boolean): void {
  if (snapshot.gap !== gap) publish({ ...snapshot, gap });
}

/** An Identify from the settings dialog is as good a sighting of the
 *  instrument as a run connecting to it, and the run bar shows either. */
export function setIdentifiedInstrument(info: InstrumentInfo): void {
  publish({ ...snapshot, instrument: info });
}

function logged(entry: LogEntry): Pick<SessionSnapshot, "log" | "warnings"> {
  return { log: withLine(snapshot.log, entry), warnings: withWarning(snapshot.warnings, entry, warningsSeen) };
}

/** The log codes with which a run says that it is turning its output on: to
 *  measure, to sweep, and to find a four-point current. */
const ENERGIZING: ReadonlySet<string> = new Set(["starting", "sweep_started", "autoselect_probing"]);

/** The run that has its output on, after this event. A van der Pauw run turns
 *  it on when a wiring is answered for. */
function energizedAfter(event: AnyEvent, current: string | null): string | null {
  const runId = event.run_id ?? null;
  if (event.type === "log" && ENERGIZING.has(event.payload.code)) return runId;
  if (event.type === "prompt_resolved" && event.payload.choice === "proceed") return runId;
  return current;
}

/** Fold one event into the snapshot. Samples are handled elsewhere. */
export function applyEvent(event: AnyEvent): void {
  const energizedRun = energizedAfter(event, snapshot.energizedRun);
  if (energizedRun !== snapshot.energizedRun) publish({ ...snapshot, energizedRun });
  switch (event.type) {
    case "log":
      // The per-sample "Running …" line is the readout's job; in the log it
      // is noise that scrolls everything else away.
      if (event.payload.code === "progress") return;
      publish({
        ...snapshot,
        ...logged({ seq: event.seq, t: event.t, level: "info", ...event.payload }),
        // Identify says this once the instrument has confirmed it.
        outputOffAt: event.payload.code === "output_off_recovered" ? event.t * 1000 : snapshot.outputOffAt,
      });
      return;
    case "error": {
      const { code, message, fatal, diagnosis = null } = event.payload;
      const entry: LogEntry = { seq: event.seq, t: event.t, level: "error", code, message };
      // One that ends the run is said with the end of the run.
      if (fatal === false) publish({ ...snapshot, ...logged(entry) });
      else publish({ ...snapshot, log: withLine(snapshot.log, entry), runError: { message, diagnosis } });
      return;
    }
    case "file_opened":
      // The status names the file too, up to a poll later; a backend that
      // dies in between would take the name with it.
      publish({ ...snapshot, runs: fileOpened(snapshot.runs, event.run_id ?? null, event.payload.path) });
      return;
    case "instrument_connected":
      publish({
        ...snapshot,
        instrument: { max_source_v: null, max_source_i: null, max_power_w: null, ...event.payload },
        connectedRun: event.run_id ?? null,
      });
      return;
    case "run_started":
      publish({
        ...snapshot,
        lastRunEnded: null,
        runError: null,
        warnings: [],
        gap: false,
        runStartedBy: event.payload.started_by ?? null,
        runSettings: { runId: event.run_id ?? null, settings: event.payload.settings ?? {} },
        runs: runStarted(snapshot.runs, {
          runId: event.run_id ?? "",
          mode: event.payload.mode as Mode,
          sample: event.payload.sample_name,
          user: event.payload.username,
          settings: event.payload.settings ?? {},
        }),
        fppSelectedCurrent: null,
      });
      return;
    case "fpp_current_selected":
      publish({ ...snapshot, fppSelectedCurrent: { runId: event.run_id ?? null, currentA: event.payload.current_a } });
      return;
    case "run_ended": {
      const { output_verified: verified } = event.payload;
      // A run that never reached the instrument has read nothing back, though
      // it ends with output_verified true.
      const readOff = verified !== false && snapshot.connectedRun === (event.run_id ?? null);
      publish({
        ...snapshot,
        lastRunEnded: {
          runId: event.run_id ?? null,
          endedAt: event.t,
          reason: event.payload.reason,
          ok: event.payload.ok ?? true,
          path: event.payload.path ?? null,
          durationS: event.payload.duration_s ?? null,
          samples: event.payload.samples ?? null,
          error: event.payload.ok === false ? (snapshot.runError?.message ?? null) : null,
          diagnosis: event.payload.ok === false ? (snapshot.runError?.diagnosis ?? null) : null,
          outputOff: readOff,
        },
        runs: runEnded(snapshot.runs, event.run_id ?? null),
        outputOffAt: readOff ? event.t * 1000 : verified === false ? null : snapshot.outputOffAt,
      });
      return;
    }
    case "prompt_resolved":
      markPromptAnswered(event.payload.prompt_id);
      return;
    default:
      return;
  }
}

/** The operator has read what the run warned of. */
export function seeWarnings(): void {
  for (const entry of snapshot.warnings) warningsSeen.add(warningText(entry));
  store(WARNINGS_KEY, JSON.stringify([...warningsSeen]));
  publish({ ...snapshot, warnings: [] });
}

/** The operator has checked the front panel while nobody could be told. */
export function noteSeenOff(at: number | null): void {
  if (snapshot.seenOffAt !== at) publish({ ...snapshot, seenOffAt: at });
}

/** The measurement settings of the run going in a mode, whoever started it:
 *  what the settings panel shows for as long as it goes. Null for no such
 *  run, or one whose start this window did not see. */
export function runPanelSettings(
  session: Pick<SessionSnapshot, "status" | "runs">,
  mode: Mode,
): Record<string, unknown> | null {
  const { status, runs } = session;
  if (!runGoing(status) || runs.going?.mode !== mode || runs.going.runId !== status?.run_id) return null;
  const measurement = runs.going.settings?.measurement;
  return typeof measurement === "object" && measurement !== null ? (measurement as Record<string, unknown>) : null;
}

/** The source current the finder chose for the four-point run going now;
 *  null in any other mode, with no run, or before it has chosen. The panel
 *  shows it in place of the current the probe started at. */
export function selectedSourceCurrent(
  session: Pick<SessionSnapshot, "status" | "fppSelectedCurrent">,
  mode: Mode,
): number | null {
  const { status, fppSelectedCurrent } = session;
  if (mode !== "four_point" || status === null || status.state === "idle" || status.mode !== mode) return null;
  if (fppSelectedCurrent === null || fppSelectedCurrent.runId !== status.run_id) return null;
  return fppSelectedCurrent.currentA;
}
