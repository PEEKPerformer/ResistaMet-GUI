import { test } from "node:test";
import assert from "node:assert/strict";
import {
  applyEvent,
  dismissCutOff,
  getSessionSnapshot,
  backendRestarted,
  markPromptAnswered,
  promptRunId,
  runPanelSettings,
  selectedSourceCurrent,
  setBackendReachable,
  setConnected,
  setIdentifiedInstrument,
  setStatus,
} from "./session.ts";
import type { SessionStatus } from "../generated/session.ts";
import type { AnyEvent } from "../generated/events.ts";

function awaiting(promptId: string, runId = "run-1"): SessionStatus {
  return {
    instrument: null, instrument_state: null,
    last_seq: 5,
    mode: "vdp",
    path: null,
    pending_prompt: { detail: {}, kind: "vdp_geometry", options: ["proceed", "abort"], prompt_id: promptId, requires_human: true },
    run_id: runId,
    started_by: null,
    state: "awaiting_prompt",
    test: null,
  simulated: false,
  practice: false,
  };
}

test("an answered prompt is gone at once, and a status still in flight cannot bring it back", () => {
  setStatus(awaiting("run-1:vdp_geometry-1"));
  assert.equal(getSessionSnapshot().status?.pending_prompt?.prompt_id, "run-1:vdp_geometry-1");
  markPromptAnswered("run-1:vdp_geometry-1");
  assert.equal(getSessionSnapshot().status?.pending_prompt, null);
  // The poll that was sent before the answer lands after it.
  setStatus(awaiting("run-1:vdp_geometry-1"));
  assert.equal(getSessionSnapshot().status?.pending_prompt, null);
  // The next geometry's prompt is a different one and shows.
  setStatus(awaiting("run-1:vdp_geometry-2"));
  assert.equal(getSessionSnapshot().status?.pending_prompt?.prompt_id, "run-1:vdp_geometry-2");
});

test("prompt_resolved from the stream retires the prompt whoever answered it", () => {
  setStatus(awaiting("run-1:safety_voltage_ack-3"));
  const resolved = {
    type: "prompt_resolved", seq: 9, t: 0, run_id: "run-1", v: 1,
    payload: { prompt_id: "run-1:safety_voltage_ack-3", choice: "proceed" },
  } as unknown as AnyEvent;
  applyEvent(resolved);
  assert.equal(getSessionSnapshot().status?.pending_prompt, null);
});

test("an answer names the run its prompt belongs to", () => {
  setStatus(awaiting("run-4:vdp_geometry-1", "run-4"));
  assert.equal(promptRunId("run-4:vdp_geometry-1"), "run-4");
  assert.equal(promptRunId("some-other-prompt"), null);
});

function logEvent(code: string, level = "warning", runId: string | null = "run-1", seq = 20): AnyEvent {
  return { type: "log", seq, t: 0, run_id: runId, v: 1, payload: { level, code, message: code } } as unknown as AnyEvent;
}

function runEnded(payload: Record<string, unknown>, seq = 30): AnyEvent {
  return { type: "run_ended", seq, t: 0, run_id: "run-1", v: 1, payload: { reason: "read_error", ...payload } } as unknown as AnyEvent;
}

const connected = {
  type: "instrument_connected", seq: 3, t: 0, run_id: "run-2", v: 1,
  payload: { address: "GPIB0::24::INSTR", idn: "KEITHLEY,2420,x,y", model: "2420" },
} as unknown as AnyEvent;

test("the backend turning an output off that was in doubt counts as read back, from identify too (no run id)", () => {
  backendRestarted();
  applyEvent(logEvent("cleanup"));
  assert.equal(getSessionSnapshot().outputOffAt, null);
  applyEvent({ ...logEvent("output_off_recovered", "info", null, 1), t: 1650 } as AnyEvent);
  assert.equal(getSessionSnapshot().outputOffAt, 1_650_000);
});

