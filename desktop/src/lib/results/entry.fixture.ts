// A run of the record for the tests of what is said about one.

import type { RunEntry, RunFigure } from "../../generated/results.ts";

export const figure = (over: Partial<RunFigure> = {}): RunFigure => ({
  name: "Resistance", value: 102.539, u: 0.062, u_is: "instrument accuracy", unit: "Ω", quantity: "r", sd: 0.081, n: 1260, worked_out: false, ...over,
});

/** 14:36 on 27 December 2026, where the test runs. */
export const AT = new Date(2026, 11, 27, 14, 36).getTime() / 1000;

export const entry = (over: Partial<RunEntry> = {}): RunEntry => ({
  id: `/data/Ana/${over.name ?? "1_wafer_A3_R_1mA.csv"}`, name: "1_wafer_A3_R_1mA.csv", folder: "Ana", size: 1000, modified: AT, sample: "wafer A3", operator: "Ana",
  mode: "resistance", test: null, started_at: AT, duration_s: 252, state: "finished", end_reason: "user_stop", error: null, settings: [], figure: figure(), doubts: [],
  spot: null, spots: [], ...over,
});

export const spotEntry = (index: number, over: Partial<RunEntry> = {}, counted = true): RunEntry =>
  entry({ name: `${index}_C_4PP_1mA.csv`, mode: "four_point", spot: { map_id: "C-1", index, label: `spot ${index}`, counted }, ...over });
