import { test } from "node:test";
import assert from "node:assert/strict";
import type { ReportedState } from "../../generated/events.ts";
import { reportedItems } from "./reported.ts";

const SETTINGS = { res_test_current: 1e-3, res_voltage_compliance: 5, res_measurement_type: "4-wire", res_auto_range: false, filter_enabled: true, res_offset_comp: false };
const REPORT: ReportedState = { sense: "4-wire", source: "current", measure: ["voltage", "resistance"], offset_compensation: false, filter: true, terminals: "front" };

const list = (report: ReportedState | null, flag: string | null = "OK", settings = SETTINGS) =>
  reportedItems("resistance", settings, report, flag).map(({ text, state }) => `${state}: ${text.replace(/\u00a0/g, " ")}`);

test("a report that agrees is shown as reported, item by item", () => {
  assert.deepEqual(list(REPORT), [
    "reported: Sources current",
    "reported: Reads resistance",
    "reported: 4-wire",
    "reported: Front terminals",
    "reported: Filter on",
    "reported: Offset comp. off",
    "reported: Below the limit",
  ]);
});

test("what the instrument has not said is only asked", () => {
  // The limit alone comes with every reading.
  assert.deepEqual(list(null).map((line) => line.split(":")[0]), ["asked", "asked", "asked", "asked", "asked", "asked", "reported"]);
  assert.equal(list(null, null).at(-1), "asked: Below the limit");
  assert.equal(list(REPORT, "NO_STATUS").at(-1), "asked: Below the limit");
});

test("a disagreement says both sides", () => {
  assert.equal(list({ ...REPORT, sense: "2-wire" })[2], "wrong: Asked 4-wire, reports 2-wire");
  assert.equal(list({ ...REPORT, filter: false })[4], "wrong: Asked filter on, reports filter off");
});

test("a limit that holds is named", () => {
  assert.equal(list(REPORT, "V_COMP").at(-1), "held: At the 5 V limit");
  assert.equal(list(REPORT, "V_COMP", { ...SETTINGS, res_auto_range: true }).at(-1), "held: At the limit");
});
