import assert from "node:assert/strict";
import { test } from "node:test";
import { timeLeft, timeLeftWords } from "./clock.ts";

const START = 1_798_350_000;

test("the first leg is timed by the backend's estimate for both", () => {
  assert.equal(timeLeft({ startedAt: START, backAt: null, durationS: 20 }, START + 4), 16);
});

test("the second leg is timed by how long the first one took", () => {
  // Estimated 20 s for both, but the first leg alone took 15.
  const clock = { startedAt: START, backAt: START + 15, durationS: 20 };
  assert.equal(timeLeft(clock, START + 18), 12);
});

test("an estimate that has run out is not zero time left", () => {
  const clock = { startedAt: START, backAt: null, durationS: 10 };
  assert.equal(timeLeftWords(clock, START + 9.2), "about 0:01 left");
  assert.equal(timeLeftWords(clock, START + 75), "1:05 past the estimate");
});

test("without an estimate only the time gone by is said", () => {
  assert.equal(timeLeftWords({ startedAt: START, backAt: null, durationS: null }, START + 62), "1:02 so far");
});
