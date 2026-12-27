import { test } from "node:test";
import assert from "node:assert/strict";
import { circuitReport, describeWiring, forceLook, inOneLine, measuredPath, notesFor, outputWords, senseLook, terminalsReported, wiringDisagrees, wiringWords, type CircuitReport } from "./report.ts";

const reported = (over: Partial<CircuitReport> = {}): CircuitReport => ({ output: "on", wires: 4, terminals: "front", atLimit: false, ...over });

test("the circuit has the wiring the instrument reports, and none before it has", () => {
  const said = { sense: "2-wire", source: "current", measure: ["voltage"], filter: false, terminals: "rear" } as const;
  assert.deepEqual(circuitReport("on", { ...said, measure: [...said.measure] }, false), { output: "on", wires: 2, terminals: "rear", atLimit: false });
  assert.equal(senseLook(circuitReport("on", null, false), 4, false), "asked");
});

test("only a reported output lights the force leads", () => {
  assert.equal(forceLook(reported(), false), "live");
  assert.equal(forceLook(reported({ output: "off" }), false), "open");
  assert.equal(forceLook(reported({ output: "unknown" }), false), "unknown");
});

test("above the touch threshold a lead is banded, also before the output is on, but a lost contact outranks it", () => {
  assert.equal(forceLook(reported(), true), "hazard");
  assert.equal(forceLook(reported({ output: "off" }), true), "hazardAsked");
  assert.equal(forceLook(reported({ output: "unknown" }), true), "unknown");
});

test("the sense leads are solid only when the instrument says 4-wire", () => {
  assert.equal(senseLook(reported(), 4, false), "live");
  assert.equal(senseLook(reported({ wires: null }), 4, false), "asked");
  assert.equal(senseLook(reported({ wires: 2 }), 4, false), "asked");
  assert.equal(senseLook(reported({ wires: 2 }), 2, false), null);
  // Set to 2-wire and reported 4-wire: they are in use, whatever was set.
  assert.equal(senseLook(reported(), 2, false), "live");
});

test("a lost contact takes back what was reported before it", () => {
  const lost = reported({ output: "unknown" });
  assert.equal(senseLook(lost, 4, false), "unknown");
  assert.equal(senseLook({ ...lost, wires: null }, 4, false), "unknown");
  assert.equal(measuredPath(lost, 4).reported, false);
  assert.equal(terminalsReported(lost), false);
  assert.equal(terminalsReported(reported()), true);
});

test("the measured part follows the report, and the setting only until there is one", () => {
  assert.deepEqual(measuredPath(reported({ wires: 2 }), 4), { wires: 2, reported: true });
  assert.deepEqual(measuredPath(reported({ wires: null }), 4), { wires: 4, reported: false });
  assert.equal(wiringDisagrees(reported({ wires: 2 }), 4), true);
  assert.equal(wiringDisagrees(reported({ wires: null }), 4), false);
});

test("a paused run still says the output is on", () => {
  assert.equal(outputWords(reported(), true), "Paused, output on");
  assert.equal(outputWords(reported({ output: "unknown" }), true), "Output may be on");
});

test("the wiring line keeps what was asked apart from what was reported", () => {
  assert.equal(wiringWords(reported(), 4), "4-wire, front terminals");
  assert.equal(wiringWords(reported({ wires: null, terminals: null }), 4), "4-wire asked, terminals not reported");
  assert.equal(wiringWords(reported({ wires: 2, terminals: "rear" }), 4), "Asked 4-wire, reports 2-wire, rear terminals");
});

test("what presses is written out, the danger first", () => {
  const words = (over: Partial<CircuitReport>, more: { hazard?: string; paused?: boolean } = {}) =>
    notesFor({ report: reported(over), asked: 4, paused: more.paused ?? false, hazard: more.hazard ?? null, limit: "5 V" }, "the tips").map(inOneLine);
  assert.deepEqual(words({}), []);
  assert.deepEqual(words({}, { hazard: "60 V" }), ["60 V on the tips"]);
  assert.deepEqual(words({ output: "off" }, { hazard: "60 V" }), ["60 V after Start"]);
  // With the contact lost nobody knows whether the voltage is there.
  assert.deepEqual(words({ output: "unknown" }, { hazard: "60 V", paused: true }), ["Output may be on", "60 V"]);
  assert.deepEqual(words({ wires: 2, atLimit: true }, { paused: true }), ["Asked 4-wire, reports 2-wire", "At the 5 V limit", "Paused, output on"]);
  // A limit reached by the last reading says nothing once the output is off.
  assert.deepEqual(words({ output: "off", atLimit: true }), []);
});

test("the description says where the leads go and what the number takes in", () => {
  const facts = { asked: 4 as const, paused: false, quantity: "R" as const, sample: "wafer A3", hazard: null, limit: "5 V" };
  const four = describeWiring({ ...facts, report: reported() });
  assert.match(four, /Sense HI and Sense LO touch it between the ends/);
  assert.match(four, /R is between the sense taps/);
  assert.doesNotMatch(four, /limit/);

  const disagreeing = describeWiring({ ...facts, report: reported({ wires: 2, atLimit: true }) });
  assert.match(disagreeing, /Asked 4-wire, reports 2-wire/);
  assert.match(disagreeing, /should touch/);
  assert.match(disagreeing, /R is with leads and contacts/);
  assert.match(disagreeing, /at its 5 V limit/);

  const prompt = describeWiring({ ...facts, asked: 2, hazard: "60 V", report: reported({ output: "off", wires: null }) });
  assert.match(prompt, /Output off/);
  assert.match(prompt, /Start puts 60 V between Force HI and Force LO/);
});
