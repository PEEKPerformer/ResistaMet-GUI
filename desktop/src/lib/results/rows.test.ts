import { test } from "node:test";
import assert from "node:assert/strict";
import { dayAndTime, dayWords, findRun, listRows, step, type Arrangement } from "./rows.ts";
import { AT, entry, spotEntry } from "./entry.fixture.ts";

const NOW = new Date(2026, 11, 27, 18, 0);
const HOUR = 3600;
const said = (runs: Parameters<typeof listRows>[0], how: Partial<Arrangement> = {}) =>
  listRows(runs, { bySample: false, open: new Set(), now: NOW, ...how }).map((row) => (row.kind === "heading" ? row.text.toUpperCase() : `${row.time} ${row.run.name}${row.again ? " again" : ""}`));

const film = entry({ name: "film", sample: "C", spots: [spotEntry(1), spotEntry(2)] });

test("a heading stands before the first run of each day", () => {
  assert.deepEqual(said([entry({ name: "a" }), entry({ name: "b", started_at: AT - HOUR }), entry({ name: "c", started_at: AT - 24 * HOUR })]), [
    "TODAY", "14:36 a", "13:36 b", "YESTERDAY", "14:36 c",
  ]);
});

test("by sample, each run has its day, and the name stands once", () => {
  assert.deepEqual(said([entry({ name: "a" }), entry({ name: "b", sample: "Wafer_A3", started_at: AT - 48 * HOUR }), entry({ name: "c", sample: "D" })], { bySample: true }), [
    "14:36 a", "25\u00a0Dec b again", "14:36 c",
  ]);
});

test("a film's spots are listed while it is open", () => {
  assert.deepEqual(said([film]), ["TODAY", "14:36 film"]);
  assert.deepEqual(said([film], { open: new Set([film.id]) }), ["TODAY", "14:36 film", "14:36 1_C_4PP_1mA.csv", "14:36 2_C_4PP_1mA.csv"]);
});

test("days are named from midnight to midnight, not by 24 hours", () => {
  const late = new Date(2026, 11, 26, 23, 59).getTime() / 1000;
  assert.equal(dayWords(late, new Date(2026, 11, 27, 0, 1)), "Yesterday");
  assert.equal(dayWords(new Date(2026, 11, 24, 9).getTime() / 1000, NOW), "Thursday 24 December");
  assert.equal(dayWords(new Date(2025, 11, 24, 9).getTime() / 1000, NOW), "Wednesday 24 December 2025");
  assert.equal(dayAndTime(new Date(2025, 11, 24, 9).getTime() / 1000, NOW), "24\u00a0Dec 2025, 09:00");
  assert.equal(dayAndTime(late, NOW), "26\u00a0Dec, 23:59");
  assert.equal(dayAndTime(AT, NOW), "14:36");
});

test("the arrow keys pass over headings and stop at the ends", () => {
  const rows = listRows([entry({ name: "a" }), entry({ name: "b", started_at: AT - 24 * HOUR }), film], { bySample: false, open: new Set([film.id]), now: NOW });
  const ids = rows.flatMap((row) => (row.kind === "run" ? [row.key] : []));
  assert.equal(step(rows, ids[0]!, 1), ids[1]);
  assert.equal(step(rows, ids[0]!, -1), ids[0]);
  assert.equal(step(rows, ids[2]!, 1), film.spots[0]!.id);
  assert.equal(step(rows, ids.at(-1)!, 10), ids.at(-1));
  assert.equal(step(rows, "gone", 1), ids[0]);
  assert.equal(step([], "gone", 1), null);
});

test("a spot is found under its film", () => {
  assert.equal(findRun([entry(), film], film.spots[1]!.id), film.spots[1]);
  assert.equal(findRun([entry()], "gone"), null);
});
