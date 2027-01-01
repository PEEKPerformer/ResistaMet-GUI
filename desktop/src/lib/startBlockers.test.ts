import { test } from "node:test";
import assert from "node:assert/strict";
import type { Resolved } from "./api.ts";
import { startBlockers, type StartFacts } from "./startBlockers.ts";

function resolved(over: Partial<Resolved> = {}): Resolved {
  return { settings: {}, derived: {}, ok: true, issues: [], warnings: [], hazard: null, self_test_found: null, ...over };
}

const READY: StartFacts = {
  mode: "sweep",
  asking: false,
  measuringLeads: false,
  reachable: true,
  session: { state: "idle", mode: null },
  address: "GPIB0::24::INSTR",
  username: "ada",
  sampleName: "film 3",
  check: { state: "answered", resolved: resolved() },
  changed: false,
  retryCheck: () => undefined,
  refused: [],
};

const texts = (over: Partial<StartFacts>) => startBlockers({ ...READY, ...over }).map((b) => b.text);

test("nothing stands in the way of a named sample, an operator and settings the backend accepts", () => {
  assert.deepEqual(startBlockers(READY), []);
});

test("each thing that keeps Start off says so", () => {
  assert.deepEqual(texts({ session: { state: "idle", mode: null, in_use_elsewhere: { address: "GPIB0::24::INSTR", program: null, output_on: true } } }), ["Another ResistaMet is using the instrument."]);
  assert.deepEqual(texts({ sampleName: "  " }), ["Name the sample."]);
  assert.deepEqual(texts({ username: null }), ["Choose the operator."]);
  assert.deepEqual(texts({ check: { state: "waiting" } }), ["The settings are being checked."]);
  // An answer about the number before is none about this one.
  assert.deepEqual(texts({ changed: true }), ["The settings are being checked."]);
  // The mode of an identify is the last run's; no run of it is going.
  assert.deepEqual(texts({ session: { state: "identifying", mode: "sweep" } }), ["The instrument is being identified."]);
  // Known here before the backend's state is.
  assert.deepEqual(texts({ asking: true }), ["The instrument is being identified."]);
  assert.deepEqual(texts({ session: { state: "nulling", mode: "sweep" } }), ["The leads are being measured."]);
  assert.deepEqual(texts({ measuringLeads: true }), ["The leads are being measured."]);
  assert.deepEqual(texts({ reachable: null }), ["The measurement backend has not answered yet."]);
  assert.deepEqual(texts({ session: { state: "paused", mode: "sweep" } }), ["The I-V sweep run has to end first."]);
  const check = { id: "iv_contact_check", title: "I-V / contact check", version: 1 };
  assert.deepEqual(texts({ session: { state: "running", mode: "sweep", test: check } }), ["The I-V / contact check run has to end first."]);
});

test("another ResistaMet is in the way at its own address only", () => {
  // Two instruments on one PC: this one was moved from the first to the second.
  const session = { state: "idle", mode: null, in_use_elsewhere: { address: "GPIB0::24::INSTR", program: null, output_on: true } } as const;
  assert.deepEqual(texts({ session, address: "GPIB0::25::INSTR" }), []);
  // Before the settings are read there is no other address to go by.
  assert.deepEqual(texts({ session, address: null }), ["Another ResistaMet is using the instrument."]);
});

test("a backend that is gone or a run in the way is the one thing to say", () => {
  // The rest cannot be put right, or is not known, until that is over.
  assert.deepEqual(texts({ reachable: false, sampleName: "", check: { state: "waiting" } }), ["The measurement backend is not answering."]);
  assert.deepEqual(texts({ session: { state: "awaiting_prompt", mode: "vdp" }, sampleName: "" }), ["The van der Pauw run has to end first."]);
});

test("a check that failed gives its reason and can be made again", () => {
  let asked = 0;
  const [blocker] = startBlockers({
    ...READY,
    check: { state: "failed", reason: "The backend did not answer in time." },
    retryCheck: () => (asked += 1),
  });
  assert.equal(blocker?.text, "The settings could not be checked. The backend did not answer in time.");
  blocker?.retry?.();
  assert.equal(asked, 1);
});

test("every reason is given at once, not one after another", () => {
  assert.equal(texts({ sampleName: "", username: null }).length, 2);
});

test("text a field refused keeps Start off although the value behind it is fine", () => {
  assert.deepEqual(texts({ refused: [{ label: "Stop", reason: "Not a number in V" }] }), ["Stop: Not a number in V"]);
});

test("every setting the backend refuses is listed, the ones the tab has no field for too", () => {
  const issues: Resolved["issues"] = [
    { key: "sweep_step", message: "Input should be greater than 0", severity: "error" },
    { key: "aux_log_enabled", message: "not available for this mode", severity: "error" },
    { key: "nplc", message: "said, not refused", severity: "warning" },
  ];
  assert.deepEqual(texts({ check: { state: "answered", resolved: resolved({ ok: false, issues }) } }), [
    "Step: must be more than 0",
    "Settings ▸ Aux sensor ▸ Log the aux sensor: not available for this mode",
  ]);
});

test("a reply that is not ok keeps Start off even if it names no issue", () => {
  assert.equal(texts({ check: { state: "answered", resolved: resolved({ ok: false }) } }).length, 1);
});
