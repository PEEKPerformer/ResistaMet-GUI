import { test } from "node:test";
import assert from "node:assert/strict";
import { besideQuestion, circuitOutput, drawnOutput, edgeOf, lampWords, type Output } from "./output.ts";

const on: Output = { state: "on", volts: "102.4 mV", limit: "5 V" };

test("a paused run's lamp still says the output is on", () => {
  const words = lampWords({ ...on, phase: "paused" });
  assert.equal(words.word, "On");
  assert.equal(words.volts, "102.4 mV");
  assert.match(words.small, /^Paused, output on/);
  assert.equal(edgeOf({ ...on, phase: "paused" }), "on");
});

test("an output being turned off is shown as on until it is read back", () => {
  assert.equal(edgeOf({ ...on, phase: "stopping" }), "on");
  assert.notEqual(lampWords({ ...on, phase: "stopping" }).word, "Off");
});

test("a dangerous voltage stays a hazard through a pause and the way off", () => {
  for (const phase of [undefined, "paused", "stopping"] as const) {
    const output: Output = { state: "on", volts: "60 V", limit: "1 mA", above: "30 V", phase };
    assert.equal(edgeOf(output), "hazard");
    assert.match(lampWords(output).small, /above 30 V/);
  }
});

test("a lost output that was on is an alarm, one that was off is not", () => {
  assert.equal(edgeOf({ state: "unknown", detail: "was on 0:14 ago", mayBeOn: true }), "lost");
  assert.equal(edgeOf({ state: "unknown", detail: "no contact", mayBeOn: false }), "unknown");
});

test("an output that a reading holds on is not said to be turning off", () => {
  const { word, small } = lampWords({ ...on, phase: "stopping", offWhen: "in about 56 s" });
  assert.equal(word, "On");
  assert.match(small, /^Output, off in about 56 s/);
});

test("a drawing calls off only what the lamp calls off, and warns of what may be on", () => {
  const drawn: [Output, ReturnType<typeof circuitOutput>, ReturnType<typeof drawnOutput>][] = [
    [on, "on", "on"],
    [{ state: "off", readBack: "14:31:52" }, "off", "off"],
    [{ state: "off", readBack: null }, "unknown", "unknown"],
    [{ state: "unconnected", connecting: true, where: "GPIB0::24::INSTR" }, "unread", "unknown"],
    [{ state: "elsewhere", on: true }, "unknown", "unknown"],
    [{ state: "elsewhere", on: false }, "unread", "unknown"],
    [{ state: "unknown", detail: "contact lost", mayBeOn: true }, "unknown", "unknown"],
    [{ state: "unknown", detail: "no contact", mayBeOn: false }, "unread", "unknown"],
  ];
  for (const [output, circuit, plane] of drawn) assert.deepEqual([circuitOutput(output), drawnOutput(output)], [circuit, plane], JSON.stringify(output));
});

test("an output that was only told to go off is not shown as off", () => {
  const asked: Output = { state: "off", readBack: null };
  assert.equal(lampWords(asked).word, "Asked off");
  assert.equal(edgeOf(asked), "unknown");
  assert.equal(drawnOutput(asked), "unknown");
  assert.doesNotMatch(besideQuestion(asked), /is off/);
  assert.equal(besideQuestion({ state: "off", readBack: "14:31:52" }), "Output is off.");
});
