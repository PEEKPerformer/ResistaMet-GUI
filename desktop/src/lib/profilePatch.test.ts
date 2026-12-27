import { test } from "node:test";
import assert from "node:assert/strict";
import { changesWiring, overlaid, profilePatch, sameWiring, withWiring } from "./profilePatch.ts";

const LOADED = {
  measurement: { nplc: 1, sampling_rate: 10, gpib_address: "GPIB0::24::INSTR", visa_library: "", gpib_interface: "" },
  file: { data_directory: "data" },
  output: { format: "csv" },
};

test("only the keys that changed are sent, and only their sections", () => {
  const draft = structuredClone(LOADED);
  draft.measurement.nplc = 5;
  assert.deepEqual(profilePatch(LOADED, draft), { measurement: { nplc: 5 } });
  assert.deepEqual(profilePatch(LOADED, structuredClone(LOADED)), {});
});

test("an address is saved like any other edit, whether or not an instrument answers there", () => {
  const draft = structuredClone(LOADED);
  draft.measurement.gpib_address = "GPIB0::9::INSTR";
  const patch = profilePatch(LOADED, draft);
  assert.deepEqual(patch, { measurement: { gpib_address: "GPIB0::9::INSTR" } });
  assert.equal(changesWiring(patch), true);
  assert.equal(changesWiring({ measurement: { nplc: 5 } }), false);
});

test("an address counts as verified only for the wiring the instrument answered on", () => {
  const answered = { gpib_address: "GPIB0::24::INSTR", visa_library: "", gpib_interface: "" };
  assert.equal(sameWiring(LOADED, answered), true);
  assert.equal(sameWiring(LOADED, { ...answered, visa_library: "@py" }), false);
  assert.equal(sameWiring(LOADED, null), false);
});

test("edits made while a Save was out stay edits", () => {
  const sent = structuredClone(LOADED);
  sent.measurement.nplc = 5;
  const now = structuredClone(sent);
  now.measurement.sampling_rate = 2;
  // The backend stored nplc and rounded nothing else.
  const draft = overlaid(sent, profilePatch(sent, now));
  assert.deepEqual(profilePatch(sent, draft), { measurement: { sampling_rate: 2 } });
});

test("allow_agents is sent", () => {
  const loaded = { ...structuredClone(LOADED), measurement: { ...LOADED.measurement, allow_agents: false } };
  const draft = structuredClone(loaded);
  draft.measurement.allow_agents = true;
  assert.deepEqual(profilePatch(loaded, draft), { measurement: { allow_agents: true } });
});

test("an agent limit cleared to no cap is sent as null", () => {
  const limits: Record<string, number | null> = { max_voltage_v: 30, max_current_a: null, max_power_w: null };
  const loaded = { ...structuredClone(LOADED), agent_limits: limits };
  const draft = structuredClone(loaded);
  draft.agent_limits.max_voltage_v = null;
  draft.agent_limits.max_current_a = 0.5;
  assert.deepEqual(profilePatch(loaded, draft), { agent_limits: { max_voltage_v: null, max_current_a: 0.5 } });
});

test("a key the loaded profile did not have is sent", () => {
  const draft = { ...structuredClone(LOADED), display: { enable_plot: false } };
  assert.deepEqual(profilePatch(LOADED, draft), { display: { enable_plot: false } });
});

test("after Identify the draft takes the stored address and keeps its edits", () => {
  const draft = structuredClone(LOADED);
  draft.measurement.nplc = 5;
  const stored = structuredClone(LOADED);
  stored.measurement.gpib_address = "GPIB0::5::INSTR";
  stored.measurement.visa_library = "@py";
  const next = withWiring(draft, stored);
  assert.equal(next.measurement?.gpib_address, "GPIB0::5::INSTR");
  assert.equal(next.measurement?.visa_library, "@py");
  assert.equal(next.measurement?.nplc, 5);
  assert.deepEqual(profilePatch(stored, next), { measurement: { nplc: 5 } });
});

test("a reply's non-section keys are skipped rather than walked", () => {
  // GET /profiles once carried the config-level `users` list and a null
  // `last_user` beside the sections; Object.entries(null) threw and took the
  // Settings dialog down with it.
  const loaded = { ...structuredClone(LOADED), users: [] as unknown as Record<string, unknown>, last_user: null as unknown as Record<string, unknown> };
  const draft = structuredClone(loaded);
  draft.measurement.nplc = 5;
  assert.deepEqual(profilePatch(loaded, draft), { measurement: { nplc: 5 } });
});
