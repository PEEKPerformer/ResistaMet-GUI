// The session as the UI sees it: status from the backend, plus what the event
// stream has told us since. One store, read through useSyncExternalStore, so
// every panel agrees on the run state without prop threading.
//
// High-rate data (samples) does not live here. React re-rendering on every
// sample at 50 Hz is exactly the thing to avoid; the plot keeps its own
// buffers (see state/samples.ts) and re-renders on a timer. This store only
// changes when something a panel shows changes.

import { useSyncExternalStore } from "react";
import type { AnyEvent, LogPayload } from "../generated/events";
import type { Mode } from "../generated/settings";
import type { InstrumentInfo, SessionStatus } from "../lib/api";
import { NO_RUNS, contactLost, fileOpened, readRuns, restarted, runEnded, runStarted, statusSeen, type Runs } from "../lib/runRecord.ts";
import { runGoing } from "../lib/runState.ts";

export interface LogLine {
  seq: number;
  t: number;
  level: LogPayload["level"] | "error";
  code: string;
  message: string;
}

export interface InstrumentState {
  address: string;
  idn: string;
  model: string;
  maxSourceV: number | null;
  maxSourceI: number | null;
  maxPowerW: number | null;
}

export interface SessionSnapshot {
  status: SessionStatus | null;
  connected: boolean;
  /** Whether the last status request was answered; null before the first. */
  backendReachable: boolean | null;
  instrument: InstrumentState | null;
  /** How the last run ended, kept until the next one starts. Duration and
   *  sample count are null when the backend did not report them. */
  lastRunEnded: {
    reason: string;
    ok: boolean;
    path: string | null;
    durationS: number | null;
    samples: number | null;
    /** What went wrong, in the backend's words; null when nothing did. */
    error: string | null;
  } | null;
  /** The error that is ending the run that is going. */
  runError: string | null;
  log: LogLine[];
  gap: boolean;
  /** The last run could not confirm the instrument output is off, so the
   *  source may still be driving the sample. Stays until the operator
   *  dismisses it or the backend reports the output off or reconnects. */
  outputUnverified: boolean;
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

const MAX_LOG_LINES = 500;

/** Kept over a reload, which is how the window comes back after the shell has
 *  restarted a dead backend, and not over a restart of the app. */
const RUNS_KEY = "resistamet.runs";

function loadRuns(): Runs {
  try {
    return readRuns(sessionStorage.getItem(RUNS_KEY));
  } catch {
    return NO_RUNS;
  }
}

const kept = loadRuns();

let snapshot: SessionSnapshot = {
  status: null,
  connected: false,
  backendReachable: null,
  instrument: null,
  lastRunEnded: null,
  runError: null,
  log: [],
  gap: false,
  outputUnverified: kept.cutOff !== null,
  runStartedBy: null,
  runs: kept,
  runSettings: null,
  fppSelectedCurrent: null,
};

const listeners = new Set<() => void>();

function publish(next: SessionSnapshot): void {
  if (next.runs !== snapshot.runs) {
    try {
      sessionStorage.setItem(RUNS_KEY, JSON.stringify(next.runs));
    } catch {
      // storage unavailable: a run cut off while the page reloads goes unnamed
    }
  }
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
  publish(withRuns({ ...snapshot, lastRunEnded: null, gap: false, runSettings: null, fppSelectedCurrent: null }, restarted(snapshot.runs)));
}

/** A run whose backend died under it did not turn its output off in order. */
function withRuns(next: SessionSnapshot, runs: Runs): SessionSnapshot {
  const cutOffNow = runs.cutOff !== null && runs.cutOff !== snapshot.runs.cutOff;
  return { ...next, runs, outputUnverified: cutOffNow || next.outputUnverified };
}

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
  // Identify is newer than any status that was in flight.
  const instrument =
    snapshot.instrument === null && status.instrument !== null
      ? instrumentState(status.instrument)
      : snapshot.instrument;
  publish(
    withRuns({ ...snapshot, status, instrument, backendReachable: true, runStartedBy: status.started_by }, statusSeen(snapshot.runs, status)),
  );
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
 *  instrument as a run connecting to it, and the header badge shows either. */
export function setIdentifiedInstrument(info: InstrumentInfo): void {
  publish({ ...snapshot, instrument: instrumentState(info) });
}

function instrumentState(info: InstrumentInfo): InstrumentState {
  return {
    address: info.address,
    idn: info.idn,
    model: info.model ?? "?",
    maxSourceV: info.max_source_v,
    maxSourceI: info.max_source_i,
    maxPowerW: info.max_power_w,
  };
}

function appendLog(line: LogLine): LogLine[] {
  const log = snapshot.log.length >= MAX_LOG_LINES ? snapshot.log.slice(-MAX_LOG_LINES + 1) : snapshot.log.slice();
  log.push(line);
  return log;
}

/** What a log code says about the instrument output: the run could not
 *  confirm it off, the backend has since turned it off, or nothing. */
function outputUnverifiedAfter(code: string, current: boolean): boolean {
  if (code === "output_unverified") return true;
  if (code === "output_off_recovered") return false;
  return current;
}

/** Fold one event into the snapshot. Samples are handled elsewhere. */
export function applyEvent(event: AnyEvent): void {
  switch (event.type) {
    case "log":
      // The per-sample "Running …" line is the readout's job; in the log it
      // is noise that scrolls everything else away.
      if (event.payload.code === "progress") return;
      publish({
        ...snapshot,
        log: appendLog({
          seq: event.seq,
          t: event.t,
          level: event.payload.level,
          code: event.payload.code,
          message: event.payload.message,
        }),
        outputUnverified: outputUnverifiedAfter(event.payload.code, snapshot.outputUnverified),
      });
      return;
    case "error":
      publish({
        ...snapshot,
        log: appendLog({
          seq: event.seq,
          t: event.t,
          level: "error",
          code: event.payload.code,
          message: event.payload.message,
        }),
        runError: event.payload.fatal === false ? snapshot.runError : event.payload.message,
      });
      return;
    case "file_opened":
      // The status names the file too, up to a poll later; a backend that
      // dies in between would take the name with it.
      publish({ ...snapshot, runs: fileOpened(snapshot.runs, event.run_id ?? null, event.payload.path) });
      return;
    case "instrument_connected":
      publish({
        ...snapshot,
        instrument: {
          address: event.payload.address,
          idn: event.payload.idn,
          model: event.payload.model,
          maxSourceV: event.payload.max_source_v ?? null,
          maxSourceI: event.payload.max_source_i ?? null,
          maxPowerW: event.payload.max_power_w ?? null,
        },
        // A run that reconnected resets the instrument before it configures
        // anything, and that reset leaves the output off.
        outputUnverified: false,
      });
      return;
    case "run_started":
      publish({
        ...snapshot,
        lastRunEnded: null,
        runError: null,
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
    case "run_ended":
      publish({
        ...snapshot,
        lastRunEnded: {
          reason: event.payload.reason,
          ok: event.payload.ok ?? true,
          path: event.payload.path ?? null,
          durationS: event.payload.duration_s ?? null,
          samples: event.payload.samples ?? null,
          error: event.payload.ok === false ? snapshot.runError : null,
        },
        runs: runEnded(snapshot.runs, event.run_id ?? null),
        outputUnverified: event.payload.output_verified === false ? true : snapshot.outputUnverified,
      });
      return;
    case "prompt_resolved":
      markPromptAnswered(event.payload.prompt_id);
      return;
    default:
      return;
  }
}

export function clearLog(): void {
  publish({ ...snapshot, log: [] });
}

/** The operator has checked the front panel. */
export function dismissOutputNotice(): void {
  if (snapshot.outputUnverified) publish({ ...snapshot, outputUnverified: false });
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
