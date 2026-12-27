import { test } from "node:test";
import assert from "node:assert/strict";
import { figuresOf, grouped } from "./figures.ts";

const STATS = { n: 1260, mean: 102.53912, sd: 0.0812, rsd_pct: 0.0792, min: 102.3221, max: 102.7154, drift: -0.0124, u_drift: 0.0031, u_inst: 0.0614 };

const text = (stats: Parameters<typeof figuresOf>[0]) => figuresOf(stats, "Ω").map(({ label, value, note }) => [label, value, note].filter(Boolean).join(" "));

test("a mean and its extremes are written to the instrument's uncertainty", () => {
  assert.deepEqual(text(STATS), [
    "Mean 102.539 Ω",
    "SD 81 mΩ 0.079 %",
    "Min 102.322 Ω",
    "Max 102.715 Ω",
    "Drift −12.4 mΩ ± 3.1",
  ]);
});

test("a rise is told from a fall by its sign", () => {
  assert.equal(text({ ...STATS, drift: 0.0124 }).at(-1), "Drift +12.4 mΩ ± 3.1");
});

test("figures that do not exist yet keep their places", () => {
  const labels = (stats: Parameters<typeof figuresOf>[0]) => figuresOf(stats, "Ω").map((figure) => figure.label);
  assert.deepEqual(labels(null), labels(STATS));
  // One reading has a mean and no spread.
  assert.deepEqual(text({ n: 1, mean: 100, min: 100, max: 100, sd: null, u_inst: 0.06 }), ["Mean 100.000 Ω", "SD –", "Min 100.000 Ω", "Max 100.000 Ω", "Drift –"]);
});

test("thousands are set apart", () => {
  assert.deepEqual([7, 1260, 1234567].map(grouped), ["7", "1\u202f260", "1\u202f234\u202f567"]);
});
