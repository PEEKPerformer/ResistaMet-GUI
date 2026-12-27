import { test } from "node:test";
import assert from "node:assert/strict";
import type { Definition, Listed } from "../generated/tests";
import { broughtBy, departureWords, inputsOf, isHeld, IN_RAIL, railTests } from "./namedTest.ts";

const definition = (over: Partial<Definition> = {}): Definition => ({
  id: "strain", title: "Strain", version: 1, mode: "resistance", purpose: "Follows a sample.",
  fixed: { res_measurement_type: { value: "4-wire", reason: "Leads stay out." }, filter_enabled: { value: false, reason: "Rounds off a step." } },
  open: { sampling_rate: { suggested: 10 }, res_test_current: { note: "small" } },
  inputs: { settle_s: { label: "Settling", default: 5 }, nominal_ohm: { label: "Nominal" } },
  ...over,
});
const listed = (id: string, scope: Listed["scope"], saved_at: string | null = null): Listed => ({ scope, hash: "", page: "", saved_at, definition: definition({ id, title: id }) });

test("a test brings what it fixes and suggests, and leaves the rest to the profile", () => {
  assert.deepEqual(broughtBy(definition()), { sampling_rate: 10, res_measurement_type: "4-wire", filter_enabled: false });
});

test("a run is told what was typed, else the test's own value, and an emptied field is empty", () => {
  assert.deepEqual(inputsOf(definition(), { nominal_ohm: 100 }), { settle_s: 5, nominal_ohm: 100 });
  assert.deepEqual(inputsOf(definition(), { settle_s: null, old: 1 }), { settle_s: null, nominal_ohm: null });
});

test("a fixed setting is held until it is changed; an open one never is", () => {
  assert.equal(isHeld(definition(), "filter_enabled", false), true);
  assert.equal(isHeld(definition(), "filter_enabled", true), false);
  assert.equal(isHeld(definition(), "sampling_rate", 10), false);
  assert.equal(isHeld(null, "filter_enabled", false), false);
});

test("a departure names the setting as the screen does, with both values", () => {
  assert.deepEqual(departureWords("resistance", { res_measurement_type: { test: "4-wire", used: "2-wire" }, filter_enabled: { test: false, used: true } }), [
    "Leads 2-wire, not 4-wire",
    "Filter on, not off",
  ]);
});

test("thirty saved tests do not make the rail endless, and the one on screen is in it", () => {
  const saved = Array.from({ length: 30 }, (_, i) => listed(`mine_${String(i).padStart(2, "0")}`, "personal", new Date(2026, 0, 1 + i).toISOString()));
  const all = [...saved, listed("shipped", "built-in")];
  const ids = (opened: Record<string, number>, keep: string[]) => railTests(all, opened, keep).entries.map(({ definition }) => definition.id);
  // Without having been opened, the ones saved last.
  assert.deepEqual(ids({}, []), ["shipped", "mine_26", "mine_27", "mine_28", "mine_29"]);
  assert.deepEqual(ids({ mine_03: Date.UTC(2026, 5) }, []), ["shipped", "mine_03", "mine_27", "mine_28", "mine_29"]);
  assert.ok(ids({}, ["mine_05"]).includes("mine_05"));
  assert.equal(railTests(all, {}, ["mine_05"]).more, 30 - IN_RAIL);
});
