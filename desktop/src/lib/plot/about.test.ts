import { test } from "node:test";
import assert from "node:assert/strict";
import { plotFileStem, plotHeading, type PlotAbout } from "./about.ts";

const run: PlotAbout = { sample: "wafer 7/b", mode: "I–V sweep", operator: "Ana", startedAt: new Date(2026, 11, 27, 1, 5, 9) };

test("a saved plot names the sample, the mode, the operator and the time", () => {
  assert.deepEqual(plotHeading(run), { title: "wafer 7/b — I–V sweep", detail: "2026-12-27 01:05:09  ·  Ana" });
});

test("what is not known is said, not left out", () => {
  const { title, detail } = plotHeading({ sample: null, mode: "Resistance", operator: null, startedAt: null });
  assert.equal(title, "Sample not known — Resistance");
  assert.equal(detail, "date not known");
});

test("the file name cannot leave the folder it is saved in", () => {
  assert.equal(plotFileStem(run), "20261227-010509_wafer_7_b_I_V_sweep");
  assert.equal(plotFileStem({ ...run, sample: "../../etc/passwd" }), "20261227-010509_etc_passwd_I_V_sweep");
  assert.equal(plotFileStem({ sample: "Ω-film", mode: "Resistance", operator: null, startedAt: null }), "Ω-film_Resistance");
});
