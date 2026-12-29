import { test } from "node:test";
import assert from "node:assert/strict";
import { DEFAULT_TIMEOUT_MS, FILE_TIMEOUT_MS, INSTRUMENT_TIMEOUT_MS, STATUS_TIMEOUT_MS, isTimeout, timeoutFor, timeoutSignal } from "./requestTimeout.ts";

test("the status poll gives up long before a command does", () => {
  assert.equal(timeoutFor("GET", "/session"), STATUS_TIMEOUT_MS);
  assert.equal(timeoutFor("POST", "/session/stop"), INSTRUMENT_TIMEOUT_MS);
  assert.equal(timeoutFor("POST", "/session/start"), INSTRUMENT_TIMEOUT_MS);
  assert.equal(timeoutFor("GET", "/instruments/resources?visa_library=%40py"), INSTRUMENT_TIMEOUT_MS);
  assert.equal(timeoutFor("GET", "/session/events?since_seq=0&limit=10000"), DEFAULT_TIMEOUT_MS);
  assert.ok(STATUS_TIMEOUT_MS < DEFAULT_TIMEOUT_MS && DEFAULT_TIMEOUT_MS < INSTRUMENT_TIMEOUT_MS);
});

test("a run of days gets the time to be read, and a list of runs does not", () => {
  // A million rows took 24 s on a busy Mac.
  assert.ok(FILE_TIMEOUT_MS >= 120_000);
  assert.equal(timeoutFor("GET", "/results/run?id=%2Fdata%2Fada%2F1_film.csv"), FILE_TIMEOUT_MS);
  assert.equal(timeoutFor("POST", "/results/steps?id=x"), FILE_TIMEOUT_MS);
  assert.equal(timeoutFor("GET", "/results/runs?user=Ada"), DEFAULT_TIMEOUT_MS);
});

test("a fired AbortSignal.timeout is recognised", async () => {
  const signal = AbortSignal.timeout(1);
  await new Promise((resolve) => setTimeout(resolve, 10));
  assert.equal(isTimeout(signal.reason), true);
  assert.equal(isTimeout(new Error("network down")), false);
});

test("a webview without AbortSignal.timeout still gets a signal that fires", async () => {
  const native = AbortSignal.timeout;
  try {
    (AbortSignal as { timeout?: unknown }).timeout = undefined;
    const signal = timeoutSignal(1);
    assert.equal(signal.aborted, false);
    await new Promise((resolve) => setTimeout(resolve, 10));
    assert.equal(signal.aborted, true);
    assert.equal(isTimeout(signal.reason), true);
  } finally {
    AbortSignal.timeout = native;
  }
});
