import { test } from "node:test";
import assert from "node:assert/strict";
import { atMost } from "./atMost.ts";

test("fifty calls a second run four times, and the last is not lost", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"] });
  let latest = 0;
  const seen: number[] = [];
  const paced = atMost(250, () => seen.push(latest));
  for (let i = 1; i <= 50; i++) {
    latest = i;
    paced.call();
    t.mock.timers.tick(20);
  }
  t.mock.timers.tick(250);
  // At 0, 250, 500 and 750 ms, and once more for the last.
  assert.equal(seen.length, 5);
  assert.deepEqual([seen[0], seen.at(-1)], [1, 50]);
});

test("what cannot wait does not, and nothing runs after a stop", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"] });
  let runs = 0;
  const paced = atMost(250, () => (runs += 1));
  paced.call();
  paced.call();
  paced.now();
  assert.equal(runs, 2);
  paced.call();
  paced.stop();
  t.mock.timers.tick(1000);
  assert.equal(runs, 2);
});

test("the computer's clock is set back an hour, and the readout goes on", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"], now: 10 * 3_600_000 });
  let runs = 0;
  const paced = atMost(250, () => (runs += 1));
  paced.call();
  t.mock.timers.setTime(9 * 3_600_000);
  paced.call();
  t.mock.timers.tick(250);
  assert.equal(runs, 2);
});
