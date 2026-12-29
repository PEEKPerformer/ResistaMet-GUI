// Every setting the desktop sends, or stores, has a place on the screen: a
// value nobody can see still changes the measurement. A cable null did.

import { test } from "node:test";
import assert from "node:assert/strict";
import { FIELD_META, MODE_MODEL, MODES } from "../generated/settings.ts";
import { MODE_FIELDS, MODE_TIMING, TIMING_FIELDS } from "./fields.ts";
import { explain } from "./explain.ts";
import { PROFILE_GROUPS } from "./profileFields.ts";
import { settingValue } from "./settingWords.ts";

const shownFor = (model: string) => PROFILE_GROUPS.filter((g) => g.model === model).flatMap((g) => g.specs.map((s) => s.key));
const sorted = (keys: string[]) => [...keys].sort();

test("every setting of a mode has one field in that mode", () => {
  for (const mode of MODES) {
    const shown = MODE_FIELDS[mode].flatMap((group) => group.fields.map((f) => f.key));
    assert.deepEqual(sorted(shown), sorted(Object.keys(FIELD_META[MODE_MODEL[mode]]!)), mode);
  }
});

test("every setting of the operator and of this PC has one field in Settings", () => {
  for (const model of ["InstrumentSettings", "AuxSensorSettings", "SafetySettings", "FileSettings", "OutputSettings", "AgentLimitSettings"]) {
    assert.deepEqual(sorted(shownFor(model)), sorted(Object.keys(FIELD_META[model]!)), model);
  }
  // DisplaySettings are the plots of version 1's window; nothing here reads them.
});

test("the timing a mode's own screen sends has a field there", () => {
  for (const mode of MODES) {
    for (const key of MODE_TIMING[mode]) assert.ok(TIMING_FIELDS.some((f) => f.key === key), `${mode}: ${key}`);
  }
});

/** What a run sets on the instrument whatever it measures (session/bring_up.py
 *  and session/configure.py). */
const EVERY_RUN = ["nplc", "auto_zero", "filter_enabled", "filter_type", "filter_count"];

test("what a timed run or a sweep sets on the instrument is on its screen", () => {
  for (const mode of ["resistance", "source_v", "source_i", "sweep"] as const) {
    assert.deepEqual(EVERY_RUN.filter((key) => !MODE_TIMING[mode].includes(key)), [], mode);
  }
});

test("a choice is shown in words, never as the key that is stored", () => {
  const groups = [...MODES.flatMap((mode) => MODE_FIELDS[mode].map((g) => ({ model: MODE_MODEL[mode] as string, specs: g.fields }))), ...PROFILE_GROUPS];
  for (const { model, specs } of groups) {
    for (const spec of specs) {
      const meta = FIELD_META[model]![spec.key]!;
      // Else it would be a box to type in. VISA may also be a library's path.
      if (spec.options && spec.key !== "visa_library") assert.ok(meta.enum, `${spec.key} has choices and the schema none`);
      for (const option of meta.enum ?? []) {
        assert.doesNotMatch(settingValue(spec.key, option), /_|^[a-z]+$/, `${spec.key}: ${option}`);
      }
    }
  }
});

test("an explanation calls settings, choices and modes what the screen calls them", () => {
  const keys = new Set<string>([...Object.values(FIELD_META).flatMap((fields) => Object.keys(fields)), ...MODES].filter((key) => key.includes("_")));
  const explained = [
    ...MODES.flatMap((mode) => Object.keys(FIELD_META[MODE_MODEL[mode]]!).map((key): [string, string] => [MODE_MODEL[mode], key])),
    // The instrument, the sensor and the agents have words of their own.
    ...PROFILE_GROUPS.filter((g) => ["timing", "files", "voltage"].includes(g.section)).flatMap((g) => g.specs.map((f): [string, string] => [g.model, f.key])),
  ];
  for (const [model, key] of explained) {
    const words = explain(model, key)?.match(/(?<![\w.])\w+/g) ?? [];
    assert.deepEqual(words.filter((word) => keys.has(word)), [], `${model}.${key}`);
  }
  assert.equal(explain("VoltageSourceSettings", "vsource_current_compliance"), "Current limit while sourcing “Voltage”; readings at it are flagged I_COMP.");
  assert.match(explain("OutputSettings", "format")!, /^HDF5: .* CSV \+ legacy JSON: /);
  assert.match(explain("ResistanceSettings", "res_cable_null")!, /cable-null procedure/);
});
