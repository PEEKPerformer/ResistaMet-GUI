import { test } from "node:test";
import assert from "node:assert/strict";
import type { StartRequest } from "../lib/api";
import { noteStop, startUnlessStopped } from "./startOrStop.ts";

const REQUEST = { mode: "four_point", sample_name: "film 3" } as unknown as StartRequest;

function backend(onStart: () => void = () => undefined) {
  const asked: string[] = [];
  const api = {
    start: async () => (asked.push("start"), onStart(), { run_id: "run-1" }),
    stop: async () => (asked.push("stop"), {}),
  } as unknown as Parameters<typeof startUnlessStopped>[0];
  return { asked, api };
}

test("a run that Stop was pressed for before it was asked for is not asked for", async () => {
  const { asked, api } = backend();
  let read = () => {};
  const map = new Promise<void>((resolve) => (read = resolve));
  const start = startUnlessStopped(api, async () => (await map, REQUEST));
  noteStop();
  read();
  assert.equal(await start, null);
  assert.deepEqual(asked, []);
  // It was about that one: the next begins.
  assert.deepEqual(await startUnlessStopped(api, async () => REQUEST), { run_id: "run-1" });
  assert.deepEqual(asked, ["start"]);
});

test("a run that Stop was pressed for while it was asked for is stopped", async () => {
  const { asked, api } = backend(noteStop);
  await startUnlessStopped(api, async () => REQUEST);
  assert.deepEqual(asked, ["start", "stop"]);
});