test("a run that resets an output left on has not read it back off", () => {
  backendRestarted();
  applyEvent(logEvent("output_off_recovered", "info", "run-1"));
  assert.equal(getSessionSnapshot().outputOffAt, null);
});

test("a run that could not confirm its output off takes back what was read before it", () => {
  applyEvent(connected);
  applyEvent({ ...runEnded({ output_verified: true }), run_id: "run-2" } as AnyEvent);
  assert.notEqual(getSessionSnapshot().outputOffAt, null);
  applyEvent(runEnded({ ok: false, output_verified: false }));
  assert.equal(getSessionSnapshot().outputOffAt, null);
});

function runStarted(startedBy: string | null | undefined, runId = "run-5"): AnyEvent {
  const payload: Record<string, unknown> = { mode: "source_v", sample_name: "s", username: "alice", settings: {}, started_at: 0 };
  if (startedBy !== undefined) payload.started_by = startedBy;
  return { type: "run_started", seq: 1, t: 0, run_id: runId, v: 1, payload } as unknown as AnyEvent;
}

test("run_started says who started the run, and the next run says again", () => {
  applyEvent(runStarted("agent"));
  assert.equal(getSessionSnapshot().runStartedBy, "agent");
  applyEvent(runStarted("ui", "run-6"));
  assert.equal(getSessionSnapshot().runStartedBy, "ui");
  // A backend from before the field, or a run started without the API.
  applyEvent(runStarted(undefined, "run-7"));
  assert.equal(getSessionSnapshot().runStartedBy, null);
});

test("after a reload the status says who started the run", () => {
  applyEvent(runStarted(null));
  setStatus({ ...awaiting("run-8:safety_voltage_ack-1", "run-8"), started_by: "agent" });
  assert.equal(getSessionSnapshot().runStartedBy, "agent");
  setStatus({ ...awaiting("run-9:safety_voltage_ack-1", "run-9"), started_by: null });
  assert.equal(getSessionSnapshot().runStartedBy, null);
});

const AGENT_MEASUREMENT = { res_auto_range: false, res_test_current: 1e-3, nplc: 10 };

function runStartedWith(runId: string, startedBy: string | null): AnyEvent {
  const payload = {
    mode: "resistance", sample_name: "s", username: "alice", started_at: 0, started_by: startedBy,
    settings: { measurement: AGENT_MEASUREMENT, file: { data_directory: "x" }, started_by: startedBy },
  };
  return { type: "run_started", seq: 1, t: 0, run_id: runId, v: 1, payload } as unknown as AnyEvent;
}

function runningStatus(runId: string, startedBy: string | null, state: SessionStatus["state"] = "running"): SessionStatus {
  return {
    instrument: null, instrument_state: null, last_seq: 2, mode: "resistance", path: null, pending_prompt: null,
    run_id: runId, started_by: startedBy, state, test: null, simulated: false, practice: false,
  };
}

test("a run that failed ends with the error that ended it, and the next one without", () => {
  const error = (message: string, fatal: boolean): AnyEvent =>
    ({ type: "error", seq: 40, t: 0, run_id: "run-1", v: 1, payload: { code: "x", source: "smu", message, fatal } }) as unknown as AnyEvent;
  applyEvent(runStartedWith("run-1", "ui"));
  applyEvent(error("A sweep of 10001 points is more than the instrument's 2500.", true));
  applyEvent(error("Aux sensor lost.", false));
  applyEvent(runEnded({ ok: false, reason: "configure_failed", path: "/d/a.csv" }));
  assert.equal(getSessionSnapshot().lastRunEnded?.error, "A sweep of 10001 points is more than the instrument's 2500.");

  applyEvent(runStartedWith("run-1", "ui"));
  applyEvent(runEnded({ ok: true, reason: "user_stop" }));
  assert.equal(getSessionSnapshot().lastRunEnded?.error, null);
});

