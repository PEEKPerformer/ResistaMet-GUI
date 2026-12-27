import { test } from "node:test";
import assert from "node:assert/strict";
import type { SessionStatus } from "../generated/session.ts";
import { NO_RUNS, contactLost, fileOpened, readRuns, restarted, runEnded, runStarted, showsCutOff, statusSeen, type Runs } from "./runRecord.ts";

const FILE = "/data/ada/1799_film-3.csv";

function status(over: Partial<SessionStatus> = {}): SessionStatus {
  return { state: "running", run_id: "run-3", mode: "source_v", test: null, path: FILE, instrument: null, instrument_state: null, last_seq: 0, pending_prompt: null, started_by: "ui", simulated: false, practice: false, ...over };
}

/** A process that has just started: nothing run yet. */
const FRESH = status({ state: "idle", run_id: null, mode: null, path: null, started_by: null });

const started = { runId: "run-3", mode: "source_v" as const, sample: "film 3", user: "ada", settings: { measurement: { vsource_voltage: 5 } } };
const going = (): Runs => statusSeen(runStarted(NO_RUNS, started), status());

test("a run is remembered with its sample, settings and file while it goes", () => {
  assert.deepEqual(going().going, { ...started, path: FILE });
  assert.equal(runEnded(going(), "run-3").going, null);
  // Another run's end is not this one's.
  assert.notEqual(runEnded(going(), "run-2").going, null);
});

test("a new backend process means the run was cut off, and its file is known", () => {
  const runs = statusSeen(contactLost(going()), FRESH);
  assert.equal(runs.going, null);
  assert.equal(runs.cutOff?.sample, "film 3");
  assert.equal(runs.cutOff?.path, FILE);
});

test("the file is known from the moment it is opened, not from the next status", () => {
  const opened = fileOpened(runStarted(NO_RUNS, started), "run-3", FILE);
  assert.equal(statusSeen(contactLost(opened), FRESH).cutOff?.path, FILE);
  assert.equal(fileOpened(opened, "run-2", "/other.csv").going?.path, FILE);
});

test("the same is told by the event stream before any status", () => {
  assert.equal(restarted(going()).cutOff?.path, FILE);
  assert.equal(restarted(NO_RUNS).cutOff, null);
});

test("the readings left on screen are the cut-off run's until another run replaces them", () => {
  const runs = restarted(going());
  assert.equal(showsCutOff(runs, "source_v", false), true);
  assert.equal(showsCutOff(runs, "resistance", false), false);
  assert.equal(showsCutOff(runs, "source_v", true), false);
  assert.equal(showsCutOff(runStarted(runs, { ...started, runId: "run-1" }), "source_v", false), false);
});

test("a run that went on while the backend was out of reach is still going", () => {
  const runs = statusSeen(contactLost(going()), status({ state: "paused" }));
  assert.equal(runs.going?.runId, "run-3");
  assert.equal(runs.cutOff, null);
});

test("a run that ended while the backend was out of reach was not cut off", () => {
  assert.deepEqual(statusSeen(contactLost(going()), status({ state: "idle" })), NO_RUNS);
  // Nor if the same process has since started another.
  const later = statusSeen(contactLost(going()), status({ run_id: "run-4", path: "/data/ada/2.csv" }));
  assert.equal(later.cutOff, null);
  assert.equal(later.going?.runId, "run-4");
});

test("a new process whose run has the same id is told by the file", () => {
  // Run ids start again with the process.
  const first = statusSeen(runStarted(NO_RUNS, { ...started, runId: "run-1" }), status({ run_id: "run-1" }));
  const runs = statusSeen(contactLost(first), status({ run_id: "run-1", path: "/data/ada/other.csv" }));
  assert.equal(runs.cutOff?.path, FILE);
  assert.equal(runs.going?.path, "/data/ada/other.csv");
});

test("a status sent before the run began does not cut it off", () => {
  // The poll was out when Start was pressed, and its answer comes last.
  const runs = statusSeen(runStarted(NO_RUNS, started), FRESH);
  assert.equal(runs.going?.runId, "run-3");
  assert.equal(runs.cutOff, null);
});

test("a run first seen in a status is remembered without what only its start said", () => {
  const { going: seen } = statusSeen(NO_RUNS, status());
  assert.deepEqual(seen, { runId: "run-3", mode: "source_v", sample: null, user: null, settings: null, path: FILE });
});

test("the start of a run fills in what the status could not say", () => {
  const { going: seen } = runStarted(statusSeen(NO_RUNS, status()), started);
  assert.equal(seen?.sample, "film 3");
  assert.equal(seen?.path, FILE);
});

test("what was stored is doubted until the backend confirms it", () => {
  const stored = JSON.stringify(going());
  assert.equal(statusSeen(readRuns(stored), FRESH).cutOff?.path, FILE);
  assert.equal(statusSeen(readRuns(stored), status()).going?.sample, "film 3");
  for (const junk of [null, "", "{", "[]", '{"going":7}', '{"going":{"runId":"run-1"}}']) {
    assert.deepEqual(statusSeen(readRuns(junk), FRESH), NO_RUNS, String(junk));
  }
});
