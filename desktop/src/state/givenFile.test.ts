import { test } from "node:test";
import assert from "node:assert/strict";
import type { RunDetail } from "../generated/results";
import { closeGiven, getGiven, readGiven } from "./givenFile.ts";

const detailOf = (name: string) => ({ run: { id: name } }) as unknown as RunDetail;
const shown = () => getGiven()?.run.id ?? null;

/** Reads each file when the test says so. */
function backend() {
  const reading = new Map<string, () => void>();
  const api = { readGiven: ({ name }: File) => new Promise<RunDetail>((resolve) => reading.set(name, () => resolve(detailOf(name)))) };
  return { api, read: (name: string) => reading.get(name)!() };
}
const file = (name: string) => ({ name }) as File;

test("a file that takes long to read does not take the place of what was opened since", async () => {
  const { api, read } = backend();
  const week = readGiven(api, file("week.csv"));
  closeGiven();
  read("week.csv");
  await week;
  assert.equal(shown(), null);
});

test("of two files the one picked last is shown", async () => {
  const { api, read } = backend();
  const both = [readGiven(api, file("week.csv")), readGiven(api, file("short.csv"))];
  read("short.csv");
  await both[1];
  read("week.csv");
  await both[0];
  assert.equal(shown(), "short.csv");
  closeGiven();
  assert.equal(shown(), null);
});