test("a backend that dies under a run leaves its name and its file", () => {
  applyEvent(runStartedWith("run-3", "ui"));
  setStatus({ ...runningStatus("run-3", "ui"), path: "/data/alice/s.csv" });
  setConnected(false);
  setBackendReachable(false);
  assert.equal(getSessionSnapshot().runs.going?.sample, "s");

  setStatus({ ...runningStatus("run-3", null, "idle"), mode: null, run_id: null });
  assert.equal(getSessionSnapshot().runs.going, null);
  assert.equal(getSessionSnapshot().runs.cutOff?.path, "/data/alice/s.csv");

  // Read and dismissed, it does not come back with the next status.
  dismissCutOff();
  setStatus({ ...runningStatus("run-3", null, "idle"), mode: null, run_id: null });
  assert.equal(getSessionSnapshot().runs.cutOff, null);
});

test("a run shows its own measurement settings in that mode's panel, whoever started it", () => {
  applyEvent(runStartedWith("run-10", "agent"));
  setStatus(runningStatus("run-10", "agent"));
  assert.deepEqual(runPanelSettings(getSessionSnapshot(), "resistance"), AGENT_MEASUREMENT);
  // Paused, waiting on a prompt or stopping, it is still the run on the bus.
  setStatus(runningStatus("run-10", "agent", "stopping"));
  assert.deepEqual(runPanelSettings(getSessionSnapshot(), "resistance"), AGENT_MEASUREMENT);
  applyEvent(runStartedWith("run-11", null));
  setStatus(runningStatus("run-11", null));
  assert.deepEqual(runPanelSettings(getSessionSnapshot(), "resistance"), AGENT_MEASUREMENT);
});

test("the window's own run does too: the tab may since be another operator's", () => {
  applyEvent(runStartedWith("run-12", "ui"));
  setStatus(runningStatus("run-12", "ui"));
  assert.deepEqual(runPanelSettings(getSessionSnapshot(), "resistance"), AGENT_MEASUREMENT);
});

test("another mode's panel and an ended run show the form", () => {
  applyEvent(runStartedWith("run-13", "agent"));
  setStatus(runningStatus("run-13", "agent"));
  assert.equal(runPanelSettings(getSessionSnapshot(), "source_v"), null);

  setStatus(runningStatus("run-13", "agent", "idle"));
  assert.equal(runPanelSettings(getSessionSnapshot(), "resistance"), null);
});

test("settings announced for another run are not shown as this one's", () => {
  applyEvent(runStartedWith("run-14", "agent"));
  // A reload late in run-15 lost its run_started; run-14's settings are not its.
  setStatus(runningStatus("run-15", "agent"));
  assert.equal(runPanelSettings(getSessionSnapshot(), "resistance"), null);
  // A new backend reuses run ids, so what the old one announced is dropped.
  applyEvent(runStartedWith("run-16", "agent"));
  backendRestarted();
  setStatus(runningStatus("run-16", "agent"));
  assert.equal(runPanelSettings(getSessionSnapshot(), "resistance"), null);
});

function currentSelected(runId: string, currentA: number): AnyEvent {
  const payload = { current_a: currentA, requested_current_a: 1e-3, verdict: "ok", target_sig_figs: 4 };
  return { type: "fpp_current_selected", seq: 3, t: 0, run_id: runId, v: 1, payload } as unknown as AnyEvent;
}

function fourPointStatus(runId: string, state: SessionStatus["state"] = "running"): SessionStatus {
  return { ...runningStatus(runId, "ui", state), mode: "four_point" };
}

test("the current the finder chose is the four-point run's source current while it runs", () => {
  applyEvent(runStartedWith("run-20", "ui"));
  setStatus(fourPointStatus("run-20"));
  assert.equal(selectedSourceCurrent(getSessionSnapshot(), "four_point"), null);
  applyEvent(currentSelected("run-20", 2.5e-4));
  assert.equal(selectedSourceCurrent(getSessionSnapshot(), "four_point"), 2.5e-4);
  assert.equal(selectedSourceCurrent(getSessionSnapshot(), "resistance"), null);
  setStatus(fourPointStatus("run-20", "idle"));
  assert.equal(selectedSourceCurrent(getSessionSnapshot(), "four_point"), null);
});

