import { test } from "node:test";
import assert from "node:assert/strict";
import { changedCount, followingProfile, readTabs, readUntracked, resetToProfile, tabOf, withEdit, type AllTabs } from "./overridesModel.ts";

const KEYS = ["vsource_voltage", "sampling_rate"];
const PROFILE = { vsource_voltage: 1, sampling_rate: 10, gpib_address: "GPIB0::24::INSTR" };
const MODE = "source_v";

const seeded = (): AllTabs => followingProfile({}, "ada", MODE, KEYS, PROFILE);
const values = (all: AllTabs, user = "ada") => tabOf(all, user, MODE)?.values;

test("a tab starts as the profile, with the keys it has fields for", () => {
  assert.deepEqual(values(seeded()), { vsource_voltage: 1, sampling_rate: 10 });
});

test("an edit of the profile reaches the values nobody changed on the tab, and no others", () => {
  const dialled = withEdit(seeded(), "ada", MODE, "vsource_voltage", 5);
  const after = followingProfile(dialled, "ada", MODE, KEYS, { ...PROFILE, vsource_voltage: 2, sampling_rate: 4 });
  assert.deepEqual(values(after), { vsource_voltage: 5, sampling_rate: 4 });
});

test("a value set to what the profile says stays when the profile changes", () => {
  // 1 V was chosen here; 20 V in the profile later is not a choice for this tab.
  const chosen = withEdit(seeded(), "ada", MODE, "vsource_voltage", 1);
  const after = followingProfile(chosen, "ada", MODE, KEYS, { ...PROFILE, vsource_voltage: 20 });
  assert.equal(values(after)?.vsource_voltage, 1);
});

test("reset puts the tab back to the profile, and it follows again", () => {
  const dialled = withEdit(seeded(), "ada", MODE, "vsource_voltage", 5);
  const reset = resetToProfile(dialled, "ada", MODE, KEYS, PROFILE);
  assert.equal(values(reset)?.vsource_voltage, 1);
  assert.equal(values(followingProfile(reset, "ada", MODE, KEYS, { ...PROFILE, vsource_voltage: 2 }))?.vsource_voltage, 2);
});

test("what differs from the profile is counted, not what was touched", () => {
  const dialled = withEdit(withEdit(seeded(), "ada", MODE, "vsource_voltage", 5), "ada", MODE, "sampling_rate", 10);
  assert.equal(changedCount(values(dialled)!, PROFILE), 1);
});

test("a stored setting the tab no longer has is dropped", () => {
  const old = readUntracked(JSON.stringify({ ada: { [MODE]: { vsource_voltage: 5, removed_setting: true } } }));
  assert.deepEqual(values(followingProfile(old, "ada", MODE, KEYS, PROFILE)), { vsource_voltage: 5, sampling_rate: 10 });
});

test("one operator's values and profile are not another's", () => {
  const ada = withEdit(seeded(), "ada", MODE, "vsource_voltage", 5);
  const both = followingProfile(ada, "grace", MODE, KEYS, { ...PROFILE, vsource_voltage: 3 });
  assert.equal(values(both, "grace")?.vsource_voltage, 3);
  assert.equal(values(both, "ada")?.vsource_voltage, 5);
});

test("a tab stored before edits were tracked keeps what differs from the profile and follows with the rest", () => {
  const old = readUntracked(JSON.stringify({ ada: { [MODE]: { vsource_voltage: 5, sampling_rate: 10 } } }));
  const settled = followingProfile(old, "ada", MODE, KEYS, PROFILE);
  assert.deepEqual(values(settled), { vsource_voltage: 5, sampling_rate: 10 });
  const later = followingProfile(settled, "ada", MODE, KEYS, { ...PROFILE, vsource_voltage: 2, sampling_rate: 4 });
  assert.deepEqual(values(later), { vsource_voltage: 5, sampling_rate: 4 });
});

test("an edit made before that tab has met its profile is kept", () => {
  const old = readUntracked(JSON.stringify({ ada: { [MODE]: { vsource_voltage: 1, sampling_rate: 10 } } }));
  const edited = withEdit(old, "ada", MODE, "sampling_rate", 2);
  assert.equal(values(followingProfile(edited, "ada", MODE, KEYS, PROFILE))?.sampling_rate, 2);
});

test("nothing changed is the same object, so nothing is redrawn or checked again", () => {
  const all = withEdit(seeded(), "ada", MODE, "vsource_voltage", 5);
  assert.equal(withEdit(all, "ada", MODE, "vsource_voltage", 5), all);
  assert.equal(followingProfile(all, "ada", MODE, KEYS, PROFILE), all);
});

test("storage survives a round trip, and junk in it is dropped", () => {
  const all = withEdit(seeded(), "ada", MODE, "vsource_voltage", 5);
  assert.deepEqual(readTabs(JSON.stringify(all)), all);
  for (const junk of [null, "", "{", "[1]", "7", "null"]) assert.deepEqual(readTabs(junk), {}, String(junk));
  assert.deepEqual(readTabs(JSON.stringify({ ada: { [MODE]: 3, sweep: { values: 1 } }, grace: null })), { ada: {} });
});
