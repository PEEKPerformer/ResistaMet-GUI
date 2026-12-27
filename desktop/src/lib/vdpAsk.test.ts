import assert from "node:assert/strict";
import { test } from "node:test";
import { askedWords, askOf, f76Text, keptWords, wiringList } from "./vdpAsk.ts";

const prompt = (index: number, options: string[], problem = "") => ({
  prompt_id: "run-1:vdp_geometry-3",
  kind: "vdp_geometry" as const,
  options,
  detail: { index, problem },
});
const ask = (...args: Parameters<typeof prompt>) => askOf(prompt(...args))!;

test("the question says which wiring, and whether its reading can be kept", () => {
  assert.deepEqual(ask(2, ["proceed", "keep", "abort", "retake_1", "retake_2"]), {
    promptId: "run-1:vdp_geometry-3",
    index: 2,
    problem: "",
    mayKeep: true,
  });
  assert.equal(ask(2, ["proceed", "abort", "retake_1"]).mayKeep, false);
  assert.equal(askOf({ ...prompt(0, []), kind: "safety_voltage_ack" }), null);
});

test("the next wiring in turn is told by the drawing's own words", () => {
  assert.equal(askedWords(ask(0, ["proceed", "abort"]), null), null);
  assert.equal(askedWords(ask(2, ["proceed", "abort", "retake_1", "retake_2"]), 1), null);
});

test("a reading that cannot be right is put before the next move, with its reason", () => {
  // The leads are still on wiring 2, where "leave the leads where they are"
  // would be the wrong thing to say.
  const words = askedWords(ask(1, ["proceed", "keep", "abort", "retake_1"], "The resistance is negative."), 1)!;
  assert.deepEqual(words, { step: "Check wiring 2 and measure it again", note: "The resistance is negative.", alarm: true });
});

test("F76's labels are written as in F76", () => {
  assert.equal(f76Text("V_21,34 and V_12,34 at the 5 V limit"), "V\u00a021,34 and V\u00a012,34 at the 5 V limit");
});

test("no move is told from a place the leads may not be", () => {
  for (const [index, options] of [
    [0, ["proceed", "keep", "abort", "retake_2"]], // a retake
    [2, ["proceed", "abort", "retake_1", "retake_2"]], // back after one was given up
  ] as const) {
    assert.equal(askedWords(ask(index, [...options]), null)?.step, `Put the leads on wiring ${index + 1} as drawn`);
  }
});

test("a run without a result says what is in its file", () => {
  assert.equal(wiringList([0, 1, 2]), "Wirings 1, 2 and 3");
  assert.equal(keptWords([0], true), "Wiring 1 is in the file. There is no sheet resistance without all four.");
  assert.equal(keptWords([0, 1], true), "Wirings 1 and 2 are in the file. There is no sheet resistance without all four.");
  assert.equal(keptWords([], false), "Nothing was measured; no file was made.");
});
