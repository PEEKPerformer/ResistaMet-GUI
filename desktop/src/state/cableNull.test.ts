import { test } from "node:test";
import assert from "node:assert/strict";
import type { CableNull } from "../lib/cableNull";
import { getMeasuringLeads, measureLeads, NULL_KEY } from "./cableNull.ts";
import { overridesOf } from "./overrides.ts";
import { setUsername } from "./ui.ts";

const RECORD: CableNull = { address: "GPIB0::24::INSTR", measured_at: 1_798_000_000, measured_by: "Ada", resistance_ohm: 0.183, test_current_a: 1e-3 };

test("the leads are being measured until the status after it has been read, also when it failed", async () => {
  // Its last answer can be from the middle of it, and stands for up to 2 s.
  for (const answer of [() => Promise.resolve(RECORD), () => Promise.reject(new Error("not shorted"))]) {
    const seen: [string, boolean][] = [];
    const api = {
      measureCableNull: () => (seen.push(["measure", getMeasuringLeads()]), answer()),
      status: async () => (seen.push(["status", getMeasuringLeads()]), {}),
    } as unknown as Parameters<typeof measureLeads>[0];
    await measureLeads(api, "Ada", "resistance", 1e-3).catch(() => undefined);
    assert.deepEqual(seen, [["measure", true], ["status", true]]);
    assert.equal(getMeasuringLeads(), false);
  }
});

test("what was measured for one operator is not put on the tab of the next", async () => {
  setUsername("Ada");
  let measured = (_: CableNull): void => undefined;
  const api = { measureCableNull: () => new Promise<CableNull>((resolve) => (measured = resolve)), status: async () => ({}) } as unknown as Parameters<typeof measureLeads>[0];
  const over = measureLeads(api, "Ada", "resistance", 1e-3);
  setUsername("Ben");
  measured(RECORD);
  await over;
  assert.equal(overridesOf("Ben", "resistance")[NULL_KEY], undefined);
  assert.equal(overridesOf("Ada", "resistance")[NULL_KEY], 0.183);
});
