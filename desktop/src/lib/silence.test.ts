import { test } from "node:test";
import assert from "node:assert/strict";
import { silentFor, type Silence } from "./silence.ts";

const T0 = 1_798_000_000_000;

/** A 10 Hz resistance run whose output came on at T0 and settled for 0.2 s. */
const run = (part: Partial<Silence> = {}): Silence => ({
  status: { state: "running", mode: "resistance", reading_ends_at: null },
  settings: { sampling_rate: 10, settling_time: 0.2 },
  settlingSince: T0,
  runningSince: T0 - 1000,
  latest: null,
  ...part,
});
const read = (at: number, elapsedS: number, count: number): Silence["latest"] => ({ receivedAt: at, elapsedS, count });

test("a run that gives no first reading is silent from when it had settled", () => {
  assert.equal(silentFor(run(), T0 + 4000), null);
  assert.equal(silentFor(run(), T0 + 11_200), 11);
  assert.equal(silentFor(run({ settings: { sampling_rate: 10, settling_time: 10 } }), T0 + 11_200), null);
});

test("before the output is on there is no reading to wait for", () => {
  assert.equal(silentFor(run({ settlingSince: null }), T0 + 60_000), null);
});

test("readings that stop are missed after five seconds more than they take", () => {
  assert.equal(silentFor(run({ latest: read(T0 + 60_000, 60, 600) }), T0 + 64_000), null);
  assert.equal(silentFor(run({ latest: read(T0 + 60_000, 60, 600) }), T0 + 72_000), 12);
  // One reading in ten seconds is not late after twelve.
  assert.equal(silentFor(run({ settings: { sampling_rate: 0.1 }, latest: read(T0 + 60_000, 60, 6) }), T0 + 72_000), null);
  // Nor one that takes longer than its rate says: here 8 s, by those there are.
  assert.equal(silentFor(run({ latest: read(T0 + 80_000, 80, 10) }), T0 + 92_000), null);
});

test("a pause, a question and a reading that takes long are no silence", () => {
  const latest = read(T0, 60, 600);
  for (const state of ["paused", "awaiting_prompt"] as const) {
    assert.equal(silentFor(run({ latest, status: { state, mode: "resistance", reading_ends_at: null } }), T0 + 60_000), null);
  }
  // Going on after a pause, the readings before it are old and not late.
  assert.equal(silentFor(run({ latest, runningSince: T0 + 59_000 }), T0 + 60_000), null);
  const until = (seconds: number) => ({ state: "running", mode: "resistance", reading_ends_at: T0 / 1000 + seconds }) as const;
  assert.equal(silentFor(run({ latest, status: until(70) }), T0 + 60_000), null);
  // One that should long have been over is.
  assert.equal(silentFor(run({ latest, status: until(20) }), T0 + 60_000), 60);
});

test("a stopped run that hangs in its last reading is silent once that should be over", () => {
  const stopping = (ends: number | null) => ({ state: "stopping", mode: "resistance", reading_ends_at: ends }) as const;
  const latest = read(T0, 60, 600);
  assert.equal(silentFor(run({ latest, status: stopping(null) }), T0 + 4000), null);
  assert.equal(silentFor(run({ latest, status: stopping(T0 / 1000 + 20) }), T0 + 22_000), null);
  assert.equal(silentFor(run({ latest, status: stopping(T0 / 1000 + 20) }), T0 + 30_000), 30);
});

test("a sweep and a van der Pauw run have readings of their own time", () => {
  for (const mode of ["sweep", "vdp"] as const) {
    assert.equal(silentFor(run({ status: { state: "running", mode, reading_ends_at: null } }), T0 + 60_000), null);
  }
});
