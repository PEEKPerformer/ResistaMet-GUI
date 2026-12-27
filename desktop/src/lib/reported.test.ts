import { test } from "node:test";
import assert from "node:assert/strict";
import type { ReportedState } from "../generated/events.ts";
import { askedState, reportedItems, reportedWhen } from "./reported.ts";

const SETTINGS = { res_test_current: 1e-3, res_voltage_compliance: 5, res_measurement_type: "4-wire", res_auto_range: false, filter_enabled: true, res_offset_comp: false };
const REPORT: ReportedState = { sense: "4-wire", source: "current", measure: ["voltage", "resistance"], offset_compensation: false, filter: true, terminals: "front" };

const list = (report: ReportedState | null, flag: string | null = "OK", settings = SETTINGS) =>
  reportedItems({ asked: askedState("resistance", settings), report, flag, limit: settings.res_auto_range ? null : "5 V" }).map(({ text, state }) => `${state}: ${text}`);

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
  // The person chooses the terminals, so no side is named before the first report.
  assert.ok(list(null).includes("asked: Terminals not reported"));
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
  // Neither of these is the limit that was set, and raising it would not help.
  assert.equal(list(REPORT, "RANGE_COMP").at(-1), "held: Held by the measurement range");
  assert.equal(list(REPORT, "OVP").at(-1), "held: Held by overvoltage protection");
});

test("without a report the list says why", () => {
  assert.match(reportedWhen({ report: REPORT, unverified: null }, true, 1260), /^with reading 1.260$/);
  // A sweep or a van der Pauw wiring has no count of its own.
  assert.equal(reportedWhen({ report: REPORT, unverified: null }, true, 0), "with the last reading");
  assert.match(reportedWhen({ report: null, unverified: "model" }, true, 5), /this model's state cannot be checked/);
  assert.match(reportedWhen({ report: null, unverified: "unreadable" }, true, 5), /could not be read/);
  // Of an instrument that no longer answers nothing is reported, whatever it said last.
  assert.match(reportedWhen({ report: REPORT, unverified: null }, false, 5), /nothing since/);
});

// resistamet_gui/session/configure.py, asked_state.
test("each mode asks for what its run will ask for", () => {
  const terms = (mode: Parameters<typeof askedState>[0], settings = {}) => {
    const { sense, source, measure } = askedState(mode, settings);
    return `${sense}, ${source}, ${measure}`;
  };
  assert.equal(terms("four_point"), "4-wire, current, voltage");
  assert.equal(terms("vdp"), "4-wire, current, voltage");
  assert.equal(terms("source_v"), "2-wire, voltage, current");
  assert.equal(terms("sweep", { sweep_source: "current", sweep_measurement_type: "4-wire" }), "4-wire, current, voltage");
  assert.equal(terms("sweep"), "2-wire, voltage, current");
});
