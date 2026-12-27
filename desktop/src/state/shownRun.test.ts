import { test } from "node:test";
import assert from "node:assert/strict";
import type { AnyEvent, Event } from "../generated/events.ts";
import { nameOn } from "../lib/uiState.ts";
import { applyRunFacts } from "./runFacts.ts";
import { getSeries, resetSamples } from "./samples.ts";
import { applyEvent } from "./session.ts";
import { operatorChanged, sampleEnded, sampleStarted } from "./shownRun.ts";
import { applySweep, getSweep, resetSweep } from "./sweep.ts";
import { getUi, setSampleName } from "./ui.ts";
import { applyVdp, getVdp, resetVdp } from "./vdp.ts";

/** Ana's sweep and van der Pauw result, as the end of her runs left them. */
function anasRuns(): void {
  resetSamples("sweep", "run-1");
  resetSweep("run-1");
  resetVdp("run-1");
  applySweep({ type: "sweep_segment", run_id: "run-1", payload: { voltages: [0, 1], currents: [0, 0.01], compliance: ["OK", "OK"] } } as unknown as Event<"sweep_segment">);
  applyVdp({ type: "vdp_result", run_id: "run-1", payload: { sheet_resistance: 45 } } as unknown as Event<"vdp_result">);
}

const shown = () => [getSeries().runId, getSweep().legs.length, getVdp().result !== null];

test("another operator does not see the last one's curves", () => {
  anasRuns();
  operatorChanged("Ana", "Ben", "idle");
  assert.deepEqual(shown(), [null, 0, false]);
});

test("a run that is going stays on screen, and so does one's own", () => {
  anasRuns();
  operatorChanged("Ana", "Ben", "running");
  operatorChanged("Ana", "Ana", "idle");
  operatorChanged(null, "Ana", "idle"); // the window has just learnt who it is
  assert.deepEqual(shown(), ["run-1", 1, true]);
});

/** What the screen offers after a run of film 1 that said this and ended. */
function after(type: string, payload: object, ok = true): string {
  const event = (kind: string, said: object) => ({ type: kind, run_id: "run-7", payload: said }) as unknown as AnyEvent;
  setSampleName("film 1");
  resetSamples(null, "run-7");
  resetSweep("run-7");
  resetVdp("run-7");
  sampleStarted("run-7", "resistance", "film 1");
  for (const one of [event("run_started", {}), event(type, payload)]) [applyRunFacts, applySweep, applyVdp].forEach((apply) => apply(one));
  sampleEnded({ runId: "run-7", ok });
  return nameOn(getUi(), "resistance");
}

test("a run whose result stands has measured its sample", () => {
  assert.equal(after("statistics", { n: 3 }), "film 2");
  assert.equal(after("sweep_result", { forward: { n: 21 }, reverse: null, pooled: {} }), "film 2");
  // A diode's legs differ, and it has been swept all the same.
  assert.equal(after("sweep_result", { forward: { n: 0 }, reverse: { n: 9 }, pooled: null }), "film 2");
  assert.equal(after("vdp_result", { valid: true }), "film 2");
  assert.equal(after("test_result", { valid: true, value: 0 }), "film 2");
});

test("one that failed, was at the limit throughout or has no valid result has not", () => {
  assert.equal(after("statistics", { n: 3 }, false), "film 1");
  assert.equal(after("statistics", { n: 0 }), "film 1");
  assert.equal(after("log", {}), "film 1");
  assert.equal(after("sweep_result", { forward: { n: 0 }, reverse: null, pooled: { n: 0 } }), "film 1");
  assert.equal(after("vdp_result", { valid: false }), "film 1");
  assert.equal(after("test_result", { valid: false, value: 1 }), "film 1");
  assert.equal(after("test_result", { valid: true, value: null }), "film 1");
});

test("a run that is over before its start is answered counts all the same, and no other does", () => {
  const event = (kind: string, said: object) => ({ type: kind, run_id: "run-9", payload: said }) as unknown as AnyEvent;
  for (const [answered, offered] of [["run-9", "film 2"], ["run-10", "film 1"]] as const) {
    setSampleName("film 1");
    resetSamples(null, "run-9");
    applyRunFacts(event("statistics", { n: 3 }));
    sampleEnded({ runId: "run-9", ok: true });
    applyEvent(event("run_ended", {}));
    sampleStarted(answered, "resistance", "film 1");
    assert.equal(nameOn(getUi(), "resistance"), offered);
  }
});
