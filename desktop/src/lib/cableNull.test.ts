import { test } from "node:test";
import assert from "node:assert/strict";
import { asSent, offeredNull, shownNull, type CableNull } from "./cableNull.ts";

const at = (day: number, hour: number, minute: number) => new Date(2026, 11, day, hour, minute);
const NOW = at(27, 16, 0);
const measured = (when: Date): CableNull => ({ resistance_ohm: 0.183, test_current_a: 1e-3, measured_at: when.getTime() / 1000, measured_by: "Ana", address: "GPIB0::24::INSTR" });
const TWO = { res_measurement_type: "2-wire", res_cable_null: 0.183, res_test_current: 1e-3 };
const FOUR = { ...TWO, res_measurement_type: "4-wire" };

test("a 4-wire run is sent no null, and the tab keeps it for the next 2-wire one", () => {
  assert.deepEqual(asSent(FOUR), { ...FOUR, res_cable_null: 0 });
  assert.equal(FOUR.res_cable_null, 0.183);
  assert.equal(asSent(TWO).res_cable_null, 0.183);
});

test("a null says who measured it and when, and that it is not used in 4-wire", () => {
  const shown = shownNull(TWO, measured(at(27, 14, 5)), NOW);
  assert.deepEqual(shown, { ohms: 0.183, origin: "Ana, 14:05", old: false, used: true });
  assert.equal(shownNull(FOUR, measured(at(27, 14, 5)), NOW)?.used, false);
});

test("yesterday's null is marked, also when it is less than a day old", () => {
  const shown = shownNull(TWO, measured(at(26, 23, 50)), NOW);
  assert.equal(shown?.old, true);
  assert.match(shown!.origin, /26.* 23:50/);
});

test("a number nobody here measured is not given a name", () => {
  assert.equal(shownNull(TWO, null, NOW)?.origin, "from the profile");
  assert.equal(shownNull({ ...TWO, res_cable_null: 0.2 }, measured(NOW), NOW)?.origin, "from the profile");
  assert.equal(shownNull({ ...TWO, res_cable_null: 0 }, measured(NOW), NOW), null);
});

test("another person's null is offered, never taken", () => {
  assert.equal(offeredNull({ ...TWO, res_cable_null: 0 }, measured(NOW))?.measured_by, "Ana");
  assert.equal(offeredNull(TWO, measured(NOW)), null);
});