test("a current chosen for another run is not this run's", () => {
  applyEvent(currentSelected("run-21", 1e-5));
  // The next run has not chosen yet, with or without its run_started seen.
  setStatus(fourPointStatus("run-22"));
  assert.equal(selectedSourceCurrent(getSessionSnapshot(), "four_point"), null);
  setStatus(fourPointStatus("run-21"));
  applyEvent(runStartedWith("run-21", "ui"));
  assert.equal(selectedSourceCurrent(getSessionSnapshot(), "four_point"), null);
  // A new backend reuses run ids.
  applyEvent(currentSelected("run-23", 1e-5));
  backendRestarted();
  setStatus(fourPointStatus("run-23"));
  assert.equal(selectedSourceCurrent(getSessionSnapshot(), "four_point"), null);
});

test("off is known from a run that reached the instrument, not from one that never did", () => {
  backendRestarted();
  const ended = (runId: string, payload: Record<string, unknown>): AnyEvent =>
    ({ type: "run_ended", seq: 30, t: 1700, run_id: runId, v: 1, payload: { reason: "x", ...payload } }) as unknown as AnyEvent;
  // Nothing answered at the address; the backend's output_verified is true all the same.
  applyEvent(ended("run-1", { ok: false, reason: "connect_failed", output_verified: true }));
  assert.equal(getSessionSnapshot().outputOffAt, null);
  applyEvent(connected);
  applyEvent(ended("run-2", { output_verified: true }));
  assert.equal(getSessionSnapshot().outputOffAt, 1_700_000);
});

test("an instrument that was simulated is not taken for the one that is back", () => {
  const simulated = { address: "GPIB0::24::INSTR", idn: "KEITHLEY INSTRUMENTS INC.,MODEL 2420,SIMULATED,C30", model: "2420", max_source_v: 63, max_source_i: 3.15, max_power_w: 66, output: null, diagnosis: null };
  const idle = { ...runningStatus("run-1", "ui", "idle"), simulated: true, practice: true };
  setStatus(idle);
  setIdentifiedInstrument(simulated);
  assert.equal(getSessionSnapshot().instrument?.model, "2420");
  applyEvent({ type: "log", seq: 1, t: 0, run_id: null, v: 1, payload: { level: "info", code: "output_off_recovered", message: "Output turned OFF" } } as unknown as AnyEvent);
  assert.notEqual(getSessionSnapshot().outputOffAt, null);
  // An answer already on its way says nothing new.
  setStatus(idle);
  assert.equal(getSessionSnapshot().instrument?.model, "2420");

  setStatus({ ...idle, simulated: false, practice: false });
  assert.equal(getSessionSnapshot().instrument, null);
  // Nor has anybody read the real one's output.
  assert.equal(getSessionSnapshot().outputOffAt, null);
});

test("off is as the instrument last confirmed it, and not past the next time it is turned on", () => {
  backendRestarted();
  const event = (type: string, t: number, payload: Record<string, unknown>) => applyEvent({ type, seq: t, t, run_id: "run-1", v: 1, payload } as unknown as AnyEvent);
  event("log", 10, { level: "info", code: "output_confirmed_off", message: "" });
  assert.equal(getSessionSnapshot().outputOffAt, 10_000);
  // An answer alone turns nothing on.
  event("prompt_resolved", 11, { prompt_id: "p", choice: "proceed" });
  assert.equal(getSessionSnapshot().outputOffAt, 10_000);
  event("log", 11, { level: "info", code: "geometry_started", message: "" });
  assert.equal(getSessionSnapshot().outputOffAt, null);
  event("log", 12, { level: "info", code: "output_confirmed_off", message: "" });
  assert.equal(getSessionSnapshot().outputOffAt, 12_000);
});
